import { Battery, Radio, Activity, Navigation } from "lucide-react";
import type { SimRobot } from "../types";

interface Props {
  robots: SimRobot[];
  selectedRobotId: string | null;
  onSelectRobot: (id: string | null) => void;
}

const ROBOT_ACCENT: Record<string, string> = {
  "SR-01": "#22D3EE",
  "SR-02": "#22C55E",
  "SR-03": "#A855F7",
};

function RobotIcon({ color }: { color: string }) {
  return (
    <svg width="28" height="28" viewBox="0 0 28 28" fill="none">
      <rect x="4" y="7" width="20" height="14" rx="4" fill="#0B1322" stroke={color} strokeWidth="2" />
      <circle cx="10" cy="14" r="2" fill={color} />
      <circle cx="18" cy="14" r="2" fill={color} />
      <line x1="14" y1="2" x2="14" y2="7" stroke={color} strokeWidth="2" />
      <circle cx="14" cy="2" r="1.5" fill={color} />
    </svg>
  );
}

export default function RobotFleetPanel({ robots, selectedRobotId, onSelectRobot }: Props) {
  return (
    <div className="panel" style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <strong style={{ fontSize: 13, letterSpacing: "0.03em" }}>ROBOT FLEET MANAGEMENT</strong>
        {selectedRobotId && (
          <button className="btn" style={{ padding: "2px 6px", fontSize: 11 }} onClick={() => onSelectRobot(null)}>
            Clear
          </button>
        )}
      </div>

      {robots.map((r) => {
        const accent = ROBOT_ACCENT[r.robot_id] ?? "#4285F4";
        const isSelected = selectedRobotId === r.robot_id;
        const batColor =
          r.battery_pct > 50 ? "#22C55E" : r.battery_pct > 22 ? "#F59E0B" : "#EF4444";

        return (
          <div
            key={r.robot_id}
            onClick={() => onSelectRobot(isSelected ? null : r.robot_id)}
            style={{
              background: isSelected ? "#16263d" : "#0b1322",
              border: `1px solid ${isSelected ? accent : "#243247"}`,
              borderRadius: 8,
              padding: 10,
              cursor: "pointer",
              transition: "border-color 0.15s, background 0.15s",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 6 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <RobotIcon color={r.connected ? accent : "#64748b"} />
                <div>
                  <div style={{ fontWeight: 700, color: accent }}>{r.robot_id}</div>
                  <div style={{ fontSize: 11, color: "#94a3b8" }}>{r.role.replace("_", " ")}</div>
                </div>
              </div>
              <span
                className={`badge ${
                  r.status === "ACTIVE"
                    ? "badge-ok"
                    : r.status === "OFFLINE"
                    ? "badge-crit"
                    : "badge-warn"
                }`}
              >
                {r.status}
              </span>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 6, marginBottom: 6 }}>
              <Battery size={13} color={batColor} />
              <div style={{ flex: 1, height: 6, background: "#1e293b", borderRadius: 3, overflow: "hidden" }}>
                <div style={{ width: `${r.battery_pct}%`, height: "100%", background: batColor, transition: "width 0.3s" }} />
              </div>
              <span style={{ fontSize: 11, fontWeight: 600 }}>{r.battery_pct.toFixed(1)}%</span>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 4, fontSize: 11, color: "#cbd5e1", marginBottom: 6 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <Navigation size={11} color="#94a3b8" /> ({r.x}, {r.y})
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                <Radio size={11} color={r.connected ? "#22C55E" : "#EF4444"} />
                {r.connected ? "Connected" : "Offline"}
              </div>
              <div>Speed: {r.speed_mps.toFixed(1)} m/s</div>
              <div>Dist: {r.distance_travelled.toFixed(0)} m</div>
              <div>Sensors: {r.sensor_status}</div>
              <div style={{ display: "flex", alignItems: "center", gap: 3 }}>
                <Activity size={11} color="#94a3b8" /> {r.mission_progress}%
              </div>
            </div>

            <div style={{ fontSize: 11, color: "#94a3b8", borderTop: "1px solid #1e293b", paddingTop: 5 }}>
              <div>{r.current_task}</div>
              <div style={{ marginTop: 2, color: "#64748b" }}>
                T:{r.sensors.thermal_c}°C · Gas:{r.sensors.gas_ppm}ppm · LiDAR:{r.sensors.lidar_min_m}m
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}
