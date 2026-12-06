"""Abstract LLM extraction provider contract and error hierarchy."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.schemas import CanonicalLead, ExtractedLeadFields

SCHEMA_VERSION = "v1"


class LLMConfigurationError(RuntimeError):
    """Raised when a configured LLM provider is missing required credentials or model ID."""


class LLMTimeoutError(TimeoutError):
    """Raised when an LLM extraction call exceeds its configured timeout."""


class LLMMalformedOutputError(ValueError):
    """Raised when an LLM response cannot be parsed or fails Pydantic validation."""


class LLMRateLimitError(RuntimeError):
    """Raised when an LLM provider rejects requests with HTTP 429 rate limiting."""


class ExtractionResult(BaseModel):
    """Structured result returned by any LLMProvider implementation."""

    model_config = ConfigDict(extra="forbid")

    extracted: ExtractedLeadFields
    provider: str
    model: str
    prompt_version: str
    schema_version: str = SCHEMA_VERSION
    raw_response: dict[str, Any] | str | None = None
    latency_ms: int = 0
    is_mock: bool = False
    token_usage: dict[str, int] | None = None


class LLMProvider(ABC):
    """Provider-independent interface for structured lead fact extraction."""

    @abstractmethod
    def extract_lead(self, lead: CanonicalLead, prompt_version: str = "v2") -> ExtractionResult:
        """Extract structured facts from a canonical lead without making scoring decisions."""

    @abstractmethod
    def health_check(self) -> dict[str, str]:
        """Return safe provider readiness status without exposing secrets."""
