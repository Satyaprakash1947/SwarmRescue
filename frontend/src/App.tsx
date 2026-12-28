import { useEffect, useState } from "react";
import DisasterCanvas from "./components/DisasterCanvas";
import type { IncidentAnalysisResponse, SimState } from "./types";

export default function App() {
  const [sim, setSim] = useState<SimState | null>(null);
  const [analysis, setAnalysis] = useState<IncidentAnalysisResponse | null>(null);
  const [loadingGemini, setLoadingGemini] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function postSim(endpoint: string) {
    setError(null);
    const res = await fetch(endpoint, { method: "POST" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    setSim(data.state ?? data);
  }

  useEffect(() => {
    fetch("/api/v1/sim/state")
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(setSim)
      .catch((err) => setError(`Failed to load simulation: ${err.message}`));
  }, []);

  useEffect(() => {
    if (!sim?.running) return;
    const timer = window.setInterval(() => {
      fetch("/api/v1/sim/step", { method: "POST" })
        .then((res) => (res.ok ? res.json() : Promise.reject(new Error(`HTTP ${res.status}`))))
        .then(setSim)
        .catch((err) => setError(`Simulation step error: ${err.message}`));
    }, 450);
    return () => window.clearInterval(timer);
  }, [sim?.running]);

  async function runLiveGeminiAnalysis() {
    setLoadingGemini(true);
    setError(null);
    try {
      const res = await fetch("/api/v1/sim/analyze-live", { method: "POST" });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `HTTP ${res.status}`);
      }
      const data: IncidentAnalysisResponse = await res.json();
      setAnalysis(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gemini analysis failed");
    } finally {
      setLoadingGemini(false);
    }
  }

  return (
    <div className="container">
      <div className="banner">
        <div>
          <h1 style={{ margin: 0, fontSize: 22 }}>SwarmRescue — Phase 2 Disaster Simulation</h1>
          <small style={{ color: "#94a3b8" }}>
            {sim
              ? `Tick: ${sim.tick} · Explored: ${sim.explored_pct}% · Click grid to spawn dynamic debris`
              : "Connecting to simulation backend..."}
          </small>
        </div>
        <span className="badge">SYNTHETIC SIMULATION</span>
      </div>

      {sim && (
        <>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 16 }}>
            <button onClick={() => postSim("/api/v1/sim/start")} disabled={sim.running}>
              Start
            </button>
            <button onClick={() => postSim("/api/v1/sim/pause")} disabled={!sim.running}>
              Pause
            </button>
            <button onClick={() => postSim("/api/v1/sim/step")} disabled={sim.running}>
              Step
            </button>
            <button onClick={() => postSim("/api/v1/sim/reset")}>Reset</button>
            <button onClick={() => postSim("/api/v1/sim/debris")}>Spawn Debris</button>
            <button onClick={runLiveGeminiAnalysis} disabled={loadingGemini}>
              {loadingGemini ? "Analyzing with Gemini..." : "Analyze Live Swarm (Gemini)"}
            </button>
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: 16, marginBottom: 20 }}>
            <div className="card">
              <DisasterCanvas
                sim={sim}
                onCellClick={(x, y) => postSim(`/api/v1/sim/debris?x=${x}&y=${y}`)}
              />
            </div>

            <div className="card">
              <strong style={{ display: "block", marginBottom: 8 }}>Survivors</strong>
              {sim.survivors.map((s) => (
                <div key={s.survivor_id} style={{ fontSize: 13, marginBottom: 6 }}>
                  <strong>{s.survivor_id}</strong> ({s.x}, {s.y}) —{" "}
                  <span>{s.status}</span>
                </div>
              ))}
              <hr style={{ borderColor: "#23324a", margin: "12px 0" }} />
              <strong style={{ display: "block", marginBottom: 8 }}>Event Log</strong>
              <div style={{ fontSize: 12, color: "#cbd5e1", maxHeight: 220, overflowY: "auto" }}>
                {sim.events
                  .slice()
                  .reverse()
                  .map((ev, idx) => (
                    <div key={idx} style={{ marginBottom: 4 }}>
                      {ev}
                    </div>
                  ))}
              </div>
            </div>
          </div>

          <div className="grid">
            {sim.robots.map((r) => (
              <div className="card" key={r.robot_id}>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong>{r.robot_id}</strong>
                  <span>{r.status}</span>
                </div>
                <div style={{ color: "#94a3b8", fontSize: 13, marginBottom: 6 }}>
                  {r.role} · ({r.x}, {r.y}) · Battery {r.battery_pct}%
                </div>
                <div style={{ fontSize: 12 }}>
                  Thermal: {r.sensors.thermal_c}°C · Gas: {r.sensors.gas_ppm} ppm ·
                  LiDAR: {r.sensors.lidar_min_m}m · Tilt: {r.sensors.imu_tilt_deg}°
                </div>
                <p style={{ fontSize: 12, color: "#cbd5e1", marginBottom: 0 }}>
                  {r.current_task}
                </p>
              </div>
            ))}
          </div>
        </>
      )}

      {error && <div className="error">{error}</div>}

      {analysis && (
        <div className="card" style={{ marginTop: 16 }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 8 }}>
            <strong>Gemini Incident Analysis ({analysis.analysis.severity_level})</strong>
            <span style={{ color: "#94a3b8", fontSize: 13 }}>
              Model: {analysis.model_used} · Confidence:{" "}
              {(analysis.analysis.confidence_score * 100).toFixed(0)}%
            </span>
          </div>
          <p>{analysis.analysis.incident_summary}</p>
          <p style={{ fontSize: 13 }}>
            <strong>Hazards:</strong> {analysis.analysis.hazards_detected.join(", ")}
          </p>
          <ul>
            {analysis.analysis.recommended_swarm_orders.map((order, idx) => (
              <li key={idx} style={{ fontSize: 13 }}>
                {order}
              </li>
            ))}
          </ul>
          <p style={{ fontSize: 12, color: "#94a3b8", marginBottom: 0 }}>
            <strong>Uncertainty:</strong> {analysis.analysis.uncertainty_notes}
          </p>
        </div>
      )}
    </div>
  );
}
