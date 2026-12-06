"""Stage 1 integration & authentication regression tests (keys, CORS, route shapes)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
PROTECTED_ENDPOINTS = [
    "/api/v1/overview",
    "/api/v1/leads",
    "/api/v1/reviews",
    "/api/v1/outbox",
]


def test_env_examples_remain_placeholder_only() -> None:
    """Example env files must never hold real secrets."""
    be_example = (REPO_ROOT / "backend" / ".env.example").read_text(encoding="utf-8")
    fe_example = (REPO_ROOT / "frontend" / ".env.example").read_text(encoding="utf-8")

    assert "APP_API_KEY=\n" in be_example
    assert "WEBHOOK_SECRET=\n" in be_example
    assert "GEMINI_API_KEY=\n" in be_example
    assert "AQ." not in be_example
    assert "BACKEND_API_KEY=replace-with-your-local-backend-api-key" in fe_example
    assert "GEMINI_API_KEY" not in fe_example
    assert "AQ." not in fe_example


@pytest.mark.parametrize("endpoint", PROTECTED_ENDPOINTS)
def test_protected_endpoints_enforce_api_key(
    client: TestClient,
    endpoint: str,
) -> None:
    """Missing or incorrect X-API-Key is rejected with 401; matching key returns 200."""
    test_app = create_app()
    test_app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,
        app_api_key="stage1-regression-key",
    )
    with TestClient(test_app) as tc:
        assert tc.get(endpoint).status_code == 401
        assert tc.get(endpoint, headers={"X-API-Key": "wrong-key"}).status_code == 401
        ok = tc.get(endpoint, headers={"X-API-Key": "stage1-regression-key"})
        assert ok.status_code == 200
        body = ok.json()
        assert "stage1-regression-key" not in str(body)


def test_cors_allows_configured_local_origins_and_blocks_unknown_origins() -> None:
    """CORS allows localhost/127.0.0.1:3000 with X-API-Key and rejects untrusted origins."""
    app = create_app()
    with TestClient(app) as tc:
        for origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
            preflight = tc.options(
                "/api/v1/health",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-API-Key",
                },
            )
            assert preflight.status_code == 200
            assert preflight.headers.get("access-control-allow-origin") == origin
            assert "X-API-Key" in (preflight.headers.get("access-control-allow-headers") or "")

        evil = tc.get("/api/v1/health", headers={"Origin": "https://untrusted.example"})
        assert evil.status_code == 200
        assert evil.headers.get("access-control-allow-origin") is None
