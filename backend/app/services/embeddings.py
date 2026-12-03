"""Embedding provider abstraction.

- ``hash``: deterministic feature-hashing of word unigrams + bigrams. Dependency-free,
  no network. It is a *lexical* fallback, not a semantic model; hybrid retrieval with
  BM25 keeps quality acceptable. Label shown in the UI as such.
- ``openai_compat``: any /v1/embeddings endpoint (OpenAI, Together, Jina, vLLM, Ollama /v1).
- ``ollama``: native /api/embed.
"""

import hashlib
import math
import re
from abc import ABC, abstractmethod

import httpx

from app.core.config import Settings, get_settings

_TOKEN = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")


def tokenize(text: str) -> list[str]:
    """Lower-case word tokens. Hyphenated compounds (steam-to-biomass, co-gasification) yield
    the compound and its parts so either spelling matches."""
    out: list[str] = []
    for tok in _TOKEN.findall(text.lower()):
        out.append(tok)
        if "-" in tok:
            out.extend(p for p in tok.split("-") if p)
    return out


class EmbeddingError(Exception):
    pass


class EmbeddingProvider(ABC):
    model_id: str

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedding(EmbeddingProvider):
    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.model_id = f"hash-{dim}"

    def _vec(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        toks = tokenize(text)
        feats = toks + [f"{a}_{b}" for a, b in zip(toks, toks[1:], strict=False)]
        for f in feats:
            h = hashlib.blake2b(f.encode(), digest_size=8).digest()
            idx = int.from_bytes(h[:4], "little") % self.dim
            sign = 1.0 if h[4] & 1 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]


class OpenAICompatEmbedding(EmbeddingProvider):
    def __init__(self, model: str, api_key: str, base_url: str = "", dim: int | None = None) -> None:
        self.model = model
        self.api_key = api_key
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.dim = dim
        self.model_id = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        headers = {"authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        with httpx.Client(timeout=60) as client:
            for i in range(0, len(texts), 64):
                body: dict = {"model": self.model, "input": texts[i : i + 64]}
                if self.dim and self.model.startswith("text-embedding-3"):
                    body["dimensions"] = self.dim
                try:
                    r = client.post(f"{self.base_url}/embeddings", json=body, headers=headers)
                    r.raise_for_status()
                except httpx.HTTPError as exc:
                    raise EmbeddingError(f"Embedding request failed: {exc}") from exc
                data = sorted(r.json()["data"], key=lambda d: d["index"])
                out.extend(d["embedding"] for d in data)
        return out


class OllamaEmbedding(EmbeddingProvider):
    def __init__(self, model: str, base_url: str = "") -> None:
        self.model = model
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model_id = model

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        with httpx.Client(timeout=120) as client:
            for i in range(0, len(texts), 32):
                try:
                    r = client.post(f"{self.base_url}/api/embed", json={"model": self.model, "input": texts[i : i + 32]})
                    r.raise_for_status()
                except httpx.HTTPError as exc:
                    raise EmbeddingError(f"Embedding request failed: {exc}") from exc
                out.extend(r.json()["embeddings"])
        return out


def build_embedder(settings: Settings | None = None) -> EmbeddingProvider:
    s = settings or get_settings()
    if s.embedding_provider == "openai_compat" and s.embedding_model:
        return OpenAICompatEmbedding(s.embedding_model, s.embedding_api_key, s.embedding_base_url, s.embedding_dim)
    if s.embedding_provider == "ollama" and s.embedding_model:
        return OllamaEmbedding(s.embedding_model, s.embedding_base_url)
    return HashEmbedding(s.embedding_dim)
