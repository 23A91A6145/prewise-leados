"""Environment-backed application configuration."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "Prewise LeadOS"
    database_url: str = "sqlite:///./prewise.db"

    llm_provider: str = "mock"
    gemini_api_key: str = Field(default="", repr=False)
    gemini_model: str = ""

    llm_timeout_seconds: int = 20
    llm_max_retries: int = 2
    llm_fallback_to_mock: bool = True

    app_api_key: str = Field(default="", repr=False)
    backend_api_key: str = Field(default="", repr=False)
    webhook_secret: str = Field(default="", repr=False)

    hot_score_threshold: int = 70
    warm_score_threshold: int = 40
    confidence_review_threshold: float = 0.55
    max_automated_messages: int = 3
    followup_mode: str = "simulated"
    rubric_version: str = "v1.0"

    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    @model_validator(mode="after")
    def _normalize_keys(self) -> "Settings":
        """Strip key whitespace and fall back to BACKEND_API_KEY when APP_API_KEY is blank."""
        self.app_api_key = self.app_api_key.strip()
        self.backend_api_key = self.backend_api_key.strip()
        self.webhook_secret = self.webhook_secret.strip()
        self.gemini_api_key = self.gemini_api_key.strip()
        self.gemini_model = self.gemini_model.strip()
        if not self.app_api_key and self.backend_api_key:
            self.app_api_key = self.backend_api_key
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Return non-empty CORS origin URLs parsed from comma-separated config."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
