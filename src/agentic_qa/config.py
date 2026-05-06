"""Centralized settings loaded from .env / environment."""
from __future__ import annotations
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = Field(default="")
    llm_model: str = "claude-sonnet-4-5"
    llm_max_tokens: int = 1024

    http_timeout: float = 10.0
    http_max_retries: int = 3

    cache_ttl_seconds: int = 300
    cache_max_items: int = 1000

    tool_concurrency_limit: int = 4

    domain_allowlist: str = ""
    domain_blocklist: str = ""

    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "INFO"

    @property
    def allowlist(self) -> list[str]:
        return [d.strip() for d in self.domain_allowlist.split(",") if d.strip()]

    @property
    def blocklist(self) -> list[str]:
        return [d.strip() for d in self.domain_blocklist.split(",") if d.strip()]


settings = Settings()
