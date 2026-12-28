import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SimState } from "../types";

interface Props {
  sim: SimState;
}

export default function AnalyticsView({ sim }: Props) {
  const history = sim.analytics.history;
  const latencies = sim.analytics.gemini_latencies_ms;
  const avgLatency =
    latencies.length > 0
      ? (latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(0)
      : "—";

  return (
    <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
      <div className="panel" style={{ padding: 12 }}>
        <strong style={{ display: "block", marginBottom: 8 }}>Exploration Coverage & Survivors Over Time</strong>
        <ResponsiveContainer width="100%" height={230}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" stroke="#243247" />
            <XAxis dataKey="tick" stroke="#94a3b8" fontSize={11} />
            <YAxis stroke="#94a3b8" fontSize={11} />
            <Tooltip contentStyle={{ background: "#0b1322", border: "1px solid #243247" }} />
            <Legend />
            <Line type="monotone" dataKey="explored_pct" name="Explored %" stroke="#22D3EE" dot={false} />
            <Line type="monotone" dataKey="survivors_detected" name="Detected" stroke="#F59E0B" dot={false} />
            <Line type="monotone" dataKey="survivors_assisted" name="Assisted" stroke="#22C55E" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="panel" style={{ padding: 12 }}>
        <strong style={{ display: "block", marginBottom: 8 }}>Battery Consumption by Robot (%)</strong>
        <ResponsiveContainer width="100%" height={230}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" stroke="#243247" />
            <XAxis dataKey="tick" stroke="#94a3b8" fontSize={11} />
            <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
            <Tooltip contentStyle={{ background: "#0b1322", border: "1px solid #243247" }} />
            <Legend />
            <Line type="monotone" dataKey="SR-01_battery" name="SR-01" stroke="#22D3EE" dot={false} />
            <Line type="monotone" dataKey="SR-02_battery" name="SR-02" stroke="#22C55E" dot={false} />
            <Line type="monotone" dataKey="SR-03_battery" name="SR-03" stroke="#A855F7" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="panel" style={{ padding: 12 }}>
        <strong style={{ display: "block", marginBottom: 8 }}>Distance Travelled (m)</strong>
        <ResponsiveContainer width="100%" height={210}>
          <LineChart data={history}>
            <CartesianGrid strokeDasharray="3 3" stroke="#243247" />
            <XAxis dataKey="tick" stroke="#94a3b8" fontSize={11} />
            <YAxis stroke="#94a3b8" fontSize={11} />
            <Tooltip contentStyle={{ background: "#0b1322", border: "1px solid #243247" }} />
            <Legend />
            <Line type="monotone" dataKey="SR-01_distance" name="SR-01 (m)" stroke="#22D3EE" dot={false} />
            <Line type="monotone" dataKey="SR-02_distance" name="SR-02 (m)" stroke="#22C55E" dot={false} />
            <Line type="monotone" dataKey="SR-03_distance" name="SR-03 (m)" stroke="#A855F7" dot={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="panel" style={{ padding: 12, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
        <strong>Recorded Telemetry & AI Metrics</strong>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginTop: 10 }}>
          <div style={{ background: "#0b1322", padding: 10, borderRadius: 6 }}>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>Gemini API Calls</div>
            <div style={{ fontSize: 20, fontWeight: 700 }}>{latencies.length}</div>
          </div>
          <div style={{ background: "#0b1322", padding: 10, borderRadius: 6 }}>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>Avg Gemini Latency</div>
            <div style={{ fontSize: 20, fontWeight: 700 }}>{avgLatency} ms</div>
          </div>
          <div style={{ background: "#0b1322", padding: 10, borderRadius: 6 }}>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>Evidence Validation Rate</div>
            <div style={{ fontSize: 20, fontWeight: 700 }}>
              {(sim.analytics.evidence_validation_rate * 100).toFixed(0)}%
            </div>
          </div>
          <div style={{ background: "#0b1322", padding: 10, borderRadius: 6 }}>
            <div style={{ fontSize: 11, color: "#94a3b8" }}>Recorded Samples</div>
            <div style={{ fontSize: 20, fontWeight: 700 }}>{history.length}</div>
          </div>
        </div>
      </div>
    </div>
  );
}
