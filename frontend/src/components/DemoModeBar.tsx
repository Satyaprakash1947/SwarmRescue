import { CheckCircle2, Circle, Play, RotateCcw, SkipForward, Square } from "lucide-react";

export const DEMO_STAGES = [
  "1. Initialize Earthquake SAR",
  "2. Three Robots Exploring",
  "3. Survivor Detection",
  "4. Live Gemini Analysis",
  "5. Propose SR-02 Mission",
  "6. SR-02 Comms Failure",
  "7. Dynamic Reassignment",
  "8. Human Approval",
  "9. Alternative Navigation",
  "10. Simulated Assistance",
  "11. Final Mission Analytics",
];

interface Props {
  currentStage: number;
  autoRunning: boolean;
  busy: boolean;
  statusNote: string;
  onRunNextStage: () => void;
  onToggleAuto: () => void;
  onResetDemo: () => void;
  onClose: () => void;
}

export default function DemoModeBar({
  currentStage,
  autoRunning,
  busy,
  statusNote,
  onRunNextStage,
  onToggleAuto,
  onResetDemo,
  onClose,
}: Props) {
  return (
    <section
      className="panel"
      style={{
        padding: "10px 12px",
        borderColor: "#22D3EE",
        background: "#0B1628",
        display: "flex",
        flexDirection: "column",
        gap: 8,
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <span className="badge badge-info">GUIDED PRESENTATION MODE</span>
          <span style={{ fontSize: 12, color: "#cbd5e1" }}>{statusNote}</span>
        </div>

        <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
          <button
            className={`btn ${autoRunning ? "btn-danger" : "btn-primary"}`}
            onClick={onToggleAuto}
            disabled={currentStage >= DEMO_STAGES.length}
          >
            {autoRunning ? (
              <>
                <Square size={12} /> Pause Auto-Demo
              </>
            ) : (
              <>
                <Play size={12} /> Auto-Run All Stages
              </>
            )}
          </button>

          <button
            className="btn btn-primary"
            onClick={onRunNextStage}
            disabled={busy || autoRunning || currentStage >= DEMO_STAGES.length}
          >
            <SkipForward size={12} />{" "}
            {currentStage >= DEMO_STAGES.length
              ? "Demo Complete"
              : `Run Stage ${currentStage + 1}`}
          </button>

          <button className="btn" onClick={onResetDemo} disabled={busy}>
            <RotateCcw size={12} /> Restart Demo
          </button>

          <button className="btn" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
        {DEMO_STAGES.map((label, idx) => {
          const done = idx < currentStage;
          const active = idx === currentStage;
          return (
            <span
              key={label}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
                padding: "3px 8px",
                borderRadius: 6,
                fontSize: 11,
                border: `1px solid ${active ? "#22D3EE" : done ? "#22C55E55" : "#243247"}`,
                background: active ? "#122945" : done ? "#0c291e" : "#070D18",
                color: active ? "#22D3EE" : done ? "#4ADE80" : "#94A3B8",
              }}
            >
              {done ? <CheckCircle2 size={11} /> : <Circle size={11} />}
              {label}
            </span>
          );
        })}
      </div>
    </section>
  );
}
