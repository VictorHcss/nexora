from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables (and `.env` in development)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Nexora API"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://nexora:nexora@localhost:5432/nexora"

    jwt_secret: str = Field(min_length=32)
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60

    cors_origins: list[str] = ["http://localhost:3000"]

    # Fernet key used to encrypt provider credentials at rest (see app/core/crypto.py).
    encryption_key: str = Field(min_length=44)

    meta_graph_base_url: str = "https://graph.facebook.com"
    meta_graph_version: str = "v23.0"
    datafy_base_url: str = "https://cloud.datafyapi.com.br"
    whatsapp_http_timeout_seconds: float = 10.0
    webhook_max_age_seconds: int = 300

    # WebChat abuse limits
    webchat_messages_per_minute: int = 10
    webchat_sessions_per_hour_per_ip: int = 20
    webchat_sessions_per_hour_per_widget: int = 500


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
