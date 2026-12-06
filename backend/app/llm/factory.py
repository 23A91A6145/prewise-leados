"""Factory and safe readiness introspection for the configured LLM extraction provider."""

import logging
from typing import Any

from app.config import Settings, get_settings
from app.llm.base import LLMConfigurationError, LLMProvider
from app.llm.gemini import GeminiLLMProvider
from app.llm.mock import MockLLMProvider

logger = logging.getLogger(__name__)


def get_llm_provider_status(app_settings: Settings | None = None) -> dict[str, Any]:
    """Return non-secret readiness telemetry for the configured LLM provider."""
    cfg = app_settings or get_settings()
    provider_name = cfg.llm_provider.strip().lower()
    if provider_name == "gemini":
        has_key = bool(cfg.gemini_api_key.strip())
        model = cfg.gemini_model.strip()
        configured = bool(has_key and model)
        if configured:
            return {
                "configured_provider": "gemini",
                "active_provider": "gemini",
                "model": model,
                "is_mock": False,
                "configured": True,
                "fallback_active": False,
                "note": "Gemini API key and model configured (live requests gated on extraction).",
            }
        if cfg.llm_fallback_to_mock:
            return {
                "configured_provider": "gemini",
                "active_provider": "mock",
                "model": MockLLMProvider.model_name,
                "is_mock": True,
                "configured": False,
                "fallback_active": True,
                "note": (
                    "GEMINI_API_KEY or GEMINI_MODEL missing; safely fell back to "
                    "deterministic mock."
                ),
            }
        return {
            "configured_provider": "gemini",
            "active_provider": "gemini",
            "model": model or "unconfigured",
            "is_mock": False,
            "configured": False,
            "fallback_active": False,
            "note": "Gemini selected without GEMINI_API_KEY and GEMINI_MODEL (fallback disabled).",
        }

    if provider_name == "mock":
        return {
            "configured_provider": "mock",
            "active_provider": "mock",
            "model": MockLLMProvider.model_name,
            "is_mock": True,
            "configured": True,
            "fallback_active": False,
            "note": "Deterministic offline extractor active ($0 external cost).",
        }

    return {
        "configured_provider": provider_name or "unconfigured",
        "active_provider": "unconfigured",
        "model": "unconfigured",
        "is_mock": False,
        "configured": False,
        "fallback_active": False,
        "note": f"Unsupported LLM_PROVIDER '{cfg.llm_provider}'. Expected 'mock' or 'gemini'.",
    }


def get_llm_provider(app_settings: Settings | None = None) -> LLMProvider:
    """Return the configured LLMProvider instance (defaults to deterministic mock)."""
    cfg = app_settings or get_settings()
    provider_name = cfg.llm_provider.strip().lower()
    if provider_name == "mock":
        return MockLLMProvider()
    if provider_name == "gemini":
        gemini = GeminiLLMProvider(cfg)
        if gemini.is_configured:
            return gemini
        if cfg.llm_fallback_to_mock:
            logger.warning(
                "LLM_PROVIDER=gemini missing GEMINI_API_KEY or GEMINI_MODEL; "
                "falling back cleanly to MockLLMProvider."
            )
            return MockLLMProvider()
        return gemini
    raise LLMConfigurationError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider}")
