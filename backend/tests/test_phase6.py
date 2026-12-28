"""Automated Phase 6 tests: Session isolation, Firestore/Local persistence, and Cloud Run health."""

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_cross_user_session_isolation() -> None:
    s1 = {"X-Session-ID": "judge-tab-alpha"}
    s2 = {"X-Session-ID": "judge-tab-beta"}

    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar", headers=s1)
    client.post("/api/v1/sim/reset?scenario_id=corridor_collapse", headers=s2)

    for _ in range(4):
        client.post("/api/v1/sim/step", headers=s1)

    state1 = client.get("/api/v1/sim/state", headers=s1).json()
    state2 = client.get("/api/v1/sim/state", headers=s2).json()

    assert state1["session_id"] == "judge-tab-alpha"
    assert state2["session_id"] == "judge-tab-beta"
    assert state1["tick"] == 4
    assert state2["tick"] == 0
    assert state1["scenario_id"] == "earthquake_sar"
    assert state2["scenario_id"] == "corridor_collapse"


def test_persistence_fallback_records_meaningful_events() -> None:
    headers = {"X-Session-ID": "persist-test-session"}
    client.post("/api/v1/sim/reset?scenario_id=earthquake_sar", headers=headers)
    for _ in range(10):
        client.post("/api/v1/sim/step", headers=headers)

    prop = client.post(
        "/api/v1/approvals/propose",
        json={
            "mission_objective": "Inspect (4, 4)",
            "mission_type": "VERIFY_SURVIVOR",
            "target_x": 4,
            "target_y": 4,
        },
        headers=headers,
    ).json()["proposal"]
    client.post(f"/api/v1/approvals/{prop['mission_id']}/approve", headers=headers)

    summary = client.get("/api/v1/persistence/session", headers=headers).json()
    assert summary["session_id"] == "persist-test-session"
    assert summary["storage_mode"] in {"FIRESTORE", "LOCAL_FALLBACK"}
    if summary["storage_mode"] == "LOCAL_FALLBACK":
        cols = summary["collections"]
        assert cols.get("meta", 0) >= 1
        assert cols.get("analytics_snapshots", 0) >= 1
        assert cols.get("mission_proposals", 0) >= 1
        assert cols.get("human_decisions", 0) >= 1
