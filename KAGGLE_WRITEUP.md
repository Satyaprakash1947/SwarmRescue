# SwarmRescue: AI-Assisted Multi-Robot Disaster Rescue Coordination with Gemini

**Subtitle:** Combining deterministic multi-robot A* navigation, simulated 2D LiDAR mapping, and normalized task allocation with Google Gemini (`gemini-helium`) evidence-based incident intelligence and Human-in-the-Loop mission approval.

- **Event:** Google Gemini 4 Sprints — Hyderabad (`gemini-sprints26hyd-1344`)
- **Live Cloud Run Deployment:** https://swarmrescue-444538962032.asia-south1.run.app
- **GitHub Repository:** https://github.com/Satyaprakash1947/SwarmRescue
- **Merged Pull Request:** https://github.com/Satyaprakash1947/SwarmRescue/pull/1

---

## 1. Problem Statement
In collapsed buildings following earthquakes or industrial accidents, first responders face toxic gas pockets, shifting rubble, intermittent mesh communications, and conflicting thermal/acoustic sensor readings. Operators cannot manually pilot multiple robots simultaneously through hazardous corridors, yet fully autonomous AI execution without human oversight is unsafe in life-critical rescue missions.

## 2. Solution Overview
**SwarmRescue** bridges deterministic multi-robot autonomy and frontier multimodal LLM reasoning (`gemini-helium` via the unified `google-genai` SDK). Three heterogeneous robots — **SR-01 (Scout)**, **SR-02 (Medic/Extractor)**, and **SR-03 (Comms Relay)** — explore an unknown `24 × 16` disaster grid (`SYNTHETIC_SIMULATION`), mapping obstacles via simulated 24-ray 2D LiDAR and navigating via 4-connected A* path planning, while **Gemini** synthesizes discovered evidence into structured incident intelligence, answers natural-language operator queries via read-only tools, interprets live 2D map snapshots, and proposes missions to a strict **Human-in-the-Loop (HITL) Approval Center**.

## 3. System Architecture
- **Frontend (`React 19 + TypeScript + Vite + Recharts + Lucide`):** Industrial dark-navy Mission Control Dashboard with live 2D HTML5 Canvas (occupancy fog-of-war, animated LiDAR rays, A* routes, click-to-spawn debris, pan/zoom/follow), 8 real-time KPI cards, 4-tab Gemini Intelligence & Approval Center, 11-stage Guided Presentation Mode, and recorded telemetry analytics.
- **Backend (`Python 3.13 + FastAPI + Pydantic v2`):** Session-isolated (`X-Session-ID`) simulation engine, deterministic task allocator, `OBS-XXXX` evidence validator, state-revalidating approval engine, async `google-genai` service, and official `google-cloud-firestore` persistence (with explicit `LOCAL_FALLBACK`).
- **Cloud Deployment (`Google Cloud Run + Secret Manager + Firestore`):** Multi-stage `Dockerfile` serving the compiled React SPA and FastAPI REST endpoints on `0.0.0.0:${PORT:-8080}` under non-root `appuser`.

## 4. Google Gemini Integration (`gemini-helium`)
1. **Real-Time Incident Intelligence (`POST /api/v1/intel/analyze`):**
   - Uses `client.aio.models.generate_content` with `ThinkingConfig(thinking_level=ThinkingLevel.MINIMAL)` and Pydantic `AdvancedIntelligenceSchema` to produce incident summaries, priority rankings, risk assessments, conflicting sensor analyses, recommended objectives, and calibrated uncertainty explanations.
   - Enforces **strict ground-truth isolation** (`truth_grid` and `UNDETECTED` survivors are never sent to Gemini) and **strict `OBS-XXXX` citation validation** (hallucinated evidence IDs are automatically stripped and tracked in `evidence_validation_rate`).
2. **Conversational AI Mission Commander (`POST /api/v1/commander/ask`):**
   - Equips `gemini-helium` with 9 read-only Python tools (`get_robot_status`, `get_discovered_map`, `get_detected_survivors`, `get_mission_history`, `get_available_robots`, `calculate_path`, `calculate_task_score`, `get_hazard_report`, `get_exploration_coverage`) plus `propose_mission_for_approval` (creates `PENDING` proposals; never moves robots directly).
3. **Multimodal 2D Map Spatial Analysis (`POST /api/v1/intel/multimodal`):**
   - Captures the live discovered 2D occupancy canvas as a PNG and sends it alongside compact telemetry to `gemini-helium` to identify exploration gaps, blocked corridors, and search strategies, cross-validated against actual cell counts on `known_grid`.

## 5. Deterministic Robotics & Fault Recovery
- **Normalized Multi-Criteria Task Allocation:** Enforces hard safety constraints (mesh connectivity, A* reachability on `known_grid`, and battery cost + `15%` reserve) before scoring candidates across mission priority (`0.22`), A* distance (`0.23`), battery (`0.20`), role capability (`0.20`), hazard safety (`0.10`), and comms (`0.05`).
- **Dynamic Disconnection Recovery:** When an assigned robot (e.g., `SR-02`) loses connectivity, SwarmRescue marks it `OFFLINE`, invalidates its `PENDING`/`APPROVED` mission (`STALE`), scores remaining eligible robots (`SR-01`/`SR-03`), and presents a revised `REASSIGNMENT` proposal for operator approval.
- **Human-in-the-Loop Safety:** Supports `APPROVE` (revalidates live state & rejects proposals older than `25` ticks), `REJECT`, `MODIFY`, `CANCEL`, and an immediate Gemini-independent `EMERGENCY STOP`.

## 6. Verification & Engineering Rigor
- **16 / 16 Offline Unit & Regression Tests Passed:** Covering A* obstacle avoidance, LiDAR dynamic debris discovery, allocator scoring, `SR-02` disconnection recovery & mission completion, all-offline handling, stale proposal rejection, emergency stop, evidence ID validation, credential redaction, and `X-Session-ID` cross-user isolation.
- **Live Gemini API Suite Passed:** Verified model availability via `client.models.list()`, structured Incident Intelligence, multi-tool AI Commander queries, and Multimodal PNG map analysis on `gemini-helium`.
