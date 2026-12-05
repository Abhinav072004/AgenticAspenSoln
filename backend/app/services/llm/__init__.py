"""LLM provider factory. Tests override ``get_llm`` via FastAPI dependency overrides."""

from app.core.config import Settings, get_settings

from .base import ChatMessage, LLMError, LLMNotConfigured, LLMProvider, LLMResult, StreamChunk, ToolStep
from .providers import AnthropicProvider, OllamaProvider, OpenAICompatProvider

DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-5-5",
    "openai_compat": "gpt-4o-mini",
    "ollama": "qwen3.5:4b",
}


def build_llm(settings: Settings) -> LLMProvider:
    provider = settings.llm_provider
    if provider == "none":
        raise LLMNotConfigured()
    model = settings.llm_model or DEFAULT_MODELS[provider]
    timeout = settings.llm_timeout_seconds
    if provider == "anthropic":
        if not settings.llm_api_key:
            raise LLMNotConfigured()
        return AnthropicProvider(model, settings.llm_api_key, settings.llm_base_url, timeout=timeout)
    if provider == "openai_compat":
        return OpenAICompatProvider(model, settings.llm_api_key, settings.llm_base_url, timeout=timeout, reasoning_effort=settings.llm_reasoning_effort, fallback_model=settings.llm_fallback_model)
    if provider == "ollama":
        return OllamaProvider(model, settings.llm_base_url, settings.llm_api_key, timeout=max(timeout, 300.0))
    raise LLMNotConfigured()


def get_llm() -> LLMProvider:
    """FastAPI dependency. Raises LLMNotConfigured (-> HTTP 503) when no provider is set."""
    return build_llm(get_settings())


__all__ = [
    "ChatMessage",
    "LLMError",
    "LLMNotConfigured",
    "LLMProvider",
    "LLMResult",
    "OpenAICompatProvider",
    "StreamChunk",
    "ToolStep",
    "build_llm",
    "get_llm",
]
