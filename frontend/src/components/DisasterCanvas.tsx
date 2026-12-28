import { useEffect, useRef } from "react";
import type { SimState } from "../types";

interface Props {
  sim: SimState;
  onCellClick?: (x: number, y: number) => void;
}

const CELL_SIZE = 28;
const ROBOT_COLORS: Record<string, string> = {
  "SR-01": "#38bdf8",
  "SR-02": "#34d399",
  "SR-03": "#a78bfa",
};

export default function DisasterCanvas({ sim, onCellClick }: Props) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const w = sim.width * CELL_SIZE;
    const h = sim.height * CELL_SIZE;
    ctx.clearRect(0, 0, w, h);

    // 1. Occupancy grid
    for (let y = 0; y < sim.height; y++) {
      for (let x = 0; x < sim.width; x++) {
        const cell = sim.known_grid[y]?.[x] ?? -1;
        if (cell === -1) ctx.fillStyle = "#0f172a"; // UNKNOWN
        else if (cell === 0) ctx.fillStyle = "#1e293b"; // FREE
        else if (cell === 1) ctx.fillStyle = "#475569"; // OBSTACLE
        else if (cell === 2) ctx.fillStyle = "#dc2626"; // DYNAMIC_OBSTACLE
        else if (cell === 3) ctx.fillStyle = "#0e7490"; // BASE

        ctx.fillRect(x * CELL_SIZE, y * CELL_SIZE, CELL_SIZE, CELL_SIZE);
        ctx.strokeStyle = "#0b111b";
        ctx.lineWidth = 1;
        ctx.strokeRect(x * CELL_SIZE, y * CELL_SIZE, CELL_SIZE, CELL_SIZE);
      }
    }

    // 2. Simulated LiDAR rays
    for (const robot of sim.robots) {
      const color = ROBOT_COLORS[robot.robot_id] ?? "#38bdf8";
      ctx.strokeStyle = `${color}44`;
      ctx.lineWidth = 1;
      for (const ray of robot.lidar_rays) {
        ctx.beginPath();
        ctx.moveTo((ray.x1 + 0.5) * CELL_SIZE, (ray.y1 + 0.5) * CELL_SIZE);
        ctx.lineTo((ray.x2 + 0.5) * CELL_SIZE, (ray.y2 + 0.5) * CELL_SIZE);
        ctx.stroke();
      }
    }

    // 3. A* Planned Paths
    for (const robot of sim.robots) {
      if (robot.path.length < 2) continue;
      ctx.save();
      ctx.strokeStyle = ROBOT_COLORS[robot.robot_id] ?? "#38bdf8";
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      robot.path.forEach(([px, py], idx) => {
        const cx = (px + 0.5) * CELL_SIZE;
        const cy = (py + 0.5) * CELL_SIZE;
        if (idx === 0) ctx.moveTo(cx, cy);
        else ctx.lineTo(cx, cy);
      });
      ctx.stroke();
      ctx.restore();
    }

    // 4. Survivors
    for (const surv of sim.survivors) {
      const cx = (surv.x + 0.5) * CELL_SIZE;
      const cy = (surv.y + 0.5) * CELL_SIZE;
      ctx.beginPath();
      ctx.arc(cx, cy, 8, 0, Math.PI * 2);
      if (surv.status === "ASSISTED") ctx.fillStyle = "#10b981";
      else if (surv.status === "DETECTED") ctx.fillStyle = "#f59e0b";
      else ctx.fillStyle = "#64748b44";
      ctx.fill();
      ctx.strokeStyle = surv.status === "UNDETECTED" ? "#94a3b855" : "#fff";
      ctx.lineWidth = 1.5;
      ctx.stroke();
    }

    // 5. Three independent robots
    for (const robot of sim.robots) {
      const cx = (robot.x + 0.5) * CELL_SIZE;
      const cy = (robot.y + 0.5) * CELL_SIZE;
      const color = ROBOT_COLORS[robot.robot_id] ?? "#38bdf8";

      ctx.beginPath();
      ctx.arc(cx, cy, 9, 0, Math.PI * 2);
      ctx.fillStyle = robot.status === "OFFLINE" ? "#64748b" : color;
      ctx.fill();
      ctx.strokeStyle = "#0b111b";
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.fillStyle = "#f8fafc";
      ctx.font = "bold 9px Inter, sans-serif";
      ctx.textAlign = "center";
      ctx.fillText(robot.robot_id, cx, cy - 12);
    }
  }, [sim]);

  function handleClick(e: React.MouseEvent<HTMLCanvasElement>) {
    if (!onCellClick || !canvasRef.current) return;
    const rect = canvasRef.current.getBoundingClientRect();
    const x = Math.floor((e.clientX - rect.left) / CELL_SIZE);
    const y = Math.floor((e.clientY - rect.top) / CELL_SIZE);
    onCellClick(x, y);
  }

  return (
    <canvas
      ref={canvasRef}
      width={sim.width * CELL_SIZE}
      height={sim.height * CELL_SIZE}
      onClick={handleClick}
      title="Click any free cell to spawn dynamic debris"
      style={{
        borderRadius: 8,
        border: "1px solid #2b4162",
        cursor: "crosshair",
        maxWidth: "100%",
        height: "auto",
      }}
    />
  );
}
