from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from dataclasses import dataclass, field


class LLMError(Exception):
    """Raised for any provider failure. ``public_message`` is safe to show to users."""

    def __init__(self, public_message: str, *, detail: str = "") -> None:
        super().__init__(detail or public_message)
        self.public_message = public_message


class LLMNotConfigured(LLMError):
    def __init__(self) -> None:
        super().__init__(
            "The AI model is not configured on this server. Set LLM_PROVIDER, LLM_MODEL "
            "and LLM_API_KEY (see backend/.env.example)."
        )


@dataclass
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class StreamChunk:
    text: str = ""
    done: bool = False
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    extra: dict = field(default_factory=dict)


class LLMProvider(ABC):
    name: str = "base"

    def __init__(self, model: str, *, timeout: float = 120.0) -> None:
        self.model = model
        self.timeout = timeout

    @abstractmethod
    def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> AsyncIterator[StreamChunk]:
        """Yield text chunks; the final chunk has ``done=True`` and token usage."""

    async def complete(
        self,
        system: str,
        messages: list[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        parts: list[str] = []
        tin = tout = 0
        async for chunk in self.stream(system, messages, max_tokens=max_tokens, temperature=temperature):
            if chunk.text:
                parts.append(chunk.text)
            if chunk.done:
                tin, tout = chunk.tokens_in, chunk.tokens_out
        return LLMResult("".join(parts), self.name, self.model, tin, tout)
