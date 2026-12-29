# SwarmRescue — AI-Assisted Multi-Robot Disaster Rescue Coordination

> **Google Gemini 4 Sprints — Hyderabad Buildathon**
> **Live Cloud Run Demo:** https://swarmrescue-444538962032.asia-south1.run.app
> **Explicit Simulation Label:** `SYNTHETIC_SIMULATION` — All robot positions, LiDAR scans, thermal/gas/acoustic readings, and survivor signals are synthetically simulated in 2D. All Gemini API calls use the real `google-genai` SDK (`gemini-helium`) with zero fabricated AI responses.

---

## 1. Problem Statement
In collapsed structures following earthquakes or industrial accidents, rescue teams face toxic gas pockets, unstable debris, intermittent mesh communications, and conflicting sensor readings. Human operators cannot micromanage every robot wheel movement, yet fully unsupervised AI execution poses unacceptable safety risks in life-critical environments.

## 2. Proposed Solution
**SwarmRescue** combines deterministic multi-robot autonomy (occupancy grid mapping, 4-connected A* path planning, 2D LiDAR ray casting, and normalized multi-criteria task allocation) with **Google Gemini (`gemini-helium`)** evidence-based incident intelligence, conversational tool-augmented command, multimodal map spatial reasoning, and strict **Human-in-the-Loop (HITL)** mission approval.

## 3. Architecture Diagram

```mermaid
flowchart LR
    subgraph Frontend["React 19 + TypeScript Mission Control"]
        Map["2D Disaster Canvas\n(Occupancy, LiDAR, A*)"]
        Fleet["Fleet Telemetry\n(SR-01, SR-02, SR-03)"]
        IntelUI["Intelligence / Commander /\nApprovals / Evidence"]
        Charts["Recharts Live Analytics\n& Demo Mode"]
    end

    subgraph Backend["FastAPI Python Backend"]
        Sim["Session-Isolated\nDisasterSimulation"]
        Alloc["Deterministic Allocator\n& A* Planner"]
        Appr["Approval Center\n& State Revalidator"]
        Evid["Evidence Registry\n(OBS-XXXX Validator)"]
        GemSvc["Async Gemini Service\n(google-genai SDK)"]
        Persist["MissionPersistence\n(Firestore / LOCAL_FALLBACK)"]
    end

    subgraph GCP["Google Cloud (gemini-sprints26hyd-1344)"]
        Gemini["Gemini API\n(gemini-helium)"]
        FS["Cloud Firestore\n(ADC)"]
        CR["Cloud Run +\nSecret Manager"]
    end

    Frontend <-->|"REST + X-Session-ID"| Backend
    Sim <--> Alloc
    Sim <--> Appr
    Sim <--> Evid
    GemSvc <-->|"Structured JSON, Tools,\nMultimodal PNG"| Gemini
    Persist --> FS
    CR -.-> Backend
```

## 4. Gemini Integration (`google-genai` SDK)
- **Real-Time Incident Intelligence (`POST /api/v1/intel/analyze`):** Sends compact, ground-truth-isolated telemetry (`to_gemini_context()`) to `gemini-helium` using `client.aio.models.generate_content` with `ThinkingLevel.MINIMAL`, Pydantic `response_schema=AdvancedIntelligenceSchema`, 3-attempt exponential backoff, 4s cooldown/deduplication, and credential redaction.
- **Conversational AI Commander (`POST /api/v1/commander/ask`):** Read-only Python function calling (`get_robot_status`, `get_discovered_map`, `get_detected_survivors`, `get_mission_history`, `get_available_robots`, `calculate_path`, `calculate_task_score`, `get_hazard_report`, `get_exploration_coverage`) plus approval-gated `propose_mission_for_approval`.
- **Multimodal Map Snapshot Analysis (`POST /api/v1/intel/multimodal`):** Sends the live HTML5 Canvas PNG of the discovered occupancy map + telemetry to `gemini-helium` and cross-validates spatial findings against `known_grid`.
- **Evidence Validation:** Every cited `OBS-XXXX` ID is validated against `EvidenceRegistry`; hallucinated IDs are stripped and tracked in `evidence_validation_rate`.

## 5. Robotics Algorithms
- **Occupancy Grid & Fog of War:** `24 × 16` grid (`UNKNOWN = -1`, `FREE = 0`, `OBSTACLE = 1`, `DYNAMIC_OBSTACLE = 2`, `BASE = 3`). Undiscovered cells and `UNDETECTED` survivors are never exposed to operators or Gemini.
- **Simulated 2D LiDAR:** 24-ray radial ray-casting (`6.0m` max range, `0.25m` step) discovers static walls and falling dynamic debris in real time.
- **4-Connected A* Navigation & Collision Avoidance:** Dynamic replanning upon obstacle discovery, per-tick next-cell reservation to prevent robot-robot collisions, and automatic return-to-base (`<= 22%` battery).
- **Normalized Task Allocation:** Hard constraints (connectivity, A* reachability, battery cost + `15%` reserve) followed by weighted scoring across priority (`0.22`), distance (`0.23`), battery (`0.20`), role capability (`0.20`), hazard safety (`0.10`), and comms (`0.05`).

## 6. Human-in-the-Loop Approval & Failure Recovery
- **Approval Controls:** `APPROVE`, `REJECT`, `MODIFY` (switch robot), `CANCEL`, and `EMERGENCY STOP` (halts movement immediately independent of Gemini).
- **State Revalidation:** Before executing an approved proposal, `ApprovalCenter` re-verifies emergency-stop state, staleness (`<= 25` ticks), robot connectivity, A* reachability, and battery reserve.
- **Failure Recovery:** Disconnecting an assigned robot (e.g., `SR-02`) marks it `OFFLINE`, invalidates its pending/active mission, recalculates eligible alternatives (`SR-01`/`SR-03`), and creates a `PENDING` reassignment proposal requiring operator approval.

## 7. Installation & Local Setup

### Prerequisites
- Python `3.12+` (`3.13` verified)
- Node.js `20+` (`24.x` verified) & `npm`

### Backend
```powershell
cd backend
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit backend/.env and set GEMINI_API_KEY=<your_key>
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### Frontend
```powershell
cd frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5173
```
Open `http://localhost:5173`.

## 8. Environment Configuration (`backend/.env`)
| Variable | Description | Default |
| :--- | :--- | :--- |
| `GEMINI_API_KEY` | Gemini API key (never committed or logged) | *Required* |
| `GEMINI_MODEL` | Organizer-specified Gemini model ID | `gemini-helium` |
| `GEMINI_USE_ENTERPRISE` | Set `true` when using Vertex/Agent Platform Express Mode with `aiplatform.googleapis.com` enabled | `false` |
| `GCP_PROJECT_ID` | Google Cloud project ID for Firestore | `gemini-sprints26hyd-1344` |
| `PORT` | HTTP listen port in container mode | `8080` |

## 9. Key API Endpoints
- `GET /health` — Health, model name, and persistence mode (`FIRESTORE` or `LOCAL_FALLBACK`)
- `GET /api/v1/phase1/verify-model` — Verify `GEMINI_MODEL` via `client.models.list()`
- `POST /api/v1/phase1/analyze` — Phase 1 structured 3-robot telemetry analysis
- `GET /api/v1/sim/state` — Session-isolated (`X-Session-ID`) 2D simulation snapshot
- `POST /api/v1/sim/{start|pause|step|reset|debris|emergency-stop}` — Simulation controls
- `POST /api/v1/sim/robots/{robot_id}/{disconnect|restore|low-battery|sensor-conflict}` — Fault injection
- `POST /api/v1/approvals/{propose|{id}/approve|{id}/reject|{id}/modify|{id}/cancel}` — HITL workflow
- `POST /api/v1/intel/analyze` — Async Phase 4 Gemini Incident Intelligence
- `POST /api/v1/commander/ask` — Async Gemini Commander with read-only tools
- `POST /api/v1/intel/multimodal` — Async Multimodal 2D map PNG + telemetry spatial analysis

## 10. Automated Verification
```powershell
# Offline deterministic unit & regression suite (16 tests)
cd backend
python -m pytest -v -m "not live"

# Live Gemini API verification
python -m pytest -v -m live

# Frontend TypeScript & Vite production bundle
cd ../frontend
npm run build
```

## 11. Deployment Instructions
See [DEPLOYMENT.md](DEPLOYMENT.md) for multi-stage Docker build, Secret Manager setup, Firestore ADC configuration, and Cloud Run deployment commands.

## 12. Limitations & Future Physical Robot Integration
- **Simulation State:** Active `DisasterSimulation` grids live in per-session process memory (`MAX_SESSIONS = 40`) while meaningful events/decisions/snapshots persist to Firestore (or `LOCAL_FALLBACK`). Run Cloud Run with `--session-affinity` or `--max-instances=1` for stateful demos.
- **Physical ROS 2 Integration:** `DisasterSimulation` cleanly separates `RobotTelemetry` and `MissionProposal` schemas so ROS 2 Nav2 / TurtleBot3 topics (`/odom`, `/scan`, `/battery_state`, `NavigateToPose` action server) can replace the synthetic 2D step loop without changing the Gemini or Approval layers.
