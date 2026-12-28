"""FastAPI entrypoint for SwarmRescue (Phases 1-6, Cloud Run + Firestore ready)."""

from collections import OrderedDict
import os
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.config import get_settings
from app.gemini_service import (
    GeminiBusyError,
    GeminiConfigurationError,
    GeminiUpstreamError,
    analyze_multimodal_snapshot_async,
    analyze_swarm_telemetry,
    ask_mission_commander_async,
    generate_advanced_intelligence_async,
    verify_model_availability,
)
from app.models import (
    AdvancedIntelligenceResponse,
    CommanderQueryRequest,
    CommanderQueryResponse,
    IncidentAnalysisResponse,
    MissionModifyRequest,
    MissionProposalCreate,
    MultimodalMapRequest,
    MultimodalMapResponse,
    SwarmTelemetryBatch,
)
from app.persistence import MissionPersistence
from app.simulation.allocator import score_robots_for_task
from app.simulation.engine import DisasterSimulation
from app.synthetic_data import generate_phase1_sample_telemetry

settings = get_settings()
persistence = MissionPersistence(project_id=settings.gcp_project_id)

MAX_SESSIONS = 40
_sessions: OrderedDict[str, DisasterSimulation] = OrderedDict()

# Default session instance preserved for direct imports in unit tests
sim = DisasterSimulation(session_id="default", persistence=persistence)
_sessions["default"] = sim


def get_session_sim(x_session_id: str | None = None) -> DisasterSimulation:
    """Return an isolated DisasterSimulation per client session ID to prevent cross-user leakage."""
    sid = (x_session_id or "default").strip()[:64] or "default"
    if sid in _sessions:
        _sessions.move_to_end(sid)
        return _sessions[sid]
    instance = DisasterSimulation(session_id=sid, persistence=persistence)
    _sessions[sid] = instance
    while len(_sessions) > MAX_SESSIONS:
        oldest_key = next(iter(_sessions))
        if oldest_key == "default":
            break
        _sessions.pop(oldest_key, None)
    return instance


