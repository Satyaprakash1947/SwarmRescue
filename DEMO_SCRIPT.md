# SwarmRescue — 3-Minute Live Buildathon Demo Script

**Application URL:** `http://localhost:5173`

## Option A: One-Click Guided Presentation Mode
1. Click **Demo Mode** in the top navigation bar.
2. Click **Auto-Run All Stages** (or click **Run Stage 1 … 11** manually at your speaking pace):
   - **Stage 1:** Initializes deterministic *Earthquake Search & Rescue* (`SYNTHETIC_SIMULATION`).
   - **Stage 2:** `SR-01` (Scout), `SR-02` (Medic), and `SR-03` (Comms Relay) map corridors with 24-ray LiDAR and A*.
   - **Stage 3:** Thermal/acoustic sweep detects trapped survivor `SURV-A` and logs `OBS-XXXX` evidence.
   - **Stage 4:** Calls live `gemini-helium` Incident Intelligence (`POST /api/v1/intel/analyze`), displaying latency and validated `OBS-XXXX` citations.
   - **Stage 5:** Allocator assigns a `PENDING` survivor-assistance mission to `SR-02` (`MEDIC_EXTRACTOR`).
   - **Stage 6:** Disconnects `SR-02` mid-operation — `SR-02` goes `OFFLINE` and its pending mission is invalidated (`STALE`).
   - **Stage 7:** Allocator dynamically scores remaining robots and proposes reassignment to a different capable robot (`SR-01` or `SR-03`).
   - **Stage 8:** Operator approves the revised mission in the Human-in-the-Loop Approval Center (revalidating battery, connectivity, and A* path).
   - **Stage 9–10:** Reassigned robot navigates around rubble and executes the mission.
   - **Stage 11:** Opens the **Analytics** dashboard showing recorded exploration coverage, battery curves, robot distances, Gemini latency, and evidence validation rate.

## Option B: Interactive Judge Q&A Highlights
- **Click any free map cell** to drop dynamic falling debris and watch A* replan live.
- Open **Commander** tab and ask: *"Why was SR-02 selected?"* or *"Which areas remain unexplored?"* to demonstrate live `gemini-helium` read-only tool calling.
- Open **Intelligence** → **Map Snapshot (Multimodal)** to send the live 2D canvas PNG to `gemini-helium` for spatial bottleneck detection.
- Click **EMERGENCY STOP** in the top bar to prove deterministic, Gemini-independent safety halt.
