"""Factory for selecting the configured LLM extraction provider."""

from app.config import Settings, get_settings
from app.llm.base import LLMConfigurationError, LLMProvider
from app.llm.gemini import GeminiLLMProvider
from app.llm.mock import MockLLMProvider


def get_llm_provider(app_settings: Settings | None = None) -> LLMProvider:
    """Return the configured LLMProvider instance (defaults to deterministic mock)."""
    cfg = app_settings or get_settings()
    provider_name = cfg.llm_provider.strip().lower()
    if provider_name == "mock":
        return MockLLMProvider()
    if provider_name == "gemini":
        return GeminiLLMProvider(cfg)
    raise LLMConfigurationError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider}")
