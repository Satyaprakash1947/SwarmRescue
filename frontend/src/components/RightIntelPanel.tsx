import { useState } from "react";
import {
  Brain,
  CheckCircle2,
  MessageSquare,
  ShieldAlert,
  FileSearch,
  Send,
  Camera,
  XCircle,
  Ban,
  Edit3,
} from "lucide-react";
import type {
  AdvancedIntelligenceResponse,
  CommanderQueryResponse,
  EvidenceObservation,
  MultimodalMapResponse,
  RecommendedObjective,
  SimState,
} from "../types";

interface Props {
  sim: SimState;
  intel: AdvancedIntelligenceResponse | null;
  multimodal: MultimodalMapResponse | null;
  intelLoading: boolean;
  intelElapsedSec: number;
  multimodalLoading: boolean;
  commanderLoading: boolean;
  commanderHistory: { q: string; res: CommanderQueryResponse; time: string }[];
  onAnalyzeIntel: () => void;
  onCancelIntel: () => void;
  onAnalyzeMultimodal: () => void;
  onAskCommander: (q: string) => void;
  onProposeObjective: (obj: RecommendedObjective) => void;
  onApproveMission: (id: string) => void;
  onRejectMission: (id: string) => void;
  onCancelMission: (id: string) => void;
  onModifyMission: (id: string, robotId: string) => void;
  onSelectEvidence: (obs: EvidenceObservation) => void;
}

const SUGGESTED_QUESTIONS = [
  "Which robot is closest to the survivor?",
  "Why was SR-02 selected?",
  "What happens if SR-01 disconnects?",
  "Which areas remain unexplored?",
  "Summarize the current rescue operation.",
  "Return low-battery robots to base.",
];

