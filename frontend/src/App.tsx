import { useEffect, useRef, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  BatteryCharging,
  Compass,
  Cpu,
  Database,
  Maximize,
  OctagonAlert,
  Pause,
  Play,
  Presentation,
  RotateCcw,
  ShieldCheck,
  SkipForward,
  Users,
  WifiOff,
  Zap,
} from "lucide-react";
import AnalyticsView from "./components/AnalyticsView";
import DemoModeBar, { DEMO_STAGES } from "./components/DemoModeBar";
import DisasterCanvas, { type DisasterCanvasHandle } from "./components/DisasterCanvas";
import RightIntelPanel from "./components/RightIntelPanel";
import RobotFleetPanel from "./components/RobotFleetPanel";
import type {
  AdvancedIntelligenceResponse,
  CommanderQueryResponse,
  EvidenceObservation,
  MultimodalMapResponse,
  RecommendedObjective,
  SimState,
} from "./types";

const FRONTEND_API_TIMEOUT_MS = 110_000;

function getOrCreateSessionId(): string {
  const key = "swarmrescue_session_id";
  let sid = window.sessionStorage.getItem(key);
  if (!sid) {
    sid = `tab-${Math.random().toString(36).slice(2, 10)}-${Date.now().toString(36)}`;
    window.sessionStorage.setItem(key, sid);
  }
  return sid;
}

