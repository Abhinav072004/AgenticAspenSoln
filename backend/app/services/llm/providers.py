"""Concrete LLM providers. All use raw HTTP (httpx) so no vendor SDK is required."""

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator

import httpx

from .base import ChatMessage, LLMError, LLMProvider, LLMResult, StreamChunk, ToolStep

log = logging.getLogger(__name__)

RATE_LIMIT_RETRIES = 3
MAX_RETRY_WAIT_S = 30.0


def retry_wait_seconds(resp: httpx.Response, attempt: int) -> float:
    """Seconds to wait after HTTP 429: the provider's retry-after header, else exponential backoff."""
    raw = resp.headers.get("retry-after", "")
    try:
        wait = float(raw)
    except ValueError:
        wait = 2.0 * (2**attempt)
    return max(0.5, min(wait, MAX_RETRY_WAIT_S))


def _http_error(provider: str, exc: Exception) -> LLMError:
    if isinstance(exc, httpx.TimeoutException):
        return LLMError(f"The AI model ({provider}) timed out. Please try again.", detail=repr(exc))
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code in (401, 403):
            msg = f"The AI provider ({provider}) rejected the credentials."
        elif code == 429:
            msg = f"The AI provider ({provider}) is rate limiting requests. Please retry shortly."
        else:
            msg = f"The AI provider ({provider}) returned an error (HTTP {code})."
        return LLMError(msg, detail=f"{code}: {exc.response.text[:500]}")
    return LLMError(f"Could not reach the AI provider ({provider}).", detail=repr(exc))


async def _iter_sse(response: httpx.Response) -> AsyncIterator[tuple[str, str]]:
    """Yield (event, data) pairs from a text/event-stream response."""
    event, data_lines = "message", []
    async for line in response.aiter_lines():
        if line == "":
            if data_lines:
                yield event, "\n".join(data_lines)
            event, data_lines = "message", []
        elif line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    if data_lines:
        yield event, "\n".join(data_lines)


