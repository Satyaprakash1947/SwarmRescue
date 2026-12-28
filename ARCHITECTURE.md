# SwarmRescue System Architecture

## Modular Layering

1. **`backend/app/simulation/grid.py` — Spatial Primitives**
   - 2D occupancy grid constants, 4-connected A* path planner (`astar_path`), 24-ray LiDAR ray-caster (`cast_lidar_rays`), and nearest-frontier explorer (`find_nearest_frontier`).

2. **`backend/app/simulation/allocator.py` — Deterministic Multi-Robot Coordinator**
   - Applies hard safety constraints (mesh connectivity, A* path existence on `known_grid`, battery reserve `>= 15%`) prior to weighted normalized scoring across priority, distance, battery, role capability, hazard safety, and connectivity.

3. **`backend/app/evidence.py` — Evidence Observation Registry**
   - Assigns immutable `OBS-XXXX` IDs to LiDAR, thermal, gas, conflict, and comms-loss events and validates every observation ID cited by Gemini.

4. **`backend/app/approvals.py` — Human-in-the-Loop Approval Center**
   - Enforces operator sign-off (`PENDING` → `APPROVED` / `REJECTED` / `CANCELLED` / `STALE` / `EXECUTED`) and revalidates simulation state immediately prior to dispatch.

5. **`backend/app/gemini_service.py` — Resilient Async Gemini Client**
   - Uses `google-genai` (`client.aio.models.generate_content`) with `HttpRetryOptions(attempts=1)` + controlled 3-attempt exponential backoff, `ThinkingLevel.MINIMAL` for low-latency `gemini-helium` structured JSON/tool execution, `asyncio.Lock` overlap prevention, cooldown caching, and regex credential redaction.

6. **`backend/app/persistence.py` — Cloud Firestore + Explicit Local Fallback**
   - Writes session metadata, evidence reports, mission proposals, human decisions, Gemini analyses, and 10-tick analytics snapshots to `swarmrescue_sessions/{session_id}/...` on project `gen-lang-client-0051684219` via ADC, degrading gracefully to `LOCAL_FALLBACK` JSON files if Firestore is unreachable.

7. **`frontend/src/` — Industrial Robotics Command Center**
   - Per-tab `X-Session-ID` isolation, aligned `80s` `AbortController` timeout with live elapsed seconds + Cancel/Retry controls, interactive 2D Canvas, 4-tab Gemini Intelligence panel, Recharts live telemetry analytics, and an 11-stage Guided Presentation Mode.
