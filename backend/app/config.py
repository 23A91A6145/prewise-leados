"""Environment-backed application configuration."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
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

    app_api_key: str = Field(default="", repr=False)
    webhook_secret: str = Field(default="", repr=False)

    hot_score_threshold: int = 70
    warm_score_threshold: int = 40
    confidence_review_threshold: float = 0.55
    max_automated_messages: int = 3
    followup_mode: str = "simulated"
    rubric_version: str = "v1.0"

    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    @property
    def cors_origins_list(self) -> list[str]:
        """Return non-empty CORS origin URLs parsed from comma-separated config."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


settings = get_settings()