export default function App() {
  const sessionIdRef = useRef<string>(getOrCreateSessionId());
  const canvasHandleRef = useRef<DisasterCanvasHandle | null>(null);
  const intelAbortRef = useRef<AbortController | null>(null);

  const [sim, setSim] = useState<SimState | null>(null);
  const [health, setHealth] = useState<{
    api_key_configured: boolean;
    gemini_model: string;
    persistence?: { storage_mode: string };
  } | null>(null);
  const [viewMode, setViewMode] = useState<"command" | "analytics">("command");
  const [selectedRobotId, setSelectedRobotId] = useState<string | null>(null);
  const [highlightedEvidence, setHighlightedEvidence] = useState<EvidenceObservation | null>(null);
  const [targetRobotControl, setTargetRobotControl] = useState<string>("SR-02");

  const [intel, setIntel] = useState<AdvancedIntelligenceResponse | null>(null);
  const [multimodal, setMultimodal] = useState<MultimodalMapResponse | null>(null);
  const [intelLoading, setIntelLoading] = useState(false);
  const [intelElapsedSec, setIntelElapsedSec] = useState(0);
  const [multimodalLoading, setMultimodalLoading] = useState(false);
  const [commanderLoading, setCommanderLoading] = useState(false);
  const [commanderHistory, setCommanderHistory] = useState<
    { q: string; res: CommanderQueryResponse; time: string }[]
  >([]);

  // Guided Presentation Demo Mode state
  const [demoOpen, setDemoOpen] = useState(false);
  const [demoStage, setDemoStage] = useState(0);
  const [demoAuto, setDemoAuto] = useState(false);
  const [demoBusy, setDemoBusy] = useState(false);
  const [demoNote, setDemoNote] = useState("Ready to start guided earthquake rescue demonstration.");
  const demoReassignedIdRef = useRef<string | null>(null);

  const [eventSeverityFilter, setEventSeverityFilter] = useState<string>("ALL");
  const [eventActorFilter, setEventActorFilter] = useState<string>("ALL");
  const [errorBanner, setErrorBanner] = useState<string | null>(null);
  const [lastRetryFn, setLastRetryFn] = useState<(() => void) | null>(null);
  const [toast, setToast] = useState<string | null>(null);

  function showToast(msg: string) {
    setToast(msg);
    window.setTimeout(() => setToast(null), 3500);
  }

  async function apiFetch(url: string, options: RequestInit = {}, timeoutMs = FRONTEND_API_TIMEOUT_MS) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), timeoutMs);
    const headers = new Headers(options.headers || {});
    headers.set("X-Session-ID", sessionIdRef.current);
    try {
      const res = await fetch(url, {
        ...options,
        headers,
        signal: options.signal ?? controller.signal,
      });
      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `HTTP ${res.status}`);
      }
      return await res.json();
    } finally {
      window.clearTimeout(timer);
    }
  }

  async function apiPost(url: string, body?: unknown, signal?: AbortSignal) {
    setErrorBanner(null);
    const headers: Record<string, string> = {};
    if (body) headers["Content-Type"] = "application/json";
    const data = await apiFetch(url, {
      method: "POST",
      headers,
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
    if (data.state) setSim(data.state);
    else if (data.known_grid) setSim(data);
    return data;
  }

  useEffect(() => {
    fetch("/health")
      .then((r) => (r.ok ? r.json() : null))
      .then(setHealth)
      .catch(() => setHealth(null));

    apiFetch("/api/v1/sim/state")
      .then(setSim)
      .catch((e) => setErrorBanner(`Backend unavailable: ${e.message}`));
  }, []);

  useEffect(() => {
    if (!intelLoading) {
      setIntelElapsedSec(0);
      return;
    }
    const t0 = performance.now();
    const id = window.setInterval(() => {
      setIntelElapsedSec((performance.now() - t0) / 1000);
    }, 200);
    return () => window.clearInterval(id);
  }, [intelLoading]);

  useEffect(() => {
    if (!sim?.running || sim.emergency_stopped) return;
    const intervalMs = Math.max(120, Math.round(500 / (sim.speed_multiplier || 1)));
    const timer = window.setInterval(() => {
      apiFetch("/api/v1/sim/step", { method: "POST" }, 10_000)
        .then(setSim)
        .catch((e) => setErrorBanner(`Step failed: ${e.message}`));
    }, intervalMs);
    return () => window.clearInterval(timer);
  }, [sim?.running, sim?.emergency_stopped, sim?.speed_multiplier]);

  function handleCancelIntel() {
    intelAbortRef.current?.abort();
    intelAbortRef.current = null;
    setIntelLoading(false);
    showToast("Gemini analysis request cancelled by operator.");
  }

  async function handleAnalyzeIntel() {
    if (intelLoading) return;
    const controller = new AbortController();
    intelAbortRef.current = controller;
    setIntelLoading(true);
    setErrorBanner(null);
    setLastRetryFn(() => () => handleAnalyzeIntel());
    try {
      const data: AdvancedIntelligenceResponse = await apiPost(
        "/api/v1/intel/analyze",
        undefined,
        controller.signal
      );
      setIntel(data);
      showToast(`Gemini intelligence updated (${data.latency_ms}ms)`);
      const refreshed = await apiFetch("/api/v1/sim/state");
      setSim(refreshed);
    } catch (e) {
      if (e instanceof DOMException && e.name === "AbortError") return;
      setErrorBanner(e instanceof Error ? e.message : "Gemini intelligence failed");
    } finally {
      setIntelLoading(false);
      intelAbortRef.current = null;
    }
  }

  async function handleAnalyzeMultimodal() {
    if (multimodalLoading) return;
    const png = canvasHandleRef.current?.capturePngDataUrl();
    if (!png) return;
    setMultimodalLoading(true);
    setErrorBanner(null);
    setLastRetryFn(() => () => handleAnalyzeMultimodal());
    try {
      const data: MultimodalMapResponse = await apiPost("/api/v1/intel/multimodal", {
        image_base64: png,
      });
      setMultimodal(data);
      showToast(`Multimodal map analysis complete (${data.latency_ms}ms)`);
      const refreshed = await apiFetch("/api/v1/sim/state");
      setSim(refreshed);
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Multimodal analysis unavailable");
    } finally {
      setMultimodalLoading(false);
    }
  }

  async function handleAskCommander(q: string) {
    if (commanderLoading) return;
    setCommanderLoading(true);
    setErrorBanner(null);
    setLastRetryFn(() => () => handleAskCommander(q));
    try {
      const res: CommanderQueryResponse = await apiPost("/api/v1/commander/ask", { question: q });
      setCommanderHistory((prev) => [
        { q, res, time: new Date().toLocaleTimeString() },
        ...prev,
      ]);
      const refreshed = await apiFetch("/api/v1/sim/state");
      setSim(refreshed);
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Commander request failed");
    } finally {
      setCommanderLoading(false);
    }
  }

  async function handleProposeObjective(obj: RecommendedObjective) {
    try {
      await apiPost("/api/v1/approvals/propose", {
        mission_objective: obj.objective,
        mission_type: obj.mission_type,
        target_x: obj.target_x,
        target_y: obj.target_y,
        supporting_evidence: obj.supporting_evidence_ids,
        ai_explanation: `Proposed from Gemini Intelligence (${obj.priority})`,
      });
      showToast("Mission proposal added to Approval Center");
    } catch (e) {
      setErrorBanner(e instanceof Error ? e.message : "Proposal failed");
    }
  }

  // --- Guided 11-Stage Presentation Demo Mode ---
  async function executeDemoStage(stageIdx: number) {
    if (demoBusy || stageIdx >= DEMO_STAGES.length) return;
    setDemoBusy(true);
    setErrorBanner(null);
    try {
      let currentSim = sim;
      if (stageIdx === 0) {
        setViewMode("command");
        currentSim = await apiPost("/api/v1/sim/reset?scenario_id=earthquake_sar");
        demoReassignedIdRef.current = null;
        setDemoNote("Stage 1 complete: Earthquake Search & Rescue initialized at T+0.");
      } else if (stageIdx === 1) {
        for (let i = 0; i < 5; i++) {
          currentSim = await apiPost("/api/v1/sim/step");
        }
        setDemoNote(`Stage 2 complete: 3 robots exploring (${currentSim?.explored_pct}% mapped).`);
      } else if (stageIdx === 2) {
        for (let i = 0; i < 20; i++) {
          if (currentSim && currentSim.survivors.length > 0) break;
          currentSim = await apiPost("/api/v1/sim/step");
        }
        const s0 = currentSim?.survivors[0];
        setDemoNote(
          s0
            ? `Stage 3 complete: Detected ${s0.survivor_id} at (${s0.x}, ${s0.y}).`
            : "Stage 3 complete: Sector sweep updated."
        );
      } else if (stageIdx === 3) {
        setDemoNote("Stage 4 running: Requesting live Gemini incident intelligence...");
        try {
          const res: AdvancedIntelligenceResponse = await apiPost("/api/v1/intel/analyze");
          setIntel(res);
          setDemoNote(`Stage 4 complete: Gemini (${res.model_used}) responded in ${res.latency_ms}ms.`);
        } catch (err) {
          const msg = err instanceof Error ? err.message : "Gemini error";
          setErrorBanner(msg);
          setDemoNote("Stage 4: Live Gemini unavailable (real API error shown); continuing deterministic workflow.");
        }
      } else if (stageIdx === 4) {
        const s0 = currentSim?.survivors[0];
        const tx = s0 ? s0.x : 4;
        const ty = s0 ? s0.y : 4;
        const propRes = await apiPost("/api/v1/approvals/propose", {
          mission_objective: `Assist survivor pocket at (${tx}, ${ty})`,
          mission_type: "ASSIST_SURVIVOR",
          target_x: tx,
          target_y: ty,
          supporting_evidence: currentSim?.evidence.slice(0, 1).map((e) => e.report_id) ?? [],
        });
        setSelectedRobotId(propRes.proposal.assigned_robot);
        setDemoNote(
          `Stage 5 complete: Pending mission ${propRes.proposal.mission_id} assigned to ${propRes.proposal.assigned_robot}.`
        );
      } else if (stageIdx === 5) {
        const disc = await apiPost("/api/v1/sim/robots/SR-02/disconnect");
        const reProp = disc.result?.reassignment_proposal;
        demoReassignedIdRef.current = reProp?.mission_id ?? null;
        setDemoNote(
          `Stage 6 complete: SR-02 disconnected; original mission invalidated (${disc.result?.invalidated_missions?.join(", ") || "none"}).`
        );
      } else if (stageIdx === 6) {
        const latest: SimState = await apiFetch("/api/v1/sim/state");
        setSim(latest);
        const pending = latest.proposals.find((p) => p.approval_status === "PENDING");
        demoReassignedIdRef.current = pending?.mission_id ?? demoReassignedIdRef.current;
        if (pending) {
          setSelectedRobotId(pending.assigned_robot);
          setDemoNote(
            `Stage 7 complete: Dynamic reassignment ${pending.mission_id} proposed for ${pending.assigned_robot}.`
          );
        } else {
          setDemoNote("Stage 7: No eligible robot met constraints.");
        }
      } else if (stageIdx === 7) {
        const mid = demoReassignedIdRef.current;
        if (mid) {
          const appRes = await apiPost(`/api/v1/approvals/${mid}/approve`);
          setDemoNote(`Stage 8 complete: Operator approved ${mid} for ${appRes.proposal.assigned_robot}.`);
        } else {
          setDemoNote("Stage 8 skipped: No pending reassignment to approve.");
        }
      } else if (stageIdx === 8) {
        for (let i = 0; i < 8; i++) {
          currentSim = await apiPost("/api/v1/sim/step");
        }
        setDemoNote(`Stage 9 complete: Alternative robot navigating along A* route (T+${currentSim?.tick}).`);
      } else if (stageIdx === 9) {
        for (let i = 0; i < 14; i++) {
          currentSim = await apiPost("/api/v1/sim/step");
          const done = currentSim?.proposals.some((p) => p.approval_status === "EXECUTED");
          if (done) break;
        }
        const execCount = currentSim?.proposals.filter((p) => p.approval_status === "EXECUTED").length ?? 0;
        setDemoNote(`Stage 10 complete: Reassigned mission executed (${execCount} completed).`);
      } else if (stageIdx === 10) {
        setViewMode("analytics");
        setDemoAuto(false);
        setDemoNote("Stage 11 complete: Viewing live recorded mission analytics.");
      }
      setDemoStage(stageIdx + 1);
    } catch (e) {
      setDemoAuto(false);
      setErrorBanner(e instanceof Error ? e.message : "Demo stage failed");
    } finally {
      setDemoBusy(false);
    }
  }

  useEffect(() => {
    if (!demoAuto || demoBusy) return;
    if (demoStage >= DEMO_STAGES.length) {
      setDemoAuto(false);
      return;
    }
    const id = window.setTimeout(() => {
      executeDemoStage(demoStage);
    }, 900);
    return () => window.clearTimeout(id);
  }, [demoAuto, demoBusy, demoStage]);

  const activeRobots = sim ? sim.robots.filter((r) => r.connected && r.status !== "OFFLINE").length : 0;
  const avgBattery = sim
    ? (sim.robots.reduce((acc, r) => acc + r.battery_pct, 0) / sim.robots.length).toFixed(1)
    : "0";
  const detectedCount = sim ? sim.survivors.filter((s) => s.status !== "UNDETECTED").length : 0;
  const assistedCount = sim ? sim.survivors.filter((s) => s.status === "ASSISTED").length : 0;
  const pendingDecisions = sim ? sim.proposals.filter((p) => p.approval_status === "PENDING").length : 0;
  const lastLatency = sim?.analytics.gemini_latencies_ms.at(-1);
  const storageMode = sim?.persistence?.storage_mode ?? health?.persistence?.storage_mode ?? "LOCAL_FALLBACK";

  const filteredEvents = (sim?.events ?? []).filter((ev) => {
    if (eventSeverityFilter !== "ALL" && ev.severity !== eventSeverityFilter) return false;
    if (eventActorFilter !== "ALL" && ev.actor !== eventActorFilter) return false;
    return true;
  });

  return (
    <div className="app-shell">
      {/* Top Navigation Bar */}
      <header className="panel topbar">
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <Cpu size={22} color="#22D3EE" />
          <div>
            <div style={{ fontWeight: 700, fontSize: 15 }}>SwarmRescue</div>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>
              AI-Assisted Multi-Robot Rescue Coordination
            </div>
          </div>
          <span className="badge badge-sim">SYNTHETIC SIMULATION</span>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className={`badge ${health?.api_key_configured ? "badge-ok" : "badge-warn"}`}>
            Gemini: {health?.gemini_model ?? "offline"}
          </span>
          <span
            className={`badge ${storageMode === "FIRESTORE" ? "badge-ok" : "badge-info"}`}
            title={sim?.persistence?.detail ?? "Persistence layer status"}
          >
            <Database size={11} /> {storageMode}
          </span>
          <span className={`badge ${sim ? "badge-ok" : "badge-crit"}`}>
            Backend: {sim ? "Connected" : "Offline"}
          </span>
          <span className="badge badge-info">T+{sim?.tick ?? 0}s</span>
          <span className="badge badge-info">Robots: {activeRobots}/3</span>

          <button
            className={`btn ${demoOpen ? "btn-primary" : ""}`}
            onClick={() => setDemoOpen((v) => !v)}
          >
            <Presentation size={13} /> Demo Mode
          </button>

          <button
            className={`btn ${viewMode === "analytics" ? "btn-primary" : ""}`}
            onClick={() => setViewMode((v) => (v === "command" ? "analytics" : "command"))}
          >
            <BarChart3 size={13} /> {viewMode === "command" ? "Analytics" : "Command View"}
          </button>

          {sim?.emergency_stopped ? (
            <button className="btn btn-success" onClick={() => apiPost("/api/v1/sim/clear-emergency-stop")}>
              <ShieldCheck size={13} /> Clear E-Stop
            </button>
          ) : (
            <button className="btn btn-danger" onClick={() => apiPost("/api/v1/sim/emergency-stop")}>
              <OctagonAlert size={13} /> EMERGENCY STOP
            </button>
          )}

          <button className="btn" onClick={() => document.documentElement.requestFullscreen?.()} title="Fullscreen">
            <Maximize size={13} />
          </button>
        </div>
      </header>

      {/* Guided Presentation Mode Bar */}
      {demoOpen && (
        <DemoModeBar
          currentStage={demoStage}
          autoRunning={demoAuto}
          busy={demoBusy}
          statusNote={demoNote}
          onRunNextStage={() => executeDemoStage(demoStage)}
          onToggleAuto={() => setDemoAuto((v) => !v)}
          onResetDemo={() => {
            setDemoAuto(false);
            setDemoStage(0);
            setViewMode("command");
            setDemoNote("Demo reset. Click Run Stage 1 or Auto-Run All Stages.");
          }}
          onClose={() => {
            setDemoAuto(false);
            setDemoOpen(false);
          }}
        />
      )}

      {/* KPI Strip */}
      <section className="kpi-strip">
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Active Robots</span>
          <strong style={{ fontSize: 16 }}><Users size={13} color="#22D3EE" /> {activeRobots} / 3</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Exploration</span>
          <strong style={{ fontSize: 16 }}><Compass size={13} color="#4285F4" /> {sim?.explored_pct ?? 0}%</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Survivors Detected</span>
          <strong style={{ fontSize: 16, color: "#F59E0B" }}>{detectedCount}</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Survivors Assisted</span>
          <strong style={{ fontSize: 16, color: "#22C55E" }}>{assistedCount}</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Active Hazards</span>
          <strong style={{ fontSize: 16 }}><AlertTriangle size={13} color="#F59E0B" /> {sim?.hazard_zones.length ?? 0}</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Avg Battery</span>
          <strong style={{ fontSize: 16 }}><BatteryCharging size={13} color="#22C55E" /> {avgBattery}%</strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Pending Decisions</span>
          <strong style={{ fontSize: 16, color: pendingDecisions > 0 ? "#F59E0B" : "#E2E8F0" }}>
            {pendingDecisions}
          </strong>
        </div>
        <div className="kpi-card">
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Gemini Latency</span>
          <strong style={{ fontSize: 16 }}><Activity size={13} color="#22D3EE" /> {lastLatency ? `${lastLatency}ms` : "—"}</strong>
        </div>
      </section>

      {/* Simulation Control & Scenario Bar */}
      {sim && (
        <section className="panel control-bar">
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <button className="btn btn-primary" onClick={() => apiPost("/api/v1/sim/start")} disabled={sim.running || sim.emergency_stopped}>
              <Play size={13} /> {sim.tick > 0 ? "Resume" : "Start"}
            </button>
            <button className="btn" onClick={() => apiPost("/api/v1/sim/pause")} disabled={!sim.running}>
              <Pause size={13} /> Pause
            </button>
            <button className="btn" onClick={() => apiPost("/api/v1/sim/step")} disabled={sim.running || sim.emergency_stopped}>
              <SkipForward size={13} /> Step
            </button>
            <button className="btn" onClick={() => apiPost(`/api/v1/sim/reset?scenario_id=${sim.scenario_id}`)}>
              <RotateCcw size={13} /> Reset
            </button>

            <select
              value={sim.speed_multiplier}
              onChange={(e) => apiPost(`/api/v1/sim/speed?multiplier=${e.target.value}`)}
              title="Simulation Speed"
            >
              <option value="0.5">0.5x</option>
              <option value="1">1x</option>
              <option value="2">2x</option>
              <option value="5">5x</option>
            </select>

            <select
              value={sim.scenario_id}
              onChange={(e) => apiPost(`/api/v1/sim/reset?scenario_id=${e.target.value}`)}
              title="Demonstration Scenario"
            >
              {Object.entries(sim.scenarios).map(([id, meta]) => (
                <option key={id} value={id}>{meta.name}</option>
              ))}
            </select>
          </div>

          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
            <button className="btn" onClick={() => apiPost("/api/v1/sim/debris")}>Spawn Debris</button>
            <select value={targetRobotControl} onChange={(e) => setTargetRobotControl(e.target.value)}>
              <option value="SR-01">SR-01</option>
              <option value="SR-02">SR-02</option>
              <option value="SR-03">SR-03</option>
            </select>
            <button className="btn btn-danger" onClick={() => apiPost(`/api/v1/sim/robots/${targetRobotControl}/disconnect`)}>
              <WifiOff size={12} /> Disconnect
            </button>
            <button className="btn btn-success" onClick={() => apiPost(`/api/v1/sim/robots/${targetRobotControl}/restore`)}>
              Restore
            </button>
            <button className="btn" onClick={() => apiPost(`/api/v1/sim/robots/${targetRobotControl}/low-battery`)}>
              <Zap size={12} /> Low Batt
            </button>
            <button className="btn" onClick={() => apiPost(`/api/v1/sim/robots/${targetRobotControl}/sensor-conflict`)}>
              Sensor Conflict
            </button>
          </div>
        </section>
      )}

      {errorBanner && (
        <div
          className="panel"
          style={{
            padding: "8px 12px",
            borderColor: "#EF4444",
            background: "#450a0a",
            color: "#fecaca",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 8,
          }}
        >
          <span>{errorBanner}</span>
          <div style={{ display: "flex", gap: 6 }}>
            {lastRetryFn && (
              <button className="btn" onClick={() => lastRetryFn()}>
                Retry
              </button>
            )}
            <button className="btn" onClick={() => setErrorBanner(null)}>
              Dismiss
            </button>
          </div>
        </div>
      )}
      {toast && (
        <div className="panel" style={{ padding: "6px 12px", borderColor: "#22D3EE", background: "#083344", color: "#cffafe" }}>
          {toast}
        </div>
      )}

      {/* Main Content */}
      {sim && viewMode === "analytics" ? (
        <AnalyticsView sim={sim} />
      ) : (
        sim && (
          <main className="main-grid">
            <RobotFleetPanel
              robots={sim.robots}
              selectedRobotId={selectedRobotId}
              onSelectRobot={setSelectedRobotId}
            />

            <DisasterCanvas
              ref={canvasHandleRef}
              sim={sim}
              selectedRobotId={selectedRobotId}
              highlightedEvidence={highlightedEvidence}
              onCellClick={(x, y) => apiPost(`/api/v1/sim/debris?x=${x}&y=${y}`)}
            />

            <RightIntelPanel
              sim={sim}
              intel={intel}
              multimodal={multimodal}
              intelLoading={intelLoading}
              intelElapsedSec={intelElapsedSec}
              multimodalLoading={multimodalLoading}
              commanderLoading={commanderLoading}
              commanderHistory={commanderHistory}
              onAnalyzeIntel={handleAnalyzeIntel}
              onCancelIntel={handleCancelIntel}
              onAnalyzeMultimodal={handleAnalyzeMultimodal}
              onAskCommander={handleAskCommander}
              onProposeObjective={handleProposeObjective}
              onApproveMission={(id) => apiPost(`/api/v1/approvals/${id}/approve`).catch((e) => setErrorBanner(e.message))}
              onRejectMission={(id) => apiPost(`/api/v1/approvals/${id}/reject`).catch((e) => setErrorBanner(e.message))}
              onCancelMission={(id) => apiPost(`/api/v1/approvals/${id}/cancel`).catch((e) => setErrorBanner(e.message))}
              onModifyMission={(id, robotId) =>
                apiPost(`/api/v1/approvals/${id}/modify`, { assigned_robot: robotId }).catch((e) => setErrorBanner(e.message))
              }
              onSelectEvidence={(obs) => {
                setHighlightedEvidence(obs);
                setSelectedRobotId(obs.robot_id);
              }}
            />
          </main>
        )
      )}

      {/* Bottom Event Timeline */}
      {sim && (
        <footer className="panel" style={{ padding: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
            <strong style={{ fontSize: 12 }}>LIVE EVENT TIMELINE</strong>
            <div style={{ display: "flex", gap: 6 }}>
              <select value={eventSeverityFilter} onChange={(e) => setEventSeverityFilter(e.target.value)}>
                <option value="ALL">All Severities</option>
                <option value="INFO">INFO</option>
                <option value="WARNING">WARNING</option>
                <option value="CRITICAL">CRITICAL</option>
              </select>
              <select value={eventActorFilter} onChange={(e) => setEventActorFilter(e.target.value)}>
                <option value="ALL">All Actors</option>
                <option value="SR-01">SR-01</option>
                <option value="SR-02">SR-02</option>
                <option value="SR-03">SR-03</option>
                <option value="GEMINI">GEMINI</option>
                <option value="SYSTEM">SYSTEM</option>
                <option value="OPERATOR">OPERATOR</option>
              </select>
            </div>
          </div>
          <div className="scroll-thin" style={{ maxHeight: 110, overflowY: "auto", fontFamily: "monospace", fontSize: 11 }}>
            {filteredEvents
              .slice()
              .reverse()
              .map((ev, idx) => (
                <div key={idx} style={{ display: "flex", gap: 10, padding: "2px 0", borderBottom: "1px solid #162338" }}>
                  <span style={{ color: "#64748b" }}>{ev.timestamp}</span>
                  <span style={{ color: "#22D3EE", minWidth: 68 }}>{ev.actor}</span>
                  <span
                    style={{
                      minWidth: 64,
                      color: ev.severity === "CRITICAL" ? "#EF4444" : ev.severity === "WARNING" ? "#F59E0B" : "#22C55E",
                    }}
                  >
                    {ev.severity}
                  </span>
                  <span style={{ color: "#e2e8f0", flex: 1 }}>{ev.description}</span>
                  {ev.mission_ref && <span style={{ color: "#60a5fa" }}>[{ev.mission_ref}]</span>}
                </div>
              ))}
          </div>
        </footer>
      )}
    </div>
  );
}
