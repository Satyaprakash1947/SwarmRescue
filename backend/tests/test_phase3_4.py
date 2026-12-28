"""Automated offline tests for Phase 3 & Phase 4 capabilities."""

from fastapi.testclient import TestClient
from app.config import Settings
from app.gemini_service import GeminiUpstreamError, generate_advanced_intelligence
from app.main import app, sim

client = TestClient(app)


def test_dynamic_allocation_and_scoring_breakdown() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    resp = client.get("/api/v1/sim/allocate?target_x=4&target_y=4&task_type=ASSIST_SURVIVOR")
    assert resp.status_code == 200
    data = resp.json()
    assert data["selected_robot"] in {"SR-01", "SR-02", "SR-03"}
    assert len(data["eligible_robots"]) == 3
    for entry in data["eligible_robots"]:
        assert set(entry["breakdown"].keys()) == {
            "priority",
            "battery",
            "distance",
            "capability",
            "safety",
            "comms",
        }


def test_robot_disconnection_and_reassignment_proposal() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    client.post("/api/v1/sim/step")
    disc = client.post("/api/v1/sim/robots/SR-01/disconnect")
    assert disc.status_code == 200
    payload = disc.json()
    proposal = payload["result"]["reassignment_proposal"]
    assert proposal is not None
    assert proposal["approval_status"] == "PENDING"
    assert proposal["assigned_robot"] in {"SR-02", "SR-03"}

    # Approve revised assignment
    mid = proposal["mission_id"]
    app_resp = client.post(f"/api/v1/approvals/{mid}/approve")
    assert app_resp.status_code == 200
    assert app_resp.json()["proposal"]["approval_status"] == "APPROVED"


def test_human_approval_reject_modify_cancel_and_stale() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    create = client.post(
        "/api/v1/approvals/propose",
        json={
            "mission_objective": "Verify sector (3, 3)",
            "mission_type": "VERIFY_SURVIVOR",
            "target_x": 3,
            "target_y": 3,
            "supporting_evidence": [],
        },
    )
    assert create.status_code == 200
    mid = create.json()["proposal"]["mission_id"]

    # Modify
    mod = client.post(f"/api/v1/approvals/{mid}/modify", json={"assigned_robot": "SR-02"})
    assert mod.status_code == 200
    assert mod.json()["proposal"]["assigned_robot"] == "SR-02"

    # Advance beyond STALE_TICK_THRESHOLD (25 ticks) -> approval must be rejected as STALE
    for _ in range(27):
        client.post("/api/v1/sim/step")
    stale_resp = client.post(f"/api/v1/approvals/{mid}/approve")
    assert stale_resp.status_code == 409
    assert "stale" in stale_resp.json()["detail"].lower()


def test_emergency_stop_halts_simulation() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    client.post("/api/v1/sim/start")
    t1 = client.get("/api/v1/sim/state").json()["tick"]
    estop = client.post("/api/v1/sim/emergency-stop").json()
    assert estop["emergency_stopped"] is True
    assert estop["running"] is False

    # Stepping while emergency stopped must not advance tick
    after = client.post("/api/v1/sim/step").json()
    assert after["tick"] == t1


def test_invalid_evidence_ids_rejected_and_ground_truth_isolated() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    valid, invalid = sim.evidence.validate_ids(["OBS-9999", "FAKE-123"])
    assert valid == []
    assert set(invalid) == {"OBS-9999", "FAKE-123"}

    # Ground truth must never be exposed in Gemini context or normal operator state
    ctx = sim.to_gemini_context()
    assert "truth_grid" not in ctx
    assert ctx["detected_survivors"] == []
    state = client.get("/api/v1/sim/state").json()
    assert state["survivors"] == []


def test_gemini_failure_does_not_break_simulation_and_redacts_key() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    bad_settings = Settings(
        gemini_api_key="AQ.FakeSecretKeyShouldBeRedacted12345",
        gemini_model="gemini-helium",
        gcp_project_id="gen-lang-client-0051684219",
        gcp_project_number="367973581718",
    )
    try:
        generate_advanced_intelligence(sim, bad_settings, force=True)
    except GeminiUpstreamError as exc:
        assert "AQ.FakeSecretKeyShouldBeRedacted12345" not in str(exc)

    # Simulation still steps cleanly
    stepped = client.post("/api/v1/sim/step").json()
    assert stepped["tick"] == 1


def test_sr02_failure_recovery_and_completion() -> None:
    """Regression: SR-02 gets pending mission -> SR-02 disconnects -> invalidated -> reassigned -> approved -> completed."""
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    # Step until area around (4, 4) is explored
    for _ in range(5):
        client.post("/api/v1/sim/step")

    # 1. Propose mission where SR-02 (MEDIC_EXTRACTOR) is selected
    prop = client.post(
        "/api/v1/approvals/propose",
        json={
            "mission_objective": "Assist survivor pocket at (4, 4)",
            "mission_type": "ASSIST_SURVIVOR",
            "target_x": 4,
            "target_y": 4,
        },
    ).json()["proposal"]
    assert prop["assigned_robot"] == "SR-02"
    orig_id = prop["mission_id"]

    # 2. Disconnect SR-02 specifically
    disc = client.post("/api/v1/sim/robots/SR-02/disconnect").json()["result"]
    # 3. Original mission invalidated
    assert orig_id in disc["invalidated_missions"]
    # 4-6. Alternative capable robot selected (different from SR-02)
    re_prop = disc["reassignment_proposal"]
    assert re_prop is not None
    assert re_prop["assigned_robot"] in {"SR-01", "SR-03"}
    assert "SR-02 disconnected" in re_prop["ai_explanation"]

    # 7. Human approval
    app_res = client.post(f"/api/v1/approvals/{re_prop['mission_id']}/approve").json()
    assert app_res["proposal"]["approval_status"] == "APPROVED"

    # 8. Step until mission completes
    for _ in range(25):
        state = client.post("/api/v1/sim/step").json()
        matched = next((p for p in state["proposals"] if p["mission_id"] == re_prop["mission_id"]), None)
        if matched and matched["approval_status"] == "EXECUTED":
            break
    assert matched is not None
    assert matched["approval_status"] == "EXECUTED"


def test_no_eligible_robot_when_all_disconnected() -> None:
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar")
    client.post("/api/v1/sim/robots/SR-01/disconnect")
    client.post("/api/v1/sim/robots/SR-02/disconnect")
    res = client.post("/api/v1/sim/robots/SR-03/disconnect").json()["result"]
    assert res["no_eligible_robot"] is True
    assert res["reassignment_proposal"] is None
    assert "No eligible robot" in res["no_eligible_reason"]
