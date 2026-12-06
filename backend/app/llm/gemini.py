"""Gemini Developer API extraction provider (requires verified key and model ID)."""

import json
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import Settings
from app.llm.base import (
    SCHEMA_VERSION,
    ExtractionResult,
    LLMConfigurationError,
    LLMMalformedOutputError,
    LLMProvider,
    LLMTimeoutError,
)
from app.llm.prompts import render_extraction_prompt, verify_evidence_quotes
from app.schemas import CanonicalLead, ExtractedLeadFields

GEMINI_ENDPOINT_TEMPLATE = (
    "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
)


class GeminiLLMProvider(LLMProvider):
    """Gemini Developer API structured JSON extractor.

    Never hardcodes an unverified model ID or triggers calls unless explicitly configured.
    """

    def __init__(self, app_settings: Settings) -> None:
        self._api_key = app_settings.gemini_api_key.strip()
        self._model = app_settings.gemini_model.strip()
        self._timeout_seconds = app_settings.llm_timeout_seconds

    def _ensure_configured(self) -> None:
        if not self._api_key or not self._model:
            raise LLMConfigurationError(
                "GeminiLLMProvider requires both GEMINI_API_KEY and a verified GEMINI_MODEL."
            )

    def extract_lead(self, lead: CanonicalLead, prompt_version: str = "v2") -> ExtractionResult:
        """Call Gemini Developer API with JSON schema constraints and validate output."""
        self._ensure_configured()
        system_prompt, user_block = render_extraction_prompt(lead, prompt_version=prompt_version)

        payload: dict[str, Any] = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_block}]}],
            "generationConfig": {
                "temperature": 0.0,
                "responseMimeType": "application/json",
                "responseSchema": ExtractedLeadFields.model_json_schema(),
            },
        }
        url = GEMINI_ENDPOINT_TEMPLATE.format(model=self._model)
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self._api_key,
        }

        start = time.perf_counter()
        try:
            with httpx.Client(timeout=self._timeout_seconds) as client:
                response = client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                body = response.json()
        except httpx.TimeoutException as exc:
            raise LLMTimeoutError("Gemini API request timed out.") from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMMalformedOutputError(f"Gemini API error: {exc}") from exc

        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        try:
            text_payload = body["candidates"][0]["content"]["parts"][0]["text"]
            parsed_json = json.loads(text_payload)
            extracted = ExtractedLeadFields.model_validate(parsed_json)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
            raise LLMMalformedOutputError(f"Invalid Gemini structured output: {exc}") from exc

        verified_extracted, _ = verify_evidence_quotes(extracted, lead)
        usage_meta = body.get("usageMetadata")
        token_usage = (
            {
                "prompt_tokens": int(usage_meta.get("promptTokenCount", 0)),
                "completion_tokens": int(usage_meta.get("candidatesTokenCount", 0)),
                "total_tokens": int(usage_meta.get("totalTokenCount", 0)),
            }
            if isinstance(usage_meta, dict)
            else None
        )

        return ExtractionResult(
            extracted=verified_extracted,
            provider="gemini",
            model=self._model,
            prompt_version=prompt_version,
            schema_version=SCHEMA_VERSION,
            raw_response=parsed_json,
            latency_ms=latency_ms,
            is_mock=False,
            token_usage=token_usage,
        )

    def health_check(self) -> dict[str, str]:
        """Report Gemini configuration status without revealing API key."""
        configured = bool(self._api_key and self._model)
        return {
            "provider": "gemini",
            "model": self._model or "unconfigured",
            "status": "configured" if configured else "unconfigured",
        }
