"""Phase 2 2D disaster simulation engine with 3 independent robots."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import random
from typing import Literal
from app.models import (
    Position2D,
    RobotTelemetry,
    SensorReadings,
    SwarmTelemetryBatch,
)
from app.simulation.grid import (
    BASE,
    BLOCKED_CELLS,
    DYNAMIC_OBSTACLE,
    FREE,
    OBSTACLE,
    UNKNOWN,
    astar_path,
    cast_lidar_rays,
    find_nearest_frontier,
    in_bounds,
)

GRID_WIDTH = 24
GRID_HEIGHT = 16
BASE_POS = (1, 1)


@dataclass
class SimSurvivor:
    survivor_id: str
    x: int
    y: int
    status: Literal["UNDETECTED", "DETECTED", "ASSISTED"] = "UNDETECTED"
    vital_signal: str = "WEAK_PULSE"


@dataclass
class SimRobot:
    robot_id: str
    role: Literal["SCOUT", "MEDIC_EXTRACTOR", "COMMS_RELAY"]
    x: int
    y: int
    battery_pct: float = 100.0
    status: Literal["ACTIVE", "DEGRADED", "LOW_BATTERY", "OFFLINE"] = "ACTIVE"
    current_task: str = "Initializing"
    target: tuple[int, int] | None = None
    path: list[tuple[int, int]] = field(default_factory=list)
    thermal_c: float = 24.0
    gas_ppm: float = 35.0
    lidar_min_m: float = 6.0
    imu_tilt_deg: float = 1.5
    acoustic_db: float = 42.0
    lidar_rays: list[dict] = field(default_factory=list)


class DisasterSimulation:
    """Stateful 2D disaster simulation (clearly labeled SYNTHETIC_SIMULATION)."""

    def __init__(self, seed: int = 42) -> None:
        self.width = GRID_WIDTH
        self.height = GRID_HEIGHT
        self.rng = random.Random(seed)
        self.running = False
        self.tick_count = 0
        self.events: list[str] = []
        self.truth_grid: list[list[int]] = []
        self.known_grid: list[list[int]] = []
        self.robots: list[SimRobot] = []
        self.survivors: list[SimSurvivor] = []
        self.hazard_zones: list[tuple[int, int, float]] = []
        self.reset()

    def reset(self) -> None:
        """Reset the disaster environment, occupancy map, robots, and survivors."""
        self.running = False
        self.tick_count = 0
        self.events = ["[T+0] Simulation initialized (SYNTHETIC_SIMULATION)."]

        # Build ground-truth disaster grid
        self.truth_grid = [[FREE for _ in range(self.width)] for _ in range(self.height)]
        for x in range(self.width):
            self.truth_grid[0][x] = OBSTACLE
            self.truth_grid[self.height - 1][x] = OBSTACLE
        for y in range(self.height):
            self.truth_grid[y][0] = OBSTACLE
            self.truth_grid[y][self.width - 1] = OBSTACLE

        # Structural rubble walls with doorways/corridors
        static_walls = [
            *((6, y) for y in range(1, 11) if y not in (4, 8)),
            *((12, y) for y in range(3, 15) if y not in (6, 11)),
            *((17, y) for y in range(1, 12) if y not in (3, 9)),
            (9, 5), (9, 6), (10, 6),
            (14, 4), (15, 4), (15, 8), (15, 9),
            (20, 6), (20, 7), (21, 7),
        ]
        for wx, wy in static_walls:
            if in_bounds(wx, wy, self.width, self.height):
                self.truth_grid[wy][wx] = OBSTACLE

        self.truth_grid[BASE_POS[1]][BASE_POS[0]] = BASE

        # Known occupancy grid starts UNKNOWN except around base
        self.known_grid = [[UNKNOWN for _ in range(self.width)] for _ in range(self.height)]
        self.known_grid[BASE_POS[1]][BASE_POS[0]] = BASE

        self.hazard_zones = [
            (9, 10, 260.0),
            (15, 5, 310.0),
            (20, 11, 220.0),
        ]

        self.survivors = [
            SimSurvivor("SURV-A", 4, 12, vital_signal="STRONG_ACOUSTIC"),
            SimSurvivor("SURV-B", 10, 2, vital_signal="THERMAL_SIGNATURE"),
            SimSurvivor("SURV-C", 15, 13, vital_signal="WEAK_PULSE"),
            SimSurvivor("SURV-D", 21, 3, vital_signal="INTERMITTENT_TAP"),
        ]

        self.robots = [
            SimRobot("SR-01", "SCOUT", 1, 2, battery_pct=96.0, current_task="Frontier mapping"),
            SimRobot("SR-02", "MEDIC_EXTRACTOR", 2, 1, battery_pct=92.0, current_task="Standby for survivor extraction"),
            SimRobot("SR-03", "COMMS_RELAY", 2, 2, battery_pct=98.0, current_task="Mesh relay positioning"),
        ]

        # Initial LiDAR scan at T=0
        for robot in self.robots:
            rays, min_d, _ = cast_lidar_rays(
                self.truth_grid, self.known_grid, (robot.x, robot.y)
            )
            robot.lidar_rays = rays
            robot.lidar_min_m = min_d

    def spawn_dynamic_obstacle(self, x: int | None = None, y: int | None = None) -> tuple[int, int] | None:
        """Spawn falling debris on a free cell (avoiding robots, base, and survivors)."""
        occupied = {(r.x, r.y) for r in self.robots} | {(s.x, s.y) for s in self.survivors} | {BASE_POS}
        if x is not None and y is not None:
            if in_bounds(x, y, self.width, self.height) and (x, y) not in occupied:
                self.truth_grid[y][x] = DYNAMIC_OBSTACLE
                self.events.append(f"[T+{self.tick_count}] Falling debris spawned at ({x}, {y}).")
                return (x, y)
            return None

        candidates = [
            (cx, cy)
            for cy in range(2, self.height - 2)
            for cx in range(3, self.width - 2)
            if self.truth_grid[cy][cx] == FREE and (cx, cy) not in occupied
        ]
        if not candidates:
            return None
        cx, cy = self.rng.choice(candidates)
        self.truth_grid[cy][cx] = DYNAMIC_OBSTACLE
        self.events.append(f"[T+{self.tick_count}] Falling debris spawned at ({cx}, {cy}).")
        return (cx, cy)

    def _assign_target(self, robot: SimRobot, claimed_targets: set[tuple[int, int]]) -> None:
        if robot.battery_pct <= 22.0:
            robot.status = "LOW_BATTERY"
            robot.target = BASE_POS
            robot.current_task = "Returning to base for recharge"
            return

        if robot.role == "MEDIC_EXTRACTOR":
            detected = [s for s in self.survivors if s.status == "DETECTED"]
            if detected:
                nearest = min(detected, key=lambda s: abs(s.x - robot.x) + abs(s.y - robot.y))
                robot.target = (nearest.x, nearest.y)
                robot.current_task = f"Routing to assist {nearest.survivor_id}"
                return

        if robot.role == "COMMS_RELAY":
            # Position near centroid of SR-01 and SR-02 to maintain mesh link
            others = [r for r in self.robots if r.robot_id != robot.robot_id and r.status != "OFFLINE"]
            if others:
                avg_x = round(sum(r.x for r in others) / len(others))
                avg_y = round(sum(r.y for r in others) / len(others))
                if self.known_grid[avg_y][avg_x] not in BLOCKED_CELLS:
                    robot.target = (avg_x, avg_y)
                    robot.current_task = f"Maintaining mesh relay near ({avg_x}, {avg_y})"
                    return

        frontier = find_nearest_frontier(self.known_grid, (robot.x, robot.y), exclude=claimed_targets)
        if frontier is not None:
            robot.target = frontier
            claimed_targets.add(frontier)
            robot.current_task = f"Exploring frontier ({frontier[0]}, {frontier[1]})"
        else:
            robot.target = BASE_POS
            robot.current_task = "Sector mapped; returning to base"

    def _update_sensors(self, robot: SimRobot) -> None:
        # Gas & thermal readings based on proximity to hazard zones and survivors
        gas = 30.0 + self.rng.uniform(-3.0, 5.0)
        for hx, hy, ppm in self.hazard_zones:
            dist = math.hypot(robot.x - hx, robot.y - hy)
            if dist < 4.5:
                gas = max(gas, ppm * max(0.25, 1.0 - dist / 5.0))
        robot.gas_ppm = round(gas, 1)

        thermal = 24.0 + self.rng.uniform(-0.5, 0.8)
        acoustic = 42.0 + self.rng.uniform(-2.0, 3.0)
        for surv in self.survivors:
            dist = math.hypot(robot.x - surv.x, robot.y - surv.y)
            if dist <= 3.5:
                thermal = max(thermal, 36.8 - dist * 1.1)
                acoustic = max(acoustic, 74.0 - dist * 4.5)
                if surv.status == "UNDETECTED" and dist <= 3.2:
                    surv.status = "DETECTED"
                    self.events.append(
                        f"[T+{self.tick_count}] {robot.robot_id} detected {surv.survivor_id} at ({surv.x}, {surv.y})!"
                    )
                if surv.status == "DETECTED" and robot.role == "MEDIC_EXTRACTOR" and dist <= 1.2:
                    surv.status = "ASSISTED"
                    self.events.append(
                        f"[T+{self.tick_count}] {robot.robot_id} reached and assisted {surv.survivor_id}."
                    )

        robot.thermal_c = round(thermal, 1)
        robot.acoustic_db = round(acoustic, 1)
        robot.imu_tilt_deg = round(
            (18.5 if robot.gas_ppm > 200 else 3.2) + self.rng.uniform(0.0, 2.5), 1
        )
        if robot.battery_pct <= 0:
            robot.status = "OFFLINE"
            robot.current_task = "Battery depleted (OFFLINE)"
        elif robot.battery_pct <= 22.0:
            robot.status = "LOW_BATTERY"
        elif robot.gas_ppm > 240.0:
            robot.status = "DEGRADED"
        else:
            robot.status = "ACTIVE"

    def step(self) -> None:
        """Advance the simulation by one tick."""
        self.tick_count += 1

        # Trigger one organic dynamic debris event at tick 12 for demonstration
        if self.tick_count == 12:
            self.spawn_dynamic_obstacle()

        claimed_targets: set[tuple[int, int]] = set()
        for robot in self.robots:
            if robot.status == "OFFLINE":
                continue

            # Recharge if at base
            if (robot.x, robot.y) == BASE_POS and robot.battery_pct < 95.0:
                robot.battery_pct = min(100.0, round(robot.battery_pct + 6.0, 1))

            # Re-evaluate target if missing, reached, or low battery
            if (
                robot.target is None
                or (robot.x, robot.y) == robot.target
                or robot.battery_pct <= 22.0
                or (robot.role == "MEDIC_EXTRACTOR" and any(s.status == "DETECTED" for s in self.survivors))
            ):
                self._assign_target(robot, claimed_targets)

            # Plan or validate A* path on known_grid
            if robot.target is not None:
                need_replan = (
                    not robot.path
                    or robot.path[-1] != robot.target
                    or any(self.known_grid[py][px] in BLOCKED_CELLS for px, py in robot.path[1:])
                )
                if need_replan:
                    robot.path = astar_path(self.known_grid, (robot.x, robot.y), robot.target)
                    if not robot.path:
                        # Target blocked; clear target so next tick picks a new frontier
                        robot.target = None

            # Move 1 step along A* path
            if len(robot.path) > 1:
                nx, ny = robot.path[1]
                if self.truth_grid[ny][nx] in BLOCKED_CELLS:
                    # Immediate collision avoidance: mark obstacle and replan
                    self.known_grid[ny][nx] = self.truth_grid[ny][nx]
                    self.events.append(
                        f"[T+{self.tick_count}] {robot.robot_id} detected obstacle at ({nx}, {ny}); replanning A*."
                    )
                    robot.path = astar_path(self.known_grid, (robot.x, robot.y), robot.target) if robot.target else []
                else:
                    robot.x, robot.y = nx, ny
                    robot.path = robot.path[1:]
                    drain = 0.65 if robot.gas_ppm > 200 else 0.45
                    robot.battery_pct = max(0.0, round(robot.battery_pct - drain, 1))
            else:
                robot.battery_pct = max(0.0, round(robot.battery_pct - 0.15, 1))

            # Cast LiDAR rays from new position
            rays, min_d, new_dynamic = cast_lidar_rays(
                self.truth_grid, self.known_grid, (robot.x, robot.y)
            )
            robot.lidar_rays = rays
            robot.lidar_min_m = min_d
            if new_dynamic:
                self.events.append(
                    f"[T+{self.tick_count}] {robot.robot_id} LiDAR mapped dynamic debris at {new_dynamic[0]}."
                )

            self._update_sensors(robot)

        # Keep event log bounded
        if len(self.events) > 40:
            self.events = self.events[-40:]

    def to_telemetry_batch(self) -> SwarmTelemetryBatch:
        """Export current simulation state as a Phase-1/Phase-4 compatible SwarmTelemetryBatch."""
        now = datetime.now(timezone.utc).isoformat()
        return SwarmTelemetryBatch(
            simulation_label="SYNTHETIC_SIMULATION",
            incident_id=f"SIM-HYD-T{self.tick_count:04d}",
            sector="Collapsed Industrial Wing B (2D Simulation)",
            robots=[
                RobotTelemetry(
                    robot_id=r.robot_id,
                    role=r.role,
                    status=r.status,
                    position=Position2D(x=float(r.x), y=float(r.y)),
                    battery_pct=r.battery_pct,
                    sensors=SensorReadings(
                        thermal_c=r.thermal_c,
                        gas_ppm=r.gas_ppm,
                        lidar_min_m=r.lidar_min_m,
                        imu_tilt_deg=r.imu_tilt_deg,
                        acoustic_db=r.acoustic_db,
                    ),
                    current_task=r.current_task,
                    timestamp_utc=now,
                )
                for r in self.robots
            ],
        )

    def get_state(self) -> dict:
        """Return full simulation snapshot for the 2D interactive UI."""
        total_cells = self.width * self.height
        explored = sum(
            1
            for row in self.known_grid
            for cell in row
            if cell != UNKNOWN
        )
        return {
            "simulation_label": "SYNTHETIC_SIMULATION",
            "running": self.running,
            "tick": self.tick_count,
            "width": self.width,
            "height": self.height,
            "explored_pct": round((explored / total_cells) * 100.0, 1),
            "known_grid": self.known_grid,
            "robots": [
                {
                    "robot_id": r.robot_id,
                    "role": r.role,
                    "x": r.x,
                    "y": r.y,
                    "battery_pct": r.battery_pct,
                    "status": r.status,
                    "current_task": r.current_task,
                    "target": list(r.target) if r.target else None,
                    "path": [list(p) for p in r.path],
                    "sensors": {
                        "thermal_c": r.thermal_c,
                        "gas_ppm": r.gas_ppm,
                        "lidar_min_m": r.lidar_min_m,
                        "imu_tilt_deg": r.imu_tilt_deg,
                        "acoustic_db": r.acoustic_db,
                    },
                    "lidar_rays": r.lidar_rays,
                }
                for r in self.robots
            ],
            "survivors": [
                {
                    "survivor_id": s.survivor_id,
                    "x": s.x,
                    "y": s.y,
                    "status": s.status,
                    "vital_signal": s.vital_signal,
                }
                for s in self.survivors
            ],
            "events": self.events[-15:],
        }
