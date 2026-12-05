"""Application settings, loaded from environment variables (and an optional .env file)."""

from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET = "dev-insecure-secret-change-me-0123456789"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "ASPEN.AI"
    secret_key: str = DEFAULT_SECRET
    database_url: str = "sqlite:///./aspen_dev.db"
    cors_origins: str = "http://localhost:3000"
    frontend_url: str = "http://localhost:3000"

    # Auth
    access_token_ttl_minutes: int = 60 * 24 * 7
    cookie_name: str = "aspen_session"
    cookie_secure: bool = False
    require_email_verification: bool = False

    # LLM
    llm_provider: Literal["none", "anthropic", "openai_compat", "ollama"] = "none"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_max_tokens: int = 2048
    llm_temperature: float = 0.2
    llm_timeout_seconds: float = 120.0
    llm_history_turns: int = 10
    # openai_compat only: "low" | "medium" | "high" for reasoning models such as gpt-oss (empty = provider default)
    llm_reasoning_effort: str = ""
    # openai_compat only: model to use when the primary model's quota is exhausted (e.g. Groq daily token limit)
    llm_fallback_model: str = ""
    # Vision model for sketch-to-simulation (same openai_compat endpoint and key as the chat model).
    sketch_vision_model: str = ""
    # Phase 6: comma-separated emails that get the admin dashboard; daily plan limits on/off.
    admin_emails: str = ""
    plan_limits_enabled: bool = True

    @property
    def admin_email_set(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    # Embeddings
    embedding_provider: Literal["hash", "openai_compat", "ollama"] = "hash"
    embedding_model: str = ""
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_dim: int = 384

    # Documents / RAG
    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: str = "./storage"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_region: str = "auto"
    max_upload_mb: int = 25
    max_pdf_pages: int = 400
    max_data_rows: int = 200_000
    chunk_size_chars: int = 1400
    chunk_overlap_chars: int = 200
    retrieval_top_k: int = 8

    # Research intelligence
    research_context_chars: int = 9000  # excerpt budget per paper for parameter extraction
    metadata_enrichment: bool = True  # look up DOI metadata on Crossref (public, authorized API)
    crossref_base_url: str = "https://api.crossref.org"

    # Rate limits (requests per minute)
    rate_limit_auth_per_min: int = 10
    rate_limit_chat_per_min: int = 20
    rate_limit_upload_per_min: int = 10

    log_level: str = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment in ("production", "staging")

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        # Managed hosts hand out postgres:// URLs; SQLAlchemy needs a driver name.
        if url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://") :]
        return url

    @model_validator(mode="after")
    def _check_production(self) -> "Settings":
        if self.is_production:
            if self.secret_key == DEFAULT_SECRET or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be set to a random value of 32+ characters in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def llm_label(settings: Settings | None = None) -> dict[str, str | bool]:
    s = settings or get_settings()
    return {"provider": s.llm_provider, "model": s.llm_model, "configured": s.llm_provider != "none"}


__all__ = ["Settings", "get_settings", "llm_label"]
