"""Shared FastAPI dependencies including constant-time secret verification."""

import hmac
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.config import Settings, get_settings


def verify_webhook_secret(
    app_settings: Annotated[Settings, Depends(get_settings)],
    x_webhook_secret: Annotated[str | None, Header(alias="X-Webhook-Secret")] = None,
) -> None:
    """Verify simulated webhook secret in constant time; fail closed if unconfigured."""
    expected = app_settings.webhook_secret
    if not expected or not x_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook secret.",
        )
    if not hmac.compare_digest(x_webhook_secret.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing webhook secret.",
        )


def escape_like_query(term: str) -> str:
    """Escape SQL LIKE wildcards (\\\\, %, _) for safe substring filters."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def verify_api_key(
    app_settings: Annotated[Settings, Depends(get_settings)],
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Verify internal API key in constant time; fail closed if unconfigured."""
    expected = app_settings.app_api_key
    if not expected or not x_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
    if not hmac.compare_digest(x_api_key.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )
