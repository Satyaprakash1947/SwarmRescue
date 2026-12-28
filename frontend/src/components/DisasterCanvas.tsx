import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Crosshair, Eye, Maximize2, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import type { EvidenceObservation, SimState } from "../types";

interface Props {
  sim: SimState;
  selectedRobotId: string | null;
  highlightedEvidence: EvidenceObservation | null;
  onCellClick?: (x: number, y: number) => void;
}

export interface DisasterCanvasHandle {
  capturePngDataUrl: () => string | null;
}

const BASE_CELL = 28;
const ROBOT_COLORS: Record<string, string> = {
  "SR-01": "#22D3EE",
  "SR-02": "#22C55E",
  "SR-03": "#A855F7",
};

const DisasterCanvas = forwardRef<DisasterCanvasHandle, Props>(
  ({ sim, selectedRobotId, highlightedEvidence, onCellClick }, ref) => {
    const canvasRef = useRef<HTMLCanvasElement | null>(null);
    const containerRef = useRef<HTMLDivElement | null>(null);

    const [zoom, setZoom] = useState(1);
    const [pan, setPan] = useState({ x: 0, y: 0 });
    const [followRobot, setFollowRobot] = useState(false);
    const [showLidar, setShowLidar] = useState(true);
    const [showGrid, setShowGrid] = useState(true);
    const [showPaths, setShowPaths] = useState(true);
    const [showExplored, setShowExplored] = useState(true);
    const [showHazards, setShowHazards] = useState(true);
    const draggingRef = useRef<{ active: boolean; sx: number; sy: number }>({
      active: false,
      sx: 0,
      sy: 0,
    });

    useImperativeHandle(ref, () => ({
      capturePngDataUrl: () => canvasRef.current?.toDataURL("image/png") ?? null,
    }));

    useEffect(() => {
      if (!followRobot || !selectedRobotId) return;
      const robot = sim.robots.find((r) => r.robot_id === selectedRobotId);
      if (!robot) return;
      const centerW = (sim.width * BASE_CELL) / 2;
      const centerH = (sim.height * BASE_CELL) / 2;
      setPan({
        x: centerW - (robot.x + 0.5) * BASE_CELL * zoom,
        y: centerH - (robot.y + 0.5) * BASE_CELL * zoom,
      });
    }, [followRobot, selectedRobotId, sim.robots, sim.width, sim.height, zoom]);

    useEffect(() => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      const w = sim.width * BASE_CELL;
      const h = sim.height * BASE_CELL;
      ctx.clearRect(0, 0, w, h);
      ctx.save();
      ctx.translate(pan.x, pan.y);
      ctx.scale(zoom, zoom);

      // 1. Occupancy grid & fog of war
      for (let y = 0; y < sim.height; y++) {
        for (let x = 0; x < sim.width; x++) {
          const cell = sim.known_grid[y]?.[x] ?? -1;
          if (cell === -1) ctx.fillStyle = "#070D18";
          else if (cell === 0) ctx.fillStyle = showExplored ? "#152238" : "#0B1322";
          else if (cell === 1) ctx.fillStyle = "#475569";
          else if (cell === 2) ctx.fillStyle = "#DC2626";
          else if (cell === 3) ctx.fillStyle = "#0E7490";

          ctx.fillRect(x * BASE_CELL, y * BASE_CELL, BASE_CELL, BASE_CELL);
          if (showGrid) {
            ctx.strokeStyle = "#1E293B";
            ctx.lineWidth = 0.7;
            ctx.strokeRect(x * BASE_CELL, y * BASE_CELL, BASE_CELL, BASE_CELL);
          }
        }
      }

      // Base label
      ctx.fillStyle = "#22D3EE";
      ctx.font = "bold 9px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText("BASE", 1.5 * BASE_CELL, 1.65 * BASE_CELL);

      // 2. Hazard overlay (only within explored cells)
      if (showHazards) {
        for (const hz of sim.hazard_zones) {
          if ((sim.known_grid[hz.y]?.[hz.x] ?? -1) === -1) continue;
          const cx = (hz.x + 0.5) * BASE_CELL;
          const cy = (hz.y + 0.5) * BASE_CELL;
          const grad = ctx.createRadialGradient(cx, cy, 4, cx, cy, BASE_CELL * 2.5);
          grad.addColorStop(0, "rgba(245, 158, 11, 0.35)");
          grad.addColorStop(1, "rgba(245, 158, 11, 0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(cx, cy, BASE_CELL * 2.5, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      // 3. Animated LiDAR rays
      if (showLidar) {
        for (const robot of sim.robots) {
          if (!robot.connected) continue;
          const color = ROBOT_COLORS[robot.robot_id] ?? "#22D3EE";
          ctx.strokeStyle = `${color}38`;
          ctx.lineWidth = 1;
          for (const ray of robot.lidar_rays) {
            ctx.beginPath();
            ctx.moveTo((ray.x1 + 0.5) * BASE_CELL, (ray.y1 + 0.5) * BASE_CELL);
            ctx.lineTo((ray.x2 + 0.5) * BASE_CELL, (ray.y2 + 0.5) * BASE_CELL);
            ctx.stroke();
          }
        }
      }

      // 4. Planned A* routes
      if (showPaths) {
        for (const robot of sim.robots) {
          if (robot.path.length < 2) continue;
          ctx.save();
          ctx.strokeStyle = ROBOT_COLORS[robot.robot_id] ?? "#22D3EE";
          ctx.lineWidth = 2;
          ctx.setLineDash([5, 4]);
          ctx.beginPath();
          robot.path.forEach(([px, py], idx) => {
            const cx = (px + 0.5) * BASE_CELL;
            const cy = (py + 0.5) * BASE_CELL;
            if (idx === 0) ctx.moveTo(cx, cy);
            else ctx.lineTo(cx, cy);
          });
          ctx.stroke();
          ctx.restore();
        }
      }

      // 5. Detected / Assisted Survivors
      for (const surv of sim.survivors) {
        const cx = (surv.x + 0.5) * BASE_CELL;
        const cy = (surv.y + 0.5) * BASE_CELL;
        ctx.beginPath();
        ctx.arc(cx, cy, 8, 0, Math.PI * 2);
        ctx.fillStyle = surv.status === "ASSISTED" ? "#22C55E" : "#F59E0B";
        ctx.fill();
        ctx.strokeStyle = "#FFFFFF";
        ctx.lineWidth = 1.5;
        ctx.stroke();
        ctx.fillStyle = "#F8FAFC";
        ctx.font = "bold 9px Inter, sans-serif";
        ctx.fillText(surv.survivor_id, cx, cy + 18);
      }

      // 6. Highlighted evidence location
      if (highlightedEvidence) {
        const [ex, ey] = highlightedEvidence.coordinates;
        const cx = (ex + 0.5) * BASE_CELL;
        const cy = (ey + 0.5) * BASE_CELL;
        ctx.beginPath();
        ctx.arc(cx, cy, 14, 0, Math.PI * 2);
        ctx.strokeStyle = "#EF4444";
        ctx.lineWidth = 2.5;
        ctx.stroke();
        ctx.fillStyle = "#FECACA";
        ctx.font = "bold 10px Inter, sans-serif";
        ctx.fillText(highlightedEvidence.report_id, cx, cy - 16);
      }

      // 7. Robots
      for (const robot of sim.robots) {
        const cx = (robot.x + 0.5) * BASE_CELL;
        const cy = (robot.y + 0.5) * BASE_CELL;
        const color = ROBOT_COLORS[robot.robot_id] ?? "#22D3EE";
        const isSel = selectedRobotId === robot.robot_id;

        if (isSel) {
          ctx.beginPath();
          ctx.arc(cx, cy, 14, 0, Math.PI * 2);
          ctx.strokeStyle = "#FFFFFF";
          ctx.lineWidth = 2;
          ctx.stroke();
        }

        ctx.beginPath();
        ctx.arc(cx, cy, 9, 0, Math.PI * 2);
        ctx.fillStyle = robot.connected ? color : "#64748B";
        ctx.fill();
        ctx.strokeStyle = "#070D18";
        ctx.lineWidth = 2;
        ctx.stroke();

        ctx.fillStyle = "#F8FAFC";
        ctx.font = "bold 9px Inter, sans-serif";
        ctx.fillText(robot.robot_id, cx, cy - 12);
      }

      ctx.restore();
    }, [sim, selectedRobotId, highlightedEvidence, zoom, pan, showLidar, showGrid, showPaths, showExplored, showHazards]);

    function handleCanvasClick(e: React.MouseEvent<HTMLCanvasElement>) {
      if (!onCellClick || !canvasRef.current) return;
      const rect = canvasRef.current.getBoundingClientRect();
      const scaleX = canvasRef.current.width / rect.width;
      const scaleY = canvasRef.current.height / rect.height;
      const px = (e.clientX - rect.left) * scaleX;
      const py = (e.clientY - rect.top) * scaleY;
      const gx = Math.floor((px - pan.x) / (BASE_CELL * zoom));
      const gy = Math.floor((py - pan.y) / (BASE_CELL * zoom));
      if (gx >= 0 && gx < sim.width && gy >= 0 && gy < sim.height) {
        onCellClick(gx, gy);
      }
    }

    return (
      <div ref={containerRef} className="panel" style={{ padding: 12, display: "flex", flexDirection: "column", gap: 8 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 6 }}>
          <strong style={{ fontSize: 13 }}>2D DISASTER SIMULATION MAP</strong>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            <button className="btn" onClick={() => setZoom((z) => Math.min(2.2, +(z + 0.2).toFixed(1)))} title="Zoom In">
              <ZoomIn size={13} />
            </button>
            <button className="btn" onClick={() => setZoom((z) => Math.max(0.7, +(z - 0.2).toFixed(1)))} title="Zoom Out">
              <ZoomOut size={13} />
            </button>
            <button className="btn" onClick={() => { setZoom(1); setPan({ x: 0, y: 0 }); setFollowRobot(false); }} title="Reset Camera">
              <RotateCcw size={13} />
            </button>
            <button className={`btn ${followRobot ? "btn-primary" : ""}`} onClick={() => setFollowRobot((v) => !v)} title="Follow Selected Robot">
              <Crosshair size={13} /> Follow
            </button>
            <button className={`btn ${showLidar ? "btn-primary" : ""}`} onClick={() => setShowLidar((v) => !v)}>
              <Eye size={13} /> LiDAR
            </button>
            <button className={`btn ${showPaths ? "btn-primary" : ""}`} onClick={() => setShowPaths((v) => !v)}>
              Paths
            </button>
            <button className={`btn ${showGrid ? "btn-primary" : ""}`} onClick={() => setShowGrid((v) => !v)}>
              Grid
            </button>
            <button className={`btn ${showExplored ? "btn-primary" : ""}`} onClick={() => setShowExplored((v) => !v)}>
              Explored
            </button>
            <button className={`btn ${showHazards ? "btn-primary" : ""}`} onClick={() => setShowHazards((v) => !v)}>
              Hazards
            </button>
            <button className="btn" onClick={() => containerRef.current?.requestFullscreen?.()} title="Fullscreen Map">
              <Maximize2 size={13} />
            </button>
          </div>
        </div>

        <canvas
          ref={canvasRef}
          width={sim.width * BASE_CELL}
          height={sim.height * BASE_CELL}
          onClick={handleCanvasClick}
          onMouseDown={(e) => {
            if (e.button === 1 || e.shiftKey) {
              draggingRef.current = { active: true, sx: e.clientX - pan.x, sy: e.clientY - pan.y };
            }
          }}
          onMouseMove={(e) => {
            if (draggingRef.current.active) {
              setPan({ x: e.clientX - draggingRef.current.sx, y: e.clientY - draggingRef.current.sy });
            }
          }}
          onMouseUp={() => { draggingRef.current.active = false; }}
          style={{
            width: "100%",
            height: "auto",
            borderRadius: 6,
            border: "1px solid #243247",
            cursor: "crosshair",
            background: "#070D18",
          }}
        />

        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", fontSize: 11, color: "#94a3b8" }}>
          <span><strong style={{ color: "#22D3EE" }}>●</strong> SR-01 Scout</span>
          <span><strong style={{ color: "#22C55E" }}>●</strong> SR-02 Medic</span>
          <span><strong style={{ color: "#A855F7" }}>●</strong> SR-03 Relay</span>
          <span><strong style={{ color: "#F59E0B" }}>●</strong> Survivor Detected</span>
          <span><strong style={{ color: "#DC2626" }}>■</strong> Dynamic Debris</span>
          <span><strong style={{ color: "#475569" }}>■</strong> Wall/Rubble</span>
          <span>Click cell: spawn debris · Shift+Drag: pan</span>
        </div>
      </div>
    );
  }
);

DisasterCanvas.displayName = "DisasterCanvas";
export default DisasterCanvas;