export default function RightIntelPanel({
  sim,
  intel,
  multimodal,
  intelLoading,
  intelElapsedSec,
  multimodalLoading,
  commanderLoading,
  commanderHistory,
  onAnalyzeIntel,
  onCancelIntel,
  onAnalyzeMultimodal,
  onAskCommander,
  onProposeObjective,
  onApproveMission,
  onRejectMission,
  onCancelMission,
  onModifyMission,
  onSelectEvidence,
}: Props) {
  const [tab, setTab] = useState<"intel" | "commander" | "approvals" | "evidence">("intel");
  const [question, setQuestion] = useState("");
  const [evRobotFilter, setEvRobotFilter] = useState<string>("ALL");
  const [evTypeFilter, setEvTypeFilter] = useState<string>("ALL");

  const pendingCount = sim.proposals.filter((p) => p.approval_status === "PENDING").length;

  function handleEvidenceClick(obsId: string) {
    const found = sim.evidence.find((e) => e.report_id === obsId);
    if (found) {
      onSelectEvidence(found);
      setTab("evidence");
    }
  }

  const filteredEvidence = sim.evidence.filter((e) => {
    if (evRobotFilter !== "ALL" && e.robot_id !== evRobotFilter) return false;
    if (evTypeFilter !== "ALL" && e.observation_type !== evTypeFilter) return false;
    return true;
  });

  return (
    <div className="panel" style={{ padding: 12, display: "flex", flexDirection: "column", gap: 10, maxHeight: 680 }}>
      <div style={{ display: "flex", gap: 4, flexWrap: "wrap", borderBottom: "1px solid #243247", paddingBottom: 8 }}>
        <button className={`btn ${tab === "intel" ? "btn-primary" : ""}`} onClick={() => setTab("intel")}>
          <Brain size={13} /> Intelligence
        </button>
        <button className={`btn ${tab === "commander" ? "btn-primary" : ""}`} onClick={() => setTab("commander")}>
          <MessageSquare size={13} /> Commander
        </button>
        <button className={`btn ${tab === "approvals" ? "btn-primary" : ""}`} onClick={() => setTab("approvals")}>
          <ShieldAlert size={13} /> Approvals {pendingCount > 0 ? `(${pendingCount})` : ""}
        </button>
        <button className={`btn ${tab === "evidence" ? "btn-primary" : ""}`} onClick={() => setTab("evidence")}>
          <FileSearch size={13} /> Evidence ({sim.evidence.length})
        </button>
      </div>

      <div className="scroll-thin" style={{ overflowY: "auto", flex: 1, paddingRight: 4 }}>
        {tab === "intel" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
              <button className="btn btn-primary" onClick={onAnalyzeIntel} disabled={intelLoading}>
                <Brain size={13} />{" "}
                {intelLoading ? `Analyzing (${intelElapsedSec.toFixed(1)}s)...` : "Analyze Mission"}
              </button>
              {intelLoading && (
                <button className="btn btn-danger" onClick={onCancelIntel}>
                  Cancel
                </button>
              )}
              <button className="btn" onClick={onAnalyzeMultimodal} disabled={multimodalLoading}>
                <Camera size={13} /> {multimodalLoading ? "Scanning Map..." : "Map Snapshot (Multimodal)"}
              </button>
            </div>

            {!intel && !intelLoading && (
              <div style={{ color: "#94a3b8", padding: 12, background: "#0b1322", borderRadius: 6 }}>
                Click <strong>Analyze Mission</strong> to send discovered telemetry and evidence observations to Gemini.
              </div>
            )}

            {intel && (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11, color: "#94a3b8" }}>
                  <span>Model: {intel.model_used}</span>
                  <span>
                    {intel.latency_ms}ms {intel.cached ? "(cached)" : ""} · Uncertainty:{" "}
                    {(intel.intelligence.gemini_uncertainty_score * 100).toFixed(0)}%
                  </span>
                </div>

                <div style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                  <strong style={{ display: "block", marginBottom: 4 }}>Incident Summary</strong>
                  <div style={{ fontSize: 12, color: "#cbd5e1" }}>{intel.intelligence.incident_summary}</div>
                </div>

                <div style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                  <strong style={{ display: "block", marginBottom: 4 }}>Risk & Priority Ranking</strong>
                  <div style={{ fontSize: 12, color: "#fbbf24", marginBottom: 4 }}>{intel.intelligence.risk_assessment}</div>
                  <ul style={{ margin: 0, paddingLeft: 16, fontSize: 12 }}>
                    {intel.intelligence.priority_ranking.map((p, idx) => (
                      <li key={idx}>{p}</li>
                    ))}
                  </ul>
                </div>

                {intel.intelligence.recommended_objectives.length > 0 && (
                  <div style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                    <strong style={{ display: "block", marginBottom: 6 }}>Recommended Missions</strong>
                    {intel.intelligence.recommended_objectives.map((obj, idx) => (
                      <div
                        key={idx}
                        style={{
                          padding: 8,
                          background: "#101a2a",
                          borderRadius: 6,
                          border: "1px solid #243247",
                          marginBottom: 6,
                        }}
                      >
                        <div style={{ fontWeight: 600 }}>{obj.objective}</div>
                        <div style={{ fontSize: 11, color: "#94a3b8", margin: "4px 0" }}>
                          {obj.target_robot} → ({obj.target_x}, {obj.target_y}) · {obj.mission_type} · {obj.priority}
                        </div>
                        <button className="btn btn-primary" style={{ padding: "3px 8px", fontSize: 11 }} onClick={() => onProposeObjective(obj)}>
                          Propose for Approval
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <div style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                  <strong style={{ display: "block", marginBottom: 4 }}>Uncertainty & Missing Info</strong>
                  <div style={{ fontSize: 12, color: "#94a3b8" }}>{intel.intelligence.uncertainty_explanation}</div>
                  {intel.validated_evidence_ids.length > 0 && (
                    <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 6 }}>
                      {intel.validated_evidence_ids.map((id) => (
                        <button key={id} className="btn" style={{ padding: "2px 6px", fontSize: 11 }} onClick={() => handleEvidenceClick(id)}>
                          {id}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}

            {multimodal && (
              <div style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #22D3EE" }}>
                <strong style={{ display: "block", marginBottom: 4 }}>Multimodal Map Spatial Analysis</strong>
                <div style={{ fontSize: 12, marginBottom: 6 }}>{multimodal.analysis.spatial_summary}</div>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>
                  Gaps: {multimodal.analysis.exploration_gaps.join("; ") || "None"}
                </div>
                <div style={{ fontSize: 11, color: "#22C55E", marginTop: 4 }}>
                  {multimodal.validated_against_grid.join(" ")}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === "commander" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
              {SUGGESTED_QUESTIONS.map((sq) => (
                <button
                  key={sq}
                  className="btn"
                  style={{ fontSize: 11, padding: "4px 7px" }}
                  onClick={() => onAskCommander(sq)}
                  disabled={commanderLoading}
                >
                  {sq}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (question.trim()) {
                  onAskCommander(question.trim());
                  setQuestion("");
                }
              }}
              style={{ display: "flex", gap: 6 }}
            >
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask Gemini Commander..."
                style={{ flex: 1 }}
              />
              <button type="submit" className="btn btn-primary" disabled={commanderLoading || !question.trim()}>
                <Send size={13} />
              </button>
            </form>

            {commanderLoading && <div style={{ color: "#60a5fa", fontSize: 12 }}>Commander querying live telemetry tools...</div>}

            {commanderHistory.map((item, idx) => (
              <div key={idx} style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                <div style={{ fontWeight: 600, color: "#22D3EE", marginBottom: 4 }}>Operator: {item.q}</div>
                <div style={{ fontSize: 12, whiteSpace: "pre-wrap", color: "#e2e8f0" }}>{item.res.answer}</div>
                <div style={{ fontSize: 10, color: "#94a3b8", marginTop: 6 }}>
                  {item.time} · {item.res.latency_ms}ms · Tools: {item.res.tools_called.join(", ") || "none"}
                </div>
                {item.res.proposed_mission && (
                  <div style={{ marginTop: 6 }}>
                    <span className="badge badge-warn">Proposal {item.res.proposed_mission.mission_id} created</span>{" "}
                    <button className="btn" style={{ padding: "2px 6px", fontSize: 11 }} onClick={() => setTab("approvals")}>
                      Review in Approvals
                    </button>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === "approvals" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {sim.proposals.length === 0 && (
              <div style={{ color: "#94a3b8", padding: 12, background: "#0b1322", borderRadius: 6 }}>
                No mission proposals yet. Disconnect a robot, ask Commander for an action, or propose from Intelligence.
              </div>
            )}
            {sim.proposals.map((p) => (
              <div key={p.mission_id} style={{ background: "#0b1322", padding: 10, borderRadius: 6, border: "1px solid #243247" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                  <strong>{p.mission_id} · {p.assigned_robot}</strong>
                  <span
                    className={`badge ${
                      p.approval_status === "PENDING"
                        ? "badge-warn"
                        : p.approval_status === "APPROVED" || p.approval_status === "EXECUTED"
                        ? "badge-ok"
                        : "badge-crit"
                    }`}
                  >
                    {p.approval_status}
                  </span>
                </div>
                <div style={{ fontSize: 12, margin: "4px 0" }}>{p.mission_objective}</div>
                <div style={{ fontSize: 11, color: "#94a3b8" }}>
                  Target: ({p.target_coordinates[0]}, {p.target_coordinates[1]}) · Path: {p.estimated_path_length}m ·
                  Batt Cost: {p.battery_cost_estimate}% · Risk: {p.risk_assessment}
                </div>
                <div style={{ fontSize: 11, color: "#cbd5e1", marginTop: 4 }}>{p.ai_explanation}</div>

                {p.alternative_robot_options.length > 0 && (
                  <div style={{ fontSize: 11, color: "#94a3b8", marginTop: 6 }}>
                    Scores: {p.alternative_robot_options.map((o) => `${o.robot_id}=${o.total_score}`).join(" | ")}
                  </div>
                )}

                {p.approval_status === "PENDING" && (
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 8 }}>
                    <button className="btn btn-success" onClick={() => onApproveMission(p.mission_id)}>
                      <CheckCircle2 size={12} /> Approve
                    </button>
                    <button className="btn btn-danger" onClick={() => onRejectMission(p.mission_id)}>
                      <XCircle size={12} /> Reject
                    </button>
                    {p.alternative_robot_options
                      .filter((o) => o.robot_id !== p.assigned_robot)
                      .slice(0, 1)
                      .map((alt) => (
                        <button key={alt.robot_id} className="btn" onClick={() => onModifyMission(p.mission_id, alt.robot_id)}>
                          <Edit3 size={12} /> Switch to {alt.robot_id}
                        </button>
                      ))}
                    <button className="btn" onClick={() => onCancelMission(p.mission_id)}>
                      <Ban size={12} /> Cancel
                    </button>
                  </div>
                )}
                {p.decision_note && (
                  <div style={{ fontSize: 11, color: "#64748b", marginTop: 4 }}>{p.decision_note}</div>
                )}
              </div>
            ))}
          </div>
        )}

        {tab === "evidence" && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            <div style={{ display: "flex", gap: 6 }}>
              <select value={evRobotFilter} onChange={(e) => setEvRobotFilter(e.target.value)} style={{ flex: 1 }}>
                <option value="ALL">All Robots</option>
                <option value="SR-01">SR-01</option>
                <option value="SR-02">SR-02</option>
                <option value="SR-03">SR-03</option>
              </select>
              <select value={evTypeFilter} onChange={(e) => setEvTypeFilter(e.target.value)} style={{ flex: 1 }}>
                <option value="ALL">All Types</option>
                <option value="THERMAL_SURVIVOR">Survivor</option>
                <option value="DYNAMIC_DEBRIS">Debris</option>
                <option value="GAS_HAZARD">Gas Hazard</option>
                <option value="SENSOR_CONFLICT">Sensor Conflict</option>
                <option value="COMMS_LOSS">Comms Loss</option>
              </select>
            </div>

            {filteredEvidence.map((obs) => (
              <div
                key={obs.report_id}
                onClick={() => onSelectEvidence(obs)}
                style={{
                  background: "#0b1322",
                  padding: 8,
                  borderRadius: 6,
                  border: "1px solid #243247",
                  cursor: "pointer",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 11 }}>
                  <strong style={{ color: "#22D3EE" }}>{obs.report_id} · {obs.robot_id}</strong>
                  <span style={{ color: "#94a3b8" }}>Conf: {(obs.confidence * 100).toFixed(0)}%</span>
                </div>
                <div style={{ fontSize: 12, margin: "3px 0" }}>{obs.summary}</div>
                <div style={{ fontSize: 10, color: "#64748b" }}>
                  {obs.sensor_source} · ({obs.coordinates[0]}, {obs.coordinates[1]}) · T+{obs.tick}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
