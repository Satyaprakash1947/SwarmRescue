"""FastAPI entrypoint for SwarmRescue."""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from app.config import get_settings
from app.gemini_service import (
    GeminiConfigurationError,
    GeminiUpstreamError,
    analyze_swarm_telemetry,
    verify_model_availability,
)
from app.models import IncidentAnalysisResponse, SwarmTelemetryBatch
from app.simulation.engine import DisasterSimulation
from app.synthetic_data import generate_phase1_sample_telemetry

settings = get_settings()
sim = DisasterSimulation()

app = FastAPI(
    title="SwarmRescue API",
    version="0.1.0",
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
    """Return service health without exposing credentials."""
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
    }


@app.get("/api/v1/phase1/verify-model")
def verify_gemini_model() -> dict:
    """Verify configured Gemini model availability via client.models.list()."""
    current = get_settings()
    try:
        return verify_model_availability(current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --- Phase 2: Interactive 2D Disaster Simulation Endpoints ---


@app.get("/api/v1/sim/state")
def get_sim_state() -> dict:
    """Return the current 2D simulation state."""
    return sim.get_state()


@app.post("/api/v1/sim/start")
def start_sim() -> dict:
    """Mark simulation as running and advance one tick immediately."""
    sim.running = True
    sim.step()
    return sim.get_state()


@app.post("/api/v1/sim/pause")
def pause_sim() -> dict:
    """Pause the simulation."""
    sim.running = False
    return sim.get_state()


@app.post("/api/v1/sim/reset")
def reset_sim() -> dict:
    """Reset the simulation to T=0."""
    sim.reset()
    return sim.get_state()


@app.post("/api/v1/sim/step")
def step_sim() -> dict:
    """Advance the simulation by a single tick."""
    sim.step()
    return sim.get_state()


@app.post("/api/v1/sim/debris")
def spawn_debris(x: int | None = None, y: int | None = None) -> dict:
    """Spawn a dynamic obstacle on the disaster grid."""
    placed = sim.spawn_dynamic_obstacle(x=x, y=y)
    return {"placed": list(placed) if placed else None, "state": sim.get_state()}


@app.post("/api/v1/sim/analyze-live", response_model=IncidentAnalysisResponse)
def analyze_live_sim_telemetry() -> IncidentAnalysisResponse:
    """Send current live simulation telemetry to Gemini (never faked)."""
    current = get_settings()
    payload = sim.to_telemetry_batch()
    try:
        return analyze_swarm_telemetry(payload, current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/phase1/sample-telemetry", response_model=SwarmTelemetryBatch)
def get_sample_telemetry() -> SwarmTelemetryBatch:
    """Return synthetic 3-robot telemetry for Phase 1 testing."""
    return generate_phase1_sample_telemetry()


@app.post("/api/v1/phase1/analyze", response_model=IncidentAnalysisResponse)
def analyze_phase1_telemetry(
    batch: SwarmTelemetryBatch | None = None,
) -> IncidentAnalysisResponse:
    """Send 3-robot telemetry to the real Gemini API and return structured analysis."""
    current = get_settings()
    payload = batch or generate_phase1_sample_telemetry()
    try:
        return analyze_swarm_telemetry(payload, current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# --- Phase 2: Interactive 2D Disaster Simulation Endpoints ---


@app.get("/api/v1/sim/state")
def get_sim_state() -> dict:
    """Return the current 2D simulation state."""
    return sim.get_state()


@app.post("/api/v1/sim/start")
def start_sim() -> dict:
    """Mark simulation as running and advance one tick immediately."""
    sim.running = True
    sim.step()
    return sim.get_state()


@app.post("/api/v1/sim/pause")
def pause_sim() -> dict:
    """Pause the simulation."""
    sim.running = False
    return sim.get_state()


@app.post("/api/v1/sim/reset")
def reset_sim() -> dict:
    """Reset the simulation to T=0."""
    sim.reset()
    return sim.get_state()


@app.post("/api/v1/sim/step")
def step_sim() -> dict:
    """Advance the simulation by a single tick."""
    sim.step()
    return sim.get_state()


@app.post("/api/v1/sim/debris")
def spawn_debris(x: int | None = None, y: int | None = None) -> dict:
    """Spawn a dynamic obstacle on the disaster grid."""
    placed = sim.spawn_dynamic_obstacle(x=x, y=y)
    return {"placed": list(placed) if placed else None, "state": sim.get_state()}


@app.post("/api/v1/sim/analyze-live", response_model=IncidentAnalysisResponse)
def analyze_live_sim_telemetry() -> IncidentAnalysisResponse:
    """Send current live simulation telemetry to Gemini (never faked)."""
    current = get_settings()
    payload = sim.to_telemetry_batch()
    try:
        return analyze_swarm_telemetry(payload, current)
    except GeminiConfigurationError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except GeminiUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
