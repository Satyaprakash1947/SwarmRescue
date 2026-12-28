"""Offline Phase 1 tests (no live Gemini network calls, no hardcoded model IDs)."""

from fastapi.testclient import TestClient
from app.config import get_settings
from app.gemini_service import redact_credentials
from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    settings = get_settings()
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["simulation_label"] == "SYNTHETIC_SIMULATION"
    assert data["gemini_model"] == settings.gemini_model
    assert isinstance(data["api_key_configured"], bool)


def test_sample_telemetry_has_three_robots() -> None:
    resp = client.get("/api/v1/phase1/sample-telemetry")
    assert resp.status_code == 200
    data = resp.json()
    assert data["simulation_label"] == "SYNTHETIC_SIMULATION"
    assert len(data["robots"]) == 3


def test_credential_redaction() -> None:
    fake_secret = "AQ.Ab8RN6TestSecretValue1234567890"
    msg = f"Request failed for key={fake_secret} with token {fake_secret}"
    redacted = redact_credentials(msg, fake_secret)
    assert fake_secret not in redacted
    assert "[REDACTED" in redacted
