"""Real Gemini API integration: Phase 1, Phase 4 Async Intelligence, Commander Tools & Multimodal."""

import asyncio
import base64
import hashlib
import json
import re
import time
from typing import Any
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from app.config import Settings
from app.models import (
    AdvancedIntelligenceResponse,
    AdvancedIntelligenceSchema,
    CommanderQueryResponse,
    IncidentAnalysisResponse,
    IncidentAnalysisSchema,
    MultimodalMapResponse,
    MultimodalMapSchema,
    SwarmTelemetryBatch,
)
from app.simulation.allocator import score_robots_for_task
from app.simulation.grid import BLOCKED_CELLS, UNKNOWN, astar_path

MAX_API_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 2.0
INTEL_COOLDOWN_SECONDS = 4.0
PER_ATTEMPT_TIMEOUT_MS = 45_000

SYSTEM_INSTRUCTION = (
    "You are an autonomous robotics incident commander AI for SwarmRescue. "
    "Analyze synthetic multi-robot disaster telemetry concisely. "
    "Reference exact robot IDs and observation IDs from the provided context. "
    "Never fabricate sensor readings or observation IDs."
)

_intel_cache: dict[str, Any] = {
    "timestamp": 0.0,
    "context_hash": "",
    "response": None,
}
_intel_lock = asyncio.Lock()
_commander_lock = asyncio.Lock()
_multimodal_lock = asyncio.Lock()


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or invalid."""


class GeminiUpstreamError(RuntimeError):
    """Raised when the Gemini API call fails."""


class GeminiBusyError(RuntimeError):
    """Raised when an overlapping Gemini request is already in flight."""


def redact_credentials(message: str, api_key: str = "") -> str:
    """Redact API keys or bearer tokens from any error string before returning or logging."""
    redacted = message
    if api_key:
        redacted = redacted.replace(api_key, "[REDACTED_API_KEY]")
    redacted = re.sub(
        r"(AIza[0-9A-Za-z_-]{10,}|AQ\.[0-9A-Za-z_-]{10,})",
        "[REDACTED_API_KEY]",
        redacted,
    )
    redacted = re.sub(r"(key=)[^&\s\"']+", r"\1[REDACTED]", redacted, flags=re.IGNORECASE)
    return redacted


def _require_client(settings: Settings) -> genai.Client:
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured in backend/.env.")
    import os
    use_enterprise = os.getenv("GEMINI_USE_ENTERPRISE", "").lower() == "true"
    return genai.Client(
        enterprise=True if use_enterprise else None,
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=PER_ATTEMPT_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def _thinking_cfg(model_name: str) -> types.ThinkingConfig | None:
    if "helium" in model_name:
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
    if "gemini-4" in model_name:
        return types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW)
    return None


def _call_with_retry(fn: Any, api_key: str) -> Any:
    """Execute a synchronous Gemini SDK call with up to 3 attempts and exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(MAX_API_ATTEMPTS):
        try:
            return fn()
        except genai_errors.ServerError as exc:
            last_exc = exc
            if attempt < MAX_API_ATTEMPTS - 1 and getattr(exc, "code", None) in (500, 502, 503, 504):
                time.sleep(BASE_BACKOFF_SECONDS * (2**attempt))
                continue
            safe_msg = redact_credentials(str(exc), api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc
        except Exception as exc:
            safe_msg = redact_credentials(str(exc), api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc

    safe_msg = redact_credentials(str(last_exc), api_key)
    raise GeminiUpstreamError(
        f"Gemini API request failed after {MAX_API_ATTEMPTS} attempts: {safe_msg}"
    )


async def _acall_with_retry(coro_fn: Any, api_key: str) -> Any:
    """Execute an async Gemini SDK call with up to 3 attempts and exponential backoff."""
    last_exc: Exception | None = None
    for attempt in range(MAX_API_ATTEMPTS):
        try:
            return await coro_fn()
        except genai_errors.ServerError as exc:
            last_exc = exc
            if attempt < MAX_API_ATTEMPTS - 1 and getattr(exc, "code", None) in (500, 502, 503, 504):
                await asyncio.sleep(BASE_BACKOFF_SECONDS * (2**attempt))
                continue
            safe_msg = redact_credentials(str(exc), api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc
        except Exception as exc:
            safe_msg = redact_credentials(str(exc), api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc

    safe_msg = redact_credentials(str(last_exc), api_key)
    raise GeminiUpstreamError(
        f"Gemini API request failed after {MAX_API_ATTEMPTS} attempts: {safe_msg}"
    )


def verify_model_availability(settings: Settings) -> dict[str, Any]:
    """Verify configured Gemini model availability via client.models.list()."""
    client = _require_client(settings)
    available_models = _call_with_retry(
        lambda: [
            m.name.split("/")[-1]
            for m in client.models.list()
            if getattr(m, "name", None)
        ],
        settings.gemini_api_key,
    )
    return {
        "configured_model": settings.gemini_model,
        "available": settings.gemini_model in available_models,
        "total_models_listed": len(available_models),
    }


def analyze_swarm_telemetry(
    batch: SwarmTelemetryBatch, settings: Settings
) -> IncidentAnalysisResponse:
    """Phase 1 structured incident analysis."""
    client = _require_client(settings)
    telemetry_json = json.dumps(batch.model_dump())
    prompt = (
        "Analyze this SYNTHETIC_SIMULATION 3-robot telemetry and return structured JSON.\n"
        f"Telemetry: {telemetry_json}"
    )

    response = _call_with_retry(
        lambda: client.models.generate_content(
            model=settings.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.2,
                max_output_tokens=2048,
                thinking_config=_thinking_cfg(settings.gemini_model),
                response_mime_type="application/json",
                response_schema=IncidentAnalysisSchema,
            ),
        ),
        settings.gemini_api_key,
    )

    if response.parsed is not None:
        parsed = (
            response.parsed
            if isinstance(response.parsed, IncidentAnalysisSchema)
            else IncidentAnalysisSchema.model_validate(response.parsed)
        )
    elif response.text:
        parsed = IncidentAnalysisSchema.model_validate_json(response.text)
    else:
        raise GeminiUpstreamError("Gemini API returned an empty response.")

    return IncidentAnalysisResponse(
        simulation_label="SYNTHETIC_SIMULATION",
        incident_id=batch.incident_id,
        model_used=settings.gemini_model,
        analysis=parsed,
    )


async def generate_advanced_intelligence_async(
    sim: Any, settings: Settings, force: bool = False
) -> AdvancedIntelligenceResponse:
    """Async Phase 4 real-time incident intelligence with lock, cooldown, dedup, and evidence validation."""
    if _intel_lock.locked():
        raise GeminiBusyError("Incident intelligence request is already in progress.")

    async with _intel_lock:
        context = sim.to_gemini_context()
        ctx_json = json.dumps(context, separators=(",", ":"), sort_keys=True)
        ctx_hash = hashlib.sha256(ctx_json.encode("utf-8")).hexdigest()[:16]
        now = time.monotonic()

        if (
            not force
            and _intel_cache["response"] is not None
            and (
                _intel_cache["context_hash"] == ctx_hash
                or (now - _intel_cache["timestamp"]) < INTEL_COOLDOWN_SECONDS
            )
        ):
            cached: AdvancedIntelligenceResponse = _intel_cache["response"]
            return cached.model_copy(update={"cached": True})

        client = _require_client(settings)
        prompt = (
            "Analyze this SYNTHETIC_SIMULATION disaster mission concisely. "
            "ONLY cite observation IDs (OBS-XXXX) present in recent_evidence_observations. "
            "Distinguish sensor confidence from your uncertainty.\n"
            f"Context:{ctx_json}"
        )

        t0 = time.perf_counter()
        response = await _acall_with_retry(
            lambda: client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.2,
                    max_output_tokens=2048,
                    thinking_config=_thinking_cfg(settings.gemini_model),
                    response_mime_type="application/json",
                    response_schema=AdvancedIntelligenceSchema,
                ),
            ),
            settings.gemini_api_key,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        sim.gemini_latencies_ms.append(latency_ms)

        if response.parsed is not None:
            parsed = (
                response.parsed
                if isinstance(response.parsed, AdvancedIntelligenceSchema)
                else AdvancedIntelligenceSchema.model_validate(response.parsed)
            )
        elif response.text:
            parsed = AdvancedIntelligenceSchema.model_validate_json(response.text)
        else:
            raise GeminiUpstreamError("Gemini API returned an empty intelligence response.")

        all_cited = list(parsed.supporting_evidence_ids)
        for obj in parsed.recommended_objectives:
            all_cited.extend(obj.supporting_evidence_ids)

        valid_ids, invalid_ids = sim.evidence.validate_ids(all_cited)
        parsed.supporting_evidence_ids = [eid for eid in parsed.supporting_evidence_ids if eid in valid_ids]
        for obj in parsed.recommended_objectives:
            obj.supporting_evidence_ids = [eid for eid in obj.supporting_evidence_ids if eid in valid_ids]

        sim._log_event(
            "GEMINI",
            "INFO",
            f"Incident intelligence generated ({latency_ms}ms; {len(valid_ids)} valid evidence refs).",
        )

        result = AdvancedIntelligenceResponse(
            simulation_label="SYNTHETIC_SIMULATION",
            model_used=settings.gemini_model,
            latency_ms=latency_ms,
            cached=False,
            validated_evidence_ids=valid_ids,
            rejected_evidence_ids=invalid_ids,
            intelligence=parsed,
        )
        _intel_cache["timestamp"] = now
        _intel_cache["context_hash"] = ctx_hash
        _intel_cache["response"] = result
        return result


def generate_advanced_intelligence(
    sim: Any, settings: Settings, force: bool = False
) -> AdvancedIntelligenceResponse:
    """Sync wrapper for offline unit tests."""
    return asyncio.run(generate_advanced_intelligence_async(sim, settings, force=force))


async def ask_mission_commander_async(
    question: str, sim: Any, settings: Settings
) -> CommanderQueryResponse:
    """Async Phase 4 conversational AI Commander with read-only function calling."""
    if _commander_lock.locked():
        raise GeminiBusyError("AI Commander request is already in progress.")

    async with _commander_lock:
        client = _require_client(settings)
        tools_called: list[str] = []
        proposed_holder: dict[str, Any] = {"proposal": None}

        def get_robot_status() -> dict[str, Any]:
            """Return live telemetry, battery, position, and status for all 3 robots."""
            tools_called.append("get_robot_status")
            return {"robots": sim.to_gemini_context()["robots"]}

        def get_discovered_map() -> dict[str, Any]:
            """Return summary of discovered free cells, obstacles, and unknown cells (never ground truth)."""
            tools_called.append("get_discovered_map")
            obstacles = [
                [x, y]
                for y in range(sim.height)
                for x in range(sim.width)
                if sim.known_grid[y][x] in BLOCKED_CELLS
            ]
            return {
                "width": sim.width,
                "height": sim.height,
                "discovered_obstacles": obstacles[:30],
                "total_discovered_obstacles": len(obstacles),
            }

        def get_detected_survivors() -> dict[str, Any]:
            """Return only detected or assisted survivors (never undetected survivors)."""
            tools_called.append("get_detected_survivors")
            return {"detected_survivors": sim.to_gemini_context()["detected_survivors"]}

        def get_mission_history() -> dict[str, Any]:
            """Return recent mission events and pending/approved proposals."""
            tools_called.append("get_mission_history")
            return {
                "events": sim.events[-10:],
                "proposals": sim.approvals.list_proposals()[:6],
            }

        def get_available_robots() -> dict[str, Any]:
            """Return robots that are currently connected and not offline."""
            tools_called.append("get_available_robots")
            return {
                "available_robots": [
                    {"robot_id": r.robot_id, "role": r.role, "battery_pct": r.battery_pct, "pos": [r.x, r.y]}
                    for r in sim.robots
                    if r.connected and r.status != "OFFLINE"
                ]
            }

        def calculate_path(start_x: int, start_y: int, goal_x: int, goal_y: int) -> dict[str, Any]:
            """Calculate A* path length on the currently discovered occupancy grid."""
            tools_called.append("calculate_path")
            path = astar_path(sim.known_grid, (start_x, start_y), (goal_x, goal_y))
            return {"reachable": len(path) > 0, "length": max(0, len(path) - 1)}

        def calculate_task_score(target_x: int, target_y: int, task_type: str) -> dict[str, Any]:
            """Score all eligible robots for a task at (target_x, target_y)."""
            tools_called.append("calculate_task_score")
            return score_robots_for_task(
                sim.robots, sim.known_grid, (target_x, target_y), task_type, hazard_zones=sim.hazard_zones
            )

        def get_hazard_report() -> dict[str, Any]:
            """Return recent gas hazard, dynamic debris, and sensor conflict observations."""
            tools_called.append("get_hazard_report")
            obs = sim.evidence.list_observations()
            hazards = [o for o in obs if o["observation_type"] in {"GAS_HAZARD", "DYNAMIC_DEBRIS", "SENSOR_CONFLICT", "COMMS_LOSS"}]
            return {"hazards": hazards[:8]}

        def get_exploration_coverage() -> dict[str, Any]:
            """Return current map exploration percentage and tick count."""
            tools_called.append("get_exploration_coverage")
            ctx = sim.to_gemini_context()
            return {"tick": ctx["tick"], "exploration_coverage_pct": ctx["exploration_coverage_pct"]}

        def propose_mission_for_approval(
            mission_objective: str,
            mission_type: str,
            target_x: int,
            target_y: int,
            rationale: str,
        ) -> dict[str, Any]:
            """Create a PENDING mission proposal for human approval (never executes directly)."""
            tools_called.append("propose_mission_for_approval")
            scoring = score_robots_for_task(
                sim.robots, sim.known_grid, (target_x, target_y), mission_type, hazard_zones=sim.hazard_zones
            )
            if not scoring["selected_robot"]:
                return {"created": False, "reason": "No eligible robot meets hard constraints."}
            best = scoring["eligible_robots"][0]
            proposal = sim.approvals.create_proposal(
                mission_objective=mission_objective,
                mission_type=mission_type,
                assigned_robot=best["robot_id"],
                target_coordinates=[target_x, target_y],
                estimated_path_length=best["estimated_path_length"],
                battery_cost_estimate=best["estimated_battery_cost"],
                risk_assessment=scoring["risk_level"],
                supporting_evidence=[o["report_id"] for o in sim.evidence.list_observations()[:2]],
                ai_explanation=rationale,
                alternative_robot_options=scoring["eligible_robots"],
                created_tick=sim.tick_count,
            )
            proposed_holder["proposal"] = proposal.to_dict()
            sim._log_event("GEMINI", "INFO", f"Proposed {proposal.mission_id} for human approval.", mission_ref=proposal.mission_id)
            return {"created": True, "mission_id": proposal.mission_id, "assigned_robot": best["robot_id"]}

        commander_tools = [
            get_robot_status,
            get_discovered_map,
            get_detected_survivors,
            get_mission_history,
            get_available_robots,
            calculate_path,
            calculate_task_score,
            get_hazard_report,
            get_exploration_coverage,
            propose_mission_for_approval,
        ]

        t0 = time.perf_counter()
        response = await _acall_with_retry(
            lambda: client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=(
                    "You are the SwarmRescue AI Mission Commander. Answer concisely using the "
                    "read-only tools. For action requests, call propose_mission_for_approval — "
                    "never claim to execute robot movement directly. Cite valid OBS-XXXX IDs.\n\n"
                    f"Operator Question: {question}"
                ),
                config=types.GenerateContentConfig(
                    tools=commander_tools,
                    temperature=0.2,
                    max_output_tokens=1536,
                    thinking_config=_thinking_cfg(settings.gemini_model),
                ),
            ),
            settings.gemini_api_key,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        sim.gemini_latencies_ms.append(latency_ms)

        answer_text = response.text or "No response text returned."
        cited = re.findall(r"OBS-\d{4}", answer_text)
        valid_ids, _ = sim.evidence.validate_ids(cited)

        return CommanderQueryResponse(
            simulation_label="SYNTHETIC_SIMULATION",
            model_used=settings.gemini_model,
            latency_ms=latency_ms,
            answer=answer_text,
            tools_called=tools_called,
            validated_evidence_ids=valid_ids,
            proposed_mission=proposed_holder["proposal"],
        )


async def analyze_multimodal_snapshot_async(
    image_base64: str, sim: Any, settings: Settings
) -> MultimodalMapResponse:
    """Async Phase 4 multimodal spatial analysis of the discovered 2D map PNG + compact telemetry."""
    if _multimodal_lock.locked():
        raise GeminiBusyError("Multimodal map analysis is already in progress.")

    async with _multimodal_lock:
        client = _require_client(settings)
        b64_clean = image_base64.split(",", 1)[-1].strip()
        try:
            img_bytes = base64.b64decode(b64_clean)
        except Exception as exc:
            raise GeminiUpstreamError(f"Invalid base64 map snapshot: {exc}") from exc

        ctx = sim.to_gemini_context()
        prompt = (
            "Analyze this discovered 2D disaster occupancy map snapshot and compact telemetry. "
            "Identify exploration gaps, blocked corridors, congested areas, and search strategies.\n"
            f"Context:{json.dumps(ctx, separators=(',', ':'))}"
        )

        t0 = time.perf_counter()
        response = await _acall_with_retry(
            lambda: client.aio.models.generate_content(
                model=settings.gemini_model,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/png"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.2,
                    max_output_tokens=1536,
                    thinking_config=_thinking_cfg(settings.gemini_model),
                    response_mime_type="application/json",
                    response_schema=MultimodalMapSchema,
                ),
            ),
            settings.gemini_api_key,
        )
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        sim.gemini_latencies_ms.append(latency_ms)

        if response.parsed is not None:
            parsed = (
                response.parsed
                if isinstance(response.parsed, MultimodalMapSchema)
                else MultimodalMapSchema.model_validate(response.parsed)
            )
        elif response.text:
            parsed = MultimodalMapSchema.model_validate_json(response.text)
        else:
            raise GeminiUpstreamError("Gemini multimodal returned an empty response.")

        unknown_count = sum(1 for row in sim.known_grid for c in row if c == UNKNOWN)
        blocked_count = sum(1 for row in sim.known_grid for c in row if c in BLOCKED_CELLS)
        validation_notes = [
            f"Verified {unknown_count} unexplored cells remaining on discovered occupancy grid.",
            f"Verified {blocked_count} discovered obstacle cells on occupancy grid.",
        ]

        return MultimodalMapResponse(
            simulation_label="SYNTHETIC_SIMULATION",
            model_used=settings.gemini_model,
            latency_ms=latency_ms,
            multimodal_available=True,
            validated_against_grid=validation_notes,
            analysis=parsed,
        )
