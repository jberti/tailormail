"""Environment configuration. Secrets can also come from files via ``<NAME>_FILE`` (Docker secrets)."""

import os
from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SECRET_FIELDS = (
    "database_url",
    "secret_key",
    "encryption_key",
    "unsubscribe_secret",
    "smtp_password",
    "first_admin_password",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    secret_key: str
    encryption_key: str
    unsubscribe_secret: str
    public_base_url: str = "http://localhost:8000"
    smtp_password: str = ""
    first_admin_email: str = ""
    first_admin_password: str = ""
    agent_model: str = "claude-sonnet-4-6"  # model used with the Anthropic provider
    gemini_model: str = "gemini-4-hydrogen"  # model used with the Gemini provider
    gemini_base_url: str = "https://generativelanguage.googleapis.com"
    cors_origins: str = ""
    expo_push_url: str = "https://exp.host/--/api/v2/push/send"

    @model_validator(mode="before")
    @classmethod
    def _load_file_secrets(cls, values: dict) -> dict:
        values = dict(values)
        for name in SECRET_FIELDS:
            path = os.environ.get(f"{name.upper()}_FILE")
            if path and not values.get(name) and not os.environ.get(name.upper()):
                with open(path, encoding="utf-8") as fh:
                    values[name] = fh.read().strip()
        return values

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