app = FastAPI(
    title="SwarmRescue API",
    version="1.0.0",
    description="Multi-robot disaster response & Gemini reasoning backend (Synthetic Simulation)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check() -> dict:
    """Return service health and persistence status without exposing credentials."""
    current = get_settings()
    key_configured = bool(
        current.gemini_api_key and current.gemini_api_key != "your_gemini_api_key_here"
    )
    return {
        "status": "ok",
        "simulation_label": "SYNTHETIC_SIMULATION",
        "gemini_model": current.gemini_model,
        "gcp_project_id": current.gcp_project_id,
        "api_key_configured": key_configured,
        "persistence": persistence.status(),
        "active_sessions": len(_sessions),
    }


# --- Phase 1 Endpoints ---


@app.get("/api/v1/phase1/verify-model")
def verify_gemini_model() -> dict:
    current = get_settings()
    try:
        return verify_model_availability(current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/phase1/sample-telemetry", response_model=SwarmTelemetryBatch)
def get_sample_telemetry() -> SwarmTelemetryBatch:
    return generate_phase1_sample_telemetry()


@app.post("/api/v1/phase1/analyze", response_model=IncidentAnalysisResponse)
def analyze_phase1_telemetry(
    batch: SwarmTelemetryBatch | None = None,
) -> IncidentAnalysisResponse:
    current = get_settings()
    payload = batch or generate_phase1_sample_telemetry()
    try:
        return analyze_swarm_telemetry(payload, current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --- Phase 2 & 3: Simulation, Scenarios, Faults, Allocation ---


@app.get("/api/v1/sim/state")
def get_sim_state(x_session_id: str | None = Header(default=None)) -> dict:
    return get_session_sim(x_session_id).get_state()


@app.post("/api/v1/sim/start")
def start_sim(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    if not s.emergency_stopped:
        s.running = True
        s.step()
    return s.get_state()


@app.post("/api/v1/sim/pause")
def pause_sim(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    s.running = False
    return s.get_state()


@app.post("/api/v1/sim/reset")
def reset_sim(
    scenario_id: str | None = Query(default=None),
    x_session_id: str | None = Header(default=None),
) -> dict:
    s = get_session_sim(x_session_id)
    s.reset(scenario_id=scenario_id)
    return s.get_state()


@app.post("/api/v1/sim/step")
def step_sim(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    s.step()
    return s.get_state()


@app.post("/api/v1/sim/speed")
def set_sim_speed(
    multiplier: float = Query(..., ge=0.5, le=5.0),
    x_session_id: str | None = Header(default=None),
) -> dict:
    s = get_session_sim(x_session_id)
    s.speed_multiplier = multiplier
    return s.get_state()


@app.post("/api/v1/sim/debris")
def spawn_debris(
    x: int | None = None,
    y: int | None = None,
    x_session_id: str | None = Header(default=None),
) -> dict:
    s = get_session_sim(x_session_id)
    placed = s.spawn_dynamic_obstacle(x=x, y=y)
    return {"placed": list(placed) if placed else None, "state": s.get_state()}


@app.post("/api/v1/sim/emergency-stop")
def emergency_stop(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    s.emergency_stop()
    persistence.save_human_decision(s.session_id, "ALL", "EMERGENCY_STOP", "Operator triggered E-Stop")
    return s.get_state()


@app.post("/api/v1/sim/clear-emergency-stop")
def clear_emergency_stop(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    s.clear_emergency_stop()
    return s.get_state()


@app.post("/api/v1/sim/robots/{robot_id}/disconnect")
def disconnect_robot(
    robot_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    result = s.disconnect_robot(robot_id)
    if result.get("reassignment_proposal"):
        persistence.save_proposal(s.session_id, result["reassignment_proposal"])
    return {"result": result, "state": s.get_state()}


@app.post("/api/v1/sim/robots/{robot_id}/restore")
def restore_robot(
    robot_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    result = s.restore_robot(robot_id)
    return {"result": result, "state": s.get_state()}


@app.post("/api/v1/sim/robots/{robot_id}/low-battery")
def trigger_low_battery(
    robot_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    result = s.trigger_low_battery(robot_id)
    return {"result": result, "state": s.get_state()}


@app.post("/api/v1/sim/robots/{robot_id}/sensor-conflict")
def inject_sensor_conflict(
    robot_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    result = s.inject_sensor_conflict(robot_id)
    if "report_id" in result:
        persistence.save_evidence(s.session_id, result)
    return {"result": result, "state": s.get_state()}


@app.get("/api/v1/sim/allocate")
def preview_task_allocation(
    target_x: int,
    target_y: int,
    task_type: str = "ASSIST_SURVIVOR",
    x_session_id: str | None = Header(default=None),
) -> dict:
    s = get_session_sim(x_session_id)
    return score_robots_for_task(
        s.robots, s.known_grid, (target_x, target_y), task_type, hazard_zones=s.hazard_zones
    )


# --- Phase 4: Human-in-the-Loop Approvals ---


@app.get("/api/v1/approvals")
def list_approvals(x_session_id: str | None = Header(default=None)) -> list[dict]:
    return get_session_sim(x_session_id).approvals.list_proposals()


@app.post("/api/v1/approvals/propose")
def create_manual_proposal(
    req: MissionProposalCreate, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    scoring = score_robots_for_task(
        s.robots,
        s.known_grid,
        (req.target_x, req.target_y),
        req.mission_type,
        hazard_zones=s.hazard_zones,
    )
    if not scoring["selected_robot"]:
        raise HTTPException(status_code=400, detail="No eligible robot satisfies hard constraints.")
    best = scoring["eligible_robots"][0]
    valid_ev, _ = s.evidence.validate_ids(req.supporting_evidence)
    proposal = s.approvals.create_proposal(
        mission_objective=req.mission_objective,
        mission_type=req.mission_type,
        assigned_robot=best["robot_id"],
        target_coordinates=[req.target_x, req.target_y],
        estimated_path_length=best["estimated_path_length"],
        battery_cost_estimate=best["estimated_battery_cost"],
        risk_assessment=scoring["risk_level"],
        supporting_evidence=valid_ev,
        ai_explanation=req.ai_explanation or f"Proposed via deterministic allocator ({best['total_score']}).",
        alternative_robot_options=scoring["eligible_robots"],
        created_tick=s.tick_count,
    )
    s._log_event("SYSTEM", "WARNING", f"Mission {proposal.mission_id} awaiting approval.", mission_ref=proposal.mission_id)
    persistence.save_proposal(s.session_id, proposal.to_dict())
    return {"proposal": proposal.to_dict(), "state": s.get_state()}


@app.post("/api/v1/approvals/{mission_id}/approve")
def approve_mission(
    mission_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    ok, msg, proposal = s.approvals.revalidate_and_approve(mission_id, s)
    if not ok:
        raise HTTPException(status_code=409, detail=msg)
    persistence.save_human_decision(s.session_id, mission_id, "APPROVE", msg)
    if proposal:
        persistence.save_proposal(s.session_id, proposal.to_dict())
    return {"message": msg, "proposal": proposal.to_dict() if proposal else None, "state": s.get_state()}


@app.post("/api/v1/approvals/{mission_id}/reject")
def reject_mission(
    mission_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    proposal = s.approvals.reject(mission_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Pending mission not found.")
    s._log_event("OPERATOR", "INFO", f"Rejected {mission_id}.", mission_ref=mission_id)
    persistence.save_human_decision(s.session_id, mission_id, "REJECT", proposal.decision_note)
    return {"proposal": proposal.to_dict(), "state": s.get_state()}


@app.post("/api/v1/approvals/{mission_id}/cancel")
def cancel_mission(
    mission_id: str, x_session_id: str | None = Header(default=None)
) -> dict:
    s = get_session_sim(x_session_id)
    proposal = s.approvals.cancel(mission_id)
    if not proposal:
        raise HTTPException(status_code=404, detail="Mission not found or already closed.")
    s._log_event("OPERATOR", "INFO", f"Cancelled {mission_id}.", mission_ref=mission_id)
    persistence.save_human_decision(s.session_id, mission_id, "CANCEL", proposal.decision_note)
    return {"proposal": proposal.to_dict(), "state": s.get_state()}


@app.post("/api/v1/approvals/{mission_id}/modify")
def modify_mission(
    mission_id: str,
    req: MissionModifyRequest,
    x_session_id: str | None = Header(default=None),
) -> dict:
    s = get_session_sim(x_session_id)
    ok, msg, proposal = s.approvals.modify(
        mission_id, s, assigned_robot=req.assigned_robot, target_coordinates=req.target_coordinates
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    persistence.save_human_decision(s.session_id, mission_id, "MODIFY", msg)
    return {"message": msg, "proposal": proposal.to_dict() if proposal else None, "state": s.get_state()}


# --- Phase 4: Gemini Intelligence, Commander & Multimodal ---


@app.post("/api/v1/sim/analyze-live", response_model=IncidentAnalysisResponse)
def analyze_live_sim_telemetry(
    x_session_id: str | None = Header(default=None),
) -> IncidentAnalysisResponse:
    current = get_settings()
    s = get_session_sim(x_session_id)
    payload = s.to_telemetry_batch()
    try:
        res = analyze_swarm_telemetry(payload, current)
        persistence.save_gemini_analysis(s.session_id, "phase1_live", res.model_dump())
        return res
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/intel/analyze", response_model=AdvancedIntelligenceResponse)
async def analyze_advanced_intel(
    force: bool = False, x_session_id: str | None = Header(default=None)
) -> AdvancedIntelligenceResponse:
    current = get_settings()
    s = get_session_sim(x_session_id)
    try:
        res = await generate_advanced_intelligence_async(s, current, force=force)
        if not res.cached:
            persistence.save_gemini_analysis(s.session_id, "incident_intelligence", res.model_dump())
        return res
    except GeminiBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/commander/ask", response_model=CommanderQueryResponse)
async def query_commander(
    req: CommanderQueryRequest, x_session_id: str | None = Header(default=None)
) -> CommanderQueryResponse:
    current = get_settings()
    s = get_session_sim(x_session_id)
    try:
        res = await ask_mission_commander_async(req.question, s, current)
        persistence.save_gemini_analysis(
            s.session_id,
            "commander_qa",
            {"question": req.question, "answer": res.answer, "tools": res.tools_called, "latency_ms": res.latency_ms},
        )
        return res
    except GeminiBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/intel/multimodal", response_model=MultimodalMapResponse)
async def analyze_map_snapshot(
    req: MultimodalMapRequest, x_session_id: str | None = Header(default=None)
) -> MultimodalMapResponse:
    current = get_settings()
    s = get_session_sim(x_session_id)
    try:
        res = await analyze_multimodal_snapshot_async(req.image_base64, s, current)
        persistence.save_gemini_analysis(s.session_id, "multimodal_map", res.model_dump())
        return res
    except GeminiBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/persistence/session")
def get_persistence_summary(x_session_id: str | None = Header(default=None)) -> dict:
    s = get_session_sim(x_session_id)
    return persistence.get_session_summary(s.session_id)


# --- Phase 6: Serve Frontend Production Build in Cloud Run / Single-Container Mode ---
_STATIC_DIR = Path(
    os.getenv(
        "STATIC_FILES_DIR",
        str(Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"),
    )
)

if _STATIC_DIR.is_dir() and (_STATIC_DIR / "index.html").is_file():
    assets_dir = _STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        candidate = (_STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and _STATIC_DIR.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        return FileResponse(str(_STATIC_DIR / "index.html"))