async def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        await resp.aread()
        resp.raise_for_status()


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, model: str, api_key: str, base_url: str = "", *, timeout: float = 120.0) -> None:
        super().__init__(model, timeout=timeout)
        self.api_key = api_key
        self.base_url = (base_url or "https://api.anthropic.com").rstrip("/")

    async def stream(self, system, messages, *, max_tokens, temperature):
        body = {
            "model": self.model,
            "system": system,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
        }
        headers = {
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        tin = tout = 0
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", f"{self.base_url}/v1/messages", json=body, headers=headers) as resp:
                    await _raise_for_status(resp)
                    async for event, data in _iter_sse(resp):
                        payload = json.loads(data) if data.startswith("{") else {}
                        if event == "message_start":
                            tin = payload.get("message", {}).get("usage", {}).get("input_tokens", 0)
                        elif event == "content_block_delta":
                            delta = payload.get("delta", {})
                            if delta.get("type") == "text_delta":
                                yield StreamChunk(text=delta.get("text", ""))
                        elif event == "message_delta":
                            tout = payload.get("usage", {}).get("output_tokens", tout)
                        elif event == "error":
                            raise LLMError("The AI provider (anthropic) reported an error.", detail=data)
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalize every transport error
            raise _http_error(self.name, exc) from exc
        yield StreamChunk(done=True, tokens_in=tin, tokens_out=tout)


class OpenAICompatProvider(LLMProvider):
    """OpenAI Chat Completions API and compatible servers (Groq, OpenRouter, Together, vLLM, Ollama /v1)."""

    name = "openai_compat"

    def __init__(self, model: str, api_key: str, base_url: str = "", *, timeout: float = 120.0, reasoning_effort: str = "", fallback_model: str = "") -> None:
        super().__init__(model, timeout=timeout)
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.reasoning_effort = reasoning_effort
        self.fallback_model = fallback_model

    def _fallback(self, body: dict, status: int, text: str, retry_after: float) -> bool:
        """Switches the request to the fallback model when the primary model's quota is exhausted
        (daily limit, or a wait longer than a minute). Returns True when the request should be retried."""
        if status != 429 or not self.fallback_model or body.get("model") == self.fallback_model:
            return False
        if "per day" in text.lower() or "(tpd)" in text.lower() or retry_after > 60:
            log.warning("%s quota exhausted for %s; falling back to %s", self.name, body.get("model"), self.fallback_model)
            body["model"] = self.fallback_model
            if "gpt-oss" not in self.fallback_model:
                body.pop("reasoning_effort", None)  # only reasoning models accept it
            return True
        return False

    native_tools = True

    def _wire(self, m: ChatMessage) -> dict:
        if m.role == "tool":
            return {"role": "tool", "tool_call_id": m.tool_call_id or "", "content": m.content}
        if m.tool_calls:
            return {"role": "assistant", "content": m.content or None, "tool_calls": m.tool_calls}
        return {"role": m.role, "content": m.content}

    async def vision(self, system: str, prompt: str, image_b64: str, mime: str, *, max_tokens: int) -> LLMResult:
        """One image + text completion (non-streaming) for a vision-capable model."""
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
                ]},
            ],
        }
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                for attempt in range(RATE_LIMIT_RETRIES + 1):
                    resp = await client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
                    if resp.status_code == 429 and attempt < RATE_LIMIT_RETRIES:
                        await asyncio.sleep(retry_wait_seconds(resp, attempt))
                        continue
                    break
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise _http_error(self.name, exc) from exc
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        usage = data.get("usage") or {}
        text = re.sub(r"(?s)<think>.*?</think>", "", msg.get("content") or "").strip()
        self.last_model = self.model
        return LLMResult(text, self.name, self.model, usage.get("prompt_tokens", 0) or 0, usage.get("completion_tokens", 0) or 0)

    async def tool_step(self, system, messages, tools, *, max_tokens):
        """One function-calling turn (non-streaming). Returns a tool call or the final text."""
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0,
            "tools": tools,
            "tool_choice": "auto",
            "messages": [{"role": "system", "content": system}] + [self._wire(m) for m in messages],
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                for attempt in range(RATE_LIMIT_RETRIES + 2):
                    resp = await client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
                    if self._fallback(body, resp.status_code, resp.text, float(resp.headers.get("retry-after") or 0)):
                        continue
                    if resp.status_code == 429 and attempt < RATE_LIMIT_RETRIES:
                        wait = retry_wait_seconds(resp, attempt)
                        log.info("rate limited by %s; retrying in %.1fs", self.name, wait)
                        await asyncio.sleep(wait)
                        continue
                    break
                resp.raise_for_status()
                data = resp.json()
                self.last_model = body["model"]
        except Exception as exc:  # noqa: BLE001
            raise _http_error(self.name, exc) from exc
        if data.get("error"):
            raise LLMError("The AI provider returned an error.", detail=str(data["error"])[:500])
        msg = (data.get("choices") or [{}])[0].get("message") or {}
        usage = data.get("usage") or {}
        tin, tout = usage.get("prompt_tokens", 0) or 0, usage.get("completion_tokens", 0) or 0
        calls = msg.get("tool_calls") or []
        if calls:
            fn = calls[0].get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {"_invalid_json": fn.get("arguments", "")[:500]}
            return ToolStep("tool", name=fn.get("name", ""), arguments=args if isinstance(args, dict) else {}, call_id=calls[0].get("id") or "call_0", tokens_in=tin, tokens_out=tout)
        return ToolStep("final", text=(msg.get("content") or "").strip(), tokens_in=tin, tokens_out=tout, arguments={"_reasoning": (msg.get("reasoning") or "")[-2000:]})

    async def stream(self, system, messages, *, max_tokens, temperature):
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
            "stream_options": {"include_usage": True},
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        if self.reasoning_effort:
            body["reasoning_effort"] = self.reasoning_effort
        headers = {"content-type": "application/json"}
        if self.api_key:
            headers["authorization"] = f"Bearer {self.api_key}"
        tin = tout = 0
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                for attempt in range(RATE_LIMIT_RETRIES + 2):
                    req = client.build_request("POST", f"{self.base_url}/chat/completions", json=body, headers=headers)
                    resp = await client.send(req, stream=True)
                    if resp.status_code == 429:
                        await resp.aread()
                        if self._fallback(body, 429, resp.text, float(resp.headers.get("retry-after") or 0)):
                            await resp.aclose()
                            continue
                    if resp.status_code == 429 and attempt < RATE_LIMIT_RETRIES:
                        wait = retry_wait_seconds(resp, attempt)
                        await resp.aclose()
                        log.info("rate limited by %s; retrying in %.1fs", self.name, wait)
                        await asyncio.sleep(wait)
                        continue
                    break
                try:
                    await _raise_for_status(resp)
                    self.last_model = body["model"]
                    async for _event, data in _iter_sse(resp):
                        if data.strip() == "[DONE]":
                            break
                        payload = json.loads(data)
                        if payload.get("error"):
                            raise LLMError("The AI provider returned an error.", detail=data[:500])
                        for choice in payload.get("choices") or []:
                            text = (choice.get("delta") or {}).get("content")
                            if text:
                                yield StreamChunk(text=text)
                        usage = payload.get("usage") or {}
                        tin = usage.get("prompt_tokens", tin) or tin
                        tout = usage.get("completion_tokens", tout) or tout
                finally:
                    await resp.aclose()
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _http_error(self.name, exc) from exc
        yield StreamChunk(done=True, tokens_in=tin, tokens_out=tout)


class OllamaProvider(LLMProvider):
    """Native Ollama /api/chat (local development or self-hosted)."""

    name = "ollama"

    def __init__(self, model: str, base_url: str = "", api_key: str = "", *, timeout: float = 300.0) -> None:
        super().__init__(model, timeout=timeout)
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.api_key = api_key

    async def stream(self, system, messages, *, max_tokens, temperature):
        body = {
            "model": self.model,
            "stream": True,
            "think": False,  # hide reasoning traces of thinking models; answer text only
            "options": {"temperature": temperature, "num_predict": max_tokens},
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        tin = tout = 0
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                async with client.stream("POST", f"{self.base_url}/api/chat", json=body, headers=headers) as resp:
                    await _raise_for_status(resp)
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        payload = json.loads(line)
                        if payload.get("error"):
                            raise LLMError("The AI provider (ollama) returned an error.", detail=line[:500])
                        text = (payload.get("message") or {}).get("content")
                        if text:
                            yield StreamChunk(text=text)
                        if payload.get("done"):
                            tin = payload.get("prompt_eval_count", 0)
                            tout = payload.get("eval_count", 0)
        except LLMError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise _http_error(self.name, exc) from exc
        yield StreamChunk(done=True, tokens_in=tin, tokens_out=tout)
