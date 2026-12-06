"""Startup, health endpoint, and constant-time secret dependency tests."""

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.deps import verify_api_key, verify_webhook_secret
from app.config import Settings, get_settings


def test_health_endpoint_ok(client: TestClient) -> None:
    """GET /api/v1/health reports healthy status and omits secrets."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database_status"] == "ok"
    assert payload["llm_provider"] == "mock"
    assert payload["followup_mode"] == "simulated"
    assert payload["rubric_version"] == "v1.0"
    assert "gemini_api_key" not in payload
    assert "webhook_secret" not in payload
    assert "app_api_key" not in payload


def test_webhook_secret_dependency_fail_closed() -> None:
    """Webhook auth fails closed when secret is unset or mismatched, and passes when matched."""
    app = FastAPI()

    @app.post("/hook", dependencies=[Depends(verify_webhook_secret)])
    def hook() -> dict[str, str]:
        return {"ok": "yes"}

    # Unconfigured secret fails closed
    app.dependency_overrides[get_settings] = lambda: Settings(webhook_secret="")
    with TestClient(app) as test_client:
        resp = test_client.post("/hook", headers={"X-Webhook-Secret": "anything"})
        assert resp.status_code == 401

    # Configured secret checks exact match
    app.dependency_overrides[get_settings] = lambda: Settings(webhook_secret="top-secret-value")
    with TestClient(app) as test_client:
        assert test_client.post("/hook").status_code == 401
        assert test_client.post("/hook", headers={"X-Webhook-Secret": "wrong"}).status_code == 401
        ok_resp = test_client.post("/hook", headers={"X-Webhook-Secret": "top-secret-value"})
        assert ok_resp.status_code == 200
        assert ok_resp.json() == {"ok": "yes"}


def test_api_key_dependency_fail_closed() -> None:
    """Internal API auth fails closed when key is unset or invalid, and passes when valid."""
    app = FastAPI()

    @app.get("/protected", dependencies=[Depends(verify_api_key)])
    def protected() -> dict[str, str]:
        return {"ok": "yes"}

    app.dependency_overrides[get_settings] = lambda: Settings(app_api_key="")
    with TestClient(app) as test_client:
        assert test_client.get("/protected", headers={"X-API-Key": "any"}).status_code == 401

    app.dependency_overrides[get_settings] = lambda: Settings(app_api_key="api-secret-key")
    with TestClient(app) as test_client:
        assert test_client.get("/protected").status_code == 401
        assert test_client.get("/protected", headers={"X-API-Key": "bad"}).status_code == 401
        assert (
            test_client.get("/protected", headers={"X-API-Key": "api-secret-key"}).status_code
            == 200
        )


def test_settings_supports_backend_api_key_fallback_and_strips_whitespace() -> None:
    """Blank APP_API_KEY falls back to BACKEND_API_KEY and strips secret whitespace."""
    fallback = Settings(_env_file=None, app_api_key="", backend_api_key="  shared-key-123  ")
    assert fallback.app_api_key == "shared-key-123"

    explicit = Settings(
        _env_file=None,
        app_api_key=" primary-key ",
        backend_api_key="secondary-key",
    )
    assert explicit.app_api_key == "primary-key"

    empty = Settings(_env_file=None, app_api_key="   ", backend_api_key="   ")
    assert empty.app_api_key == ""
