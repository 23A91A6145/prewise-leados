"""Versioned API router."""

from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.leads import router as leads_router
from app.api.outbox import router as outbox_router
from app.api.overview import router as overview_router
from app.api.reviews import router as reviews_router
from app.api.webhooks import router as webhooks_router

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health_router)
api_router.include_router(overview_router)
api_router.include_router(webhooks_router)
api_router.include_router(leads_router)
api_router.include_router(reviews_router)
api_router.include_router(outbox_router)
