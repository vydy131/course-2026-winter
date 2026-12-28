from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_debug: bool = True
    app_secret_key: str = Field(default="development-only-secret-key-change-me", min_length=32)
    database_url: str = "postgresql+psycopg://voting:voting@localhost:55432/voting"
    jwt_algorithm: str = "HS256"
    jwt_expire_seconds: int = 3600
    signing_private_key_path: str = "./keys/ed25519-private.pem"
    signing_key_id: str = "local-2026-01"
    cors_origins: str = "http://localhost:5173"
    ai_enabled: bool = False
    ai_base_url: str = "https://api.openai.com/v1"
    ai_api_key: str = ""
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 30.0
    ai_temperature: float = 1.0
    ai_max_tokens: int = 2000

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
