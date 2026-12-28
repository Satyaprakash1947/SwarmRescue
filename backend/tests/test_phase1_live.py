"""Live Gemini API Phase 1 tests (no hardcoded model IDs)."""

import pytest
from fastapi.testclient import TestClient
from app.config import get_settings
from app.main import app

client = TestClient(app)


@pytest.mark.live
def test_gemini_model_listed_via_models_list() -> None:
    settings = get_settings()
    resp = client.get("/api/v1/phase1/verify-model")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["configured_model"] == settings.gemini_model
    assert data["available"] is True
    assert data["total_models_listed"] > 0


@pytest.mark.live
def test_real_gemini_phase1_incident_analysis() -> None:
    settings = get_settings()
    sample = client.get("/api/v1/phase1/sample-telemetry").json()
    resp = client.post("/api/v1/phase1/analyze", json=sample)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["simulation_label"] == "SYNTHETIC_SIMULATION"
    assert data["model_used"] == settings.gemini_model
    analysis = data["analysis"]
    assert analysis["severity_level"] in {"LOW", "MODERATE", "HIGH", "CRITICAL"}
    assert len(analysis["robot_assessments"]) == 3
    assert len(analysis["recommended_swarm_orders"]) >= 1
    assert 0.0 <= analysis["confidence_score"] <= 1.0
