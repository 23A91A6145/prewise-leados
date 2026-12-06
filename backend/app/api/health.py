"""Health check endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.llm.factory import get_llm_provider_status
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    db: Annotated[Session, Depends(get_db)],
    app_settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return service health, provider mode, and DB connectivity without exposing secrets."""
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    provider_info = get_llm_provider_status(app_settings)
    provider_label = str(provider_info.get("active_provider", app_settings.llm_provider))
    if not provider_info.get("configured", True) and provider_label != "unconfigured":
        provider_label = f"{provider_label} (unconfigured)"

    overall_status = (
        "ok"
        if db_status == "ok" and provider_info.get("configured", True)
        else "degraded"
    )

    return HealthResponse(
        status=overall_status,
        app_name=app_settings.app_name,
        environment=app_settings.app_env,
        llm_provider=provider_label,
        followup_mode=app_settings.followup_mode,
        rubric_version=app_settings.rubric_version,
        database_status=db_status,
    )
