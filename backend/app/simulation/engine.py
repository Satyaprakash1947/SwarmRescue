"""Phase 2-5 2D disaster simulation engine with evidence, allocation, scenarios, and approvals."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
import random
from typing import Any, Literal
from app.approvals import ApprovalCenter, MissionProposal
from app.evidence import EvidenceRegistry
from app.persistence import MissionPersistence
from app.models import (
    Position2D,
    RobotTelemetry,
    SensorReadings,
    SwarmTelemetryBatch,
)
from app.simulation.allocator import score_robots_for_task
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

SCENARIOS: dict[str, dict[str, Any]] = {
    "earthquake_sar": {
        "name": "Earthquake Search and Rescue",
        "seed": 42,
        "description": "Collapsed industrial wing with 4 survivors and scattered rubble.",
    },
    "comms_failure": {
        "name": "Robot Communication Failure",
        "seed": 108,
        "description": "SR-01 experiences intermittent mesh drop near deep rubble.",
    },
    "corridor_collapse": {
        "name": "Unexpected Corridor Collapse",
        "seed": 256,
        "description": "Dynamic debris blocks the primary central corridor mid-mission.",
    },
    "multi_survivor": {
        "name": "Multiple Survivor Prioritization",
        "seed": 314,
        "description": "Multiple simultaneous thermal/acoustic detections requiring triage.",
    },
    "sensor_conflict": {
        "name": "Conflicting Sensor Observations",
        "seed": 512,
        "description": "Thermal spike without acoustic confirmation tests uncertainty reasoning.",
    },
}


@dataclass
class SimSurvivor:
    survivor_id: str
    x: int
    y: int
    status: Literal["UNDETECTED", "DETECTED", "ASSISTED"] = "UNDETECTED"
    vital_signal: str = "WEAK_PULSE"
    detected_tick: int | None = None
    assisted_tick: int | None = None


@dataclass
class SimRobot:
    robot_id: str
    role: Literal["SCOUT", "MEDIC_EXTRACTOR", "COMMS_RELAY"]
    x: int
    y: int
    battery_pct: float = 100.0
    status: Literal["ACTIVE", "DEGRADED", "LOW_BATTERY", "OFFLINE"] = "ACTIVE"
    connected: bool = True
    current_task: str = "Initializing"
    speed_mps: float = 0.0
    distance_travelled: float = 0.0
    mission_progress: int = 0
    sensor_status: str = "NOMINAL"
    assigned_mission_id: str | None = None
    target: tuple[int, int] | None = None
    path: list[tuple[int, int]] = field(default_factory=list)
    thermal_c: float = 24.0
    gas_ppm: float = 35.0
    lidar_min_m: float = 6.0
    imu_tilt_deg: float = 1.5
    acoustic_db: float = 42.0
    lidar_rays: list[dict[str, Any]] = field(default_factory=list)


class DisasterSimulation:
    """Stateful 2D disaster simulation (clearly labeled SYNTHETIC_SIMULATION)."""

    def __init__(
        self,
        scenario_id: str = "earthquake_sar",
        session_id: str | None = None,
        persistence: MissionPersistence | None = None,
    ) -> None:
        self.width = GRID_WIDTH
        self.height = GRID_HEIGHT
        self.scenario_id = scenario_id
        self.persistence = persistence or MissionPersistence()
        self.session_id = session_id or self.persistence.new_session_id()
        self.rng = random.Random(SCENARIOS[scenario_id]["seed"])
        self.running = False
        self.emergency_stopped = False
        self.speed_multiplier = 1.0
        self.tick_count = 0
        self.events: list[dict[str, Any]] = []
        self.truth_grid: list[list[int]] = []
        self.known_grid: list[list[int]] = []
        self.robots: list[SimRobot] = []
        self.survivors: list[SimSurvivor] = []
        self.hazard_zones: list[tuple[int, int, float]] = []
        self.evidence = EvidenceRegistry()
        self.approvals = ApprovalCenter()
        self.analytics_history: list[dict[str, Any]] = []
        self.gemini_latencies_ms: list[float] = []
        self.reset(scenario_id)

    def _log_event(
        self,
        actor: str,
        severity: Literal["INFO", "WARNING", "CRITICAL"],
        description: str,
        mission_ref: str | None = None,
    ) -> None:
        self.events.append(
            {
                "timestamp": datetime.now(timezone.utc).strftime("%H:%M:%S"),
                "tick": self.tick_count,
                "actor": actor,
                "severity": severity,
                "description": description,
                "mission_ref": mission_ref,
            }
        )
        if len(self.events) > 120:
            self.events = self.events[-120:]

    def reset(self, scenario_id: str | None = None) -> None:
        """Reset simulation to T=0 for the selected deterministic scenario."""
        if scenario_id and scenario_id in SCENARIOS:
            self.scenario_id = scenario_id
        cfg = SCENARIOS[self.scenario_id]
        self.rng = random.Random(cfg["seed"])
        self.running = False
        self.emergency_stopped = False
        self.tick_count = 0
        self.events = []
        self.evidence.reset()
        self.approvals.reset()
        self.analytics_history = []
        self.gemini_latencies_ms = []

        self.truth_grid = [[FREE for _ in range(self.width)] for _ in range(self.height)]
        for x in range(self.width):
            self.truth_grid[0][x] = OBSTACLE
            self.truth_grid[self.height - 1][x] = OBSTACLE
        for y in range(self.height):
            self.truth_grid[y][0] = OBSTACLE
            self.truth_grid[y][self.width - 1] = OBSTACLE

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

        # Scenario-specific initial conditions
        if self.scenario_id == "corridor_collapse":
            self.truth_grid[4][6] = DYNAMIC_OBSTACLE
        elif self.scenario_id == "multi_survivor":
            self.survivors[0].status = "DETECTED"
            self.survivors[0].detected_tick = 0
            self.survivors[1].status = "DETECTED"
            self.survivors[1].detected_tick = 0
        elif self.scenario_id == "comms_failure":
            self.robots[0].x, self.robots[0].y = 5, 4
        elif self.scenario_id == "sensor_conflict":
            self.robots[0].x, self.robots[0].y = 4, 10

        for robot in self.robots:
            rays, min_d, _ = cast_lidar_rays(self.truth_grid, self.known_grid, (robot.x, robot.y))
            robot.lidar_rays = rays
            robot.lidar_min_m = min_d

        self._log_event("SYSTEM", "INFO", f"Scenario '{cfg['name']}' initialized (SYNTHETIC_SIMULATION).")
        self.persistence.save_session_meta(self.session_id, self.scenario_id, cfg["name"])

        if self.scenario_id == "sensor_conflict":
            self.inject_sensor_conflict("SR-01")
        if self.scenario_id == "comms_failure":
            self.disconnect_robot("SR-01")

        self._record_analytics_point()
        if self.tick_count % 10 == 0:
            self.persistence.save_periodic_snapshot(
                self.session_id,
                self.tick_count,
                self.analytics_history[-1],
            )

    def get_robot(self, robot_id: str) -> SimRobot | None:
        return next((r for r in self.robots if r.robot_id == robot_id), None)

    def emergency_stop(self) -> None:
        """Immediately halt all simulation movement independently of Gemini."""
        self.emergency_stopped = True
        self.running = False
        for r in self.robots:
            r.speed_mps = 0.0
        self._log_event("OPERATOR", "CRITICAL", "EMERGENCY STOP activated — all robot movement suspended.")

    def clear_emergency_stop(self) -> None:
        self.emergency_stopped = False
        self._log_event("OPERATOR", "INFO", "Emergency stop cleared.")

    def spawn_dynamic_obstacle(self, x: int | None = None, y: int | None = None) -> tuple[int, int] | None:
        occupied = {(r.x, r.y) for r in self.robots} | {(s.x, s.y) for s in self.survivors} | {BASE_POS}
        if x is not None and y is not None:
            if in_bounds(x, y, self.width, self.height) and (x, y) not in occupied:
                self.truth_grid[y][x] = DYNAMIC_OBSTACLE
                self._log_event("SYSTEM", "WARNING", f"Falling debris spawned at ({x}, {y}).")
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
        self._log_event("SYSTEM", "WARNING", f"Falling debris spawned at ({cx}, {cy}).")
        return (cx, cy)

    def disconnect_robot(self, robot_id: str) -> dict[str, Any]:
        """Mark robot offline, suspend affected assignments, and propose alternative reassignment."""
        robot = self.get_robot(robot_id)
        if robot is None:
            return {"error": f"Robot {robot_id} not found"}

        robot.connected = False
        robot.status = "OFFLINE"
        robot.speed_mps = 0.0
        suspended_target = robot.target
        if suspended_target is None:
            for p in self.approvals._proposals:
                if p.assigned_robot == robot_id and p.approval_status in {"PENDING", "APPROVED"}:
                    suspended_target = (p.target_coordinates[0], p.target_coordinates[1])
                    break
        robot.target = None
        robot.path = []
        robot.assigned_mission_id = None
        robot.current_task = "DISCONNECTED (Offline)"

        obs = self.evidence.record(
            robot_id=robot_id,
            tick=self.tick_count,
            coordinates=[robot.x, robot.y],
            observation_type="COMMS_LOSS",
            confidence=0.99,
            sensor_source="COMMS_MESH",
            summary=f"{robot_id} lost mesh connectivity at ({robot.x}, {robot.y}).",
            raw_data={"battery_pct": robot.battery_pct},
        )
        self._log_event(robot_id, "CRITICAL", f"Connection lost at ({robot.x}, {robot.y}).")
        suspended_missions = self.approvals.suspend_for_robot(robot_id, f"Invalidated: {robot_id} disconnected.")

        # Compute deterministic reassignment proposal for human approval
        proposal = None
        no_eligible_reason = None
        target = suspended_target
        if target is None or self.known_grid[target[1]][target[0]] in BLOCKED_CELLS:
            target = find_nearest_frontier(self.known_grid, (robot.x, robot.y))
        if target is not None:
            mission_type = "ASSIST_SURVIVOR" if any(
                s.status == "DETECTED" and (s.x, s.y) == target for s in self.survivors
            ) else "EXPLORE_FRONTIER"
            scoring = score_robots_for_task(
                self.robots,
                self.known_grid,
                target,
                mission_type,
                priority_weight=0.9,
                hazard_zones=self.hazard_zones,
            )
            if not scoring["selected_robot"]:
                fallback = find_nearest_frontier(self.known_grid, (robot.x, robot.y))
                if fallback is not None and fallback != target:
                    target = fallback
                    scoring = score_robots_for_task(
                        self.robots,
                        self.known_grid,
                        target,
                        "EXPLORE_FRONTIER",
                        priority_weight=0.85,
                        hazard_zones=self.hazard_zones,
                    )
            if scoring["selected_robot"]:
                best = scoring["eligible_robots"][0]
                proposal = self.approvals.create_proposal(
                    mission_objective=f"Reassigned from offline {robot_id}: reach ({target[0]}, {target[1]})",
                    mission_type="REASSIGNMENT",
                    assigned_robot=best["robot_id"],
                    target_coordinates=[target[0], target[1]],
                    estimated_path_length=best["estimated_path_length"],
                    battery_cost_estimate=best["estimated_battery_cost"],
                    risk_assessment=scoring["risk_level"],
                    supporting_evidence=[obs.report_id],
                    ai_explanation=(
                        f"{robot_id} disconnected; deterministic allocator selected {best['robot_id']} "
                        f"(score {best['total_score']}, path {best['estimated_path_length']}m, "
                        f"batt cost {best['estimated_battery_cost']}%)."
                    ),
                    alternative_robot_options=scoring["eligible_robots"],
                    created_tick=self.tick_count,
                )
                self._log_event(
                    "SYSTEM",
                    "WARNING",
                    f"Reassignment {proposal.mission_id} awaiting operator approval for {best['robot_id']}.",
                    mission_ref=proposal.mission_id,
                )
            else:
                no_eligible_reason = "No eligible robot meets battery/path/connectivity constraints."
                self._log_event("SYSTEM", "CRITICAL", f"Reassignment failed after {robot_id} disconnect: {no_eligible_reason}")

        return {
            "robot_id": robot_id,
            "evidence_id": obs.report_id,
            "invalidated_missions": [m.mission_id for m in suspended_missions],
            "reassignment_proposal": proposal.to_dict() if proposal else None,
            "no_eligible_robot": proposal is None,
            "no_eligible_reason": no_eligible_reason,
        }

    def restore_robot(self, robot_id: str) -> dict[str, Any]:
        robot = self.get_robot(robot_id)
        if robot is None:
            return {"error": f"Robot {robot_id} not found"}
        robot.connected = True
        robot.status = "LOW_BATTERY" if robot.battery_pct <= 22.0 else "ACTIVE"
        robot.current_task = "Reconnected — awaiting task"
        self._log_event(robot_id, "INFO", "Mesh connectivity restored.")
        return {"robot_id": robot_id, "status": robot.status}

    def trigger_low_battery(self, robot_id: str) -> dict[str, Any]:
        robot = self.get_robot(robot_id)
        if robot is None:
            return {"error": f"Robot {robot_id} not found"}
        robot.battery_pct = 18.0
        robot.status = "LOW_BATTERY"
        robot.target = BASE_POS
        robot.current_task = "LOW_BATTERY — routing to base"
        self._log_event(robot_id, "WARNING", "Low battery triggered (18.0%); initiating RTB.")
        return {"robot_id": robot_id, "battery_pct": robot.battery_pct}

    def inject_sensor_conflict(self, robot_id: str) -> dict[str, Any]:
        robot = self.get_robot(robot_id)
        if robot is None:
            return {"error": f"Robot {robot_id} not found"}
        robot.thermal_c = 37.4
        robot.acoustic_db = 31.0
        robot.sensor_status = "CONFLICT"
        obs = self.evidence.record(
            robot_id=robot_id,
            tick=self.tick_count,
            coordinates=[robot.x, robot.y],
            observation_type="SENSOR_CONFLICT",
            confidence=0.42,
            sensor_source="THERMAL_CAM",
            summary=f"Conflicting reading at ({robot.x}, {robot.y}): thermal 37.4C vs acoustic 31.0dB.",
            raw_data={"thermal_c": 37.4, "acoustic_db": 31.0},
        )
        self._log_event(robot_id, "WARNING", f"Sensor conflict detected ({obs.report_id}).")
        return obs.to_dict()

    def apply_approved_mission(self, proposal: MissionProposal) -> None:
        robot = self.get_robot(proposal.assigned_robot)
        if robot is None:
            return
        tx, ty = proposal.target_coordinates
        robot.target = (tx, ty)
        robot.path = astar_path(self.known_grid, (robot.x, robot.y), (tx, ty))
        robot.assigned_mission_id = proposal.mission_id
        robot.current_task = f"[{proposal.mission_id}] {proposal.mission_objective}"
        self._log_event(
            "OPERATOR",
            "INFO",
            f"Approved {proposal.mission_id} -> {robot.robot_id} to ({tx}, {ty}).",
            mission_ref=proposal.mission_id,
        )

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
            others = [r for r in self.robots if r.robot_id != robot.robot_id and r.connected and r.status != "OFFLINE"]
            if others:
                avg_x = round(sum(r.x for r in others) / len(others))
                avg_y = round(sum(r.y for r in others) / len(others))
                if in_bounds(avg_x, avg_y, self.width, self.height) and self.known_grid[avg_y][avg_x] not in BLOCKED_CELLS:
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
        gas = 30.0 + self.rng.uniform(-3.0, 5.0)
        for hx, hy, ppm in self.hazard_zones:
            dist = math.hypot(robot.x - hx, robot.y - hy)
            if dist < 4.5:
                gas = max(gas, ppm * max(0.25, 1.0 - dist / 5.0))
        robot.gas_ppm = round(gas, 1)
        if robot.gas_ppm > 240.0 and self.tick_count % 5 == 0:
            self.evidence.record(
                robot_id=robot.robot_id,
                tick=self.tick_count,
                coordinates=[robot.x, robot.y],
                observation_type="GAS_HAZARD",
                confidence=0.91,
                sensor_source="GAS_SPECTROMETER",
                summary=f"Elevated gas hazard ({robot.gas_ppm} ppm) near ({robot.x}, {robot.y}).",
                raw_data={"gas_ppm": robot.gas_ppm},
            )

        thermal = 24.0 + self.rng.uniform(-0.5, 0.8)
        acoustic = 42.0 + self.rng.uniform(-2.0, 3.0)
        for surv in self.survivors:
            dist = math.hypot(robot.x - surv.x, robot.y - surv.y)
            if dist <= 3.5:
                thermal = max(thermal, 36.8 - dist * 1.1)
                acoustic = max(acoustic, 74.0 - dist * 4.5)
                if surv.status == "UNDETECTED" and dist <= 3.2:
                    surv.status = "DETECTED"
                    surv.detected_tick = self.tick_count
                    obs = self.evidence.record(
                        robot_id=robot.robot_id,
                        tick=self.tick_count,
                        coordinates=[surv.x, surv.y],
                        observation_type="THERMAL_SURVIVOR",
                        confidence=round(max(0.65, 0.96 - dist * 0.08), 2),
                        sensor_source="THERMAL_CAM",
                        summary=f"Possible survivor {surv.survivor_id} ({surv.vital_signal}) detected at ({surv.x}, {surv.y}).",
                        raw_data={"thermal_c": round(thermal, 1), "acoustic_db": round(acoustic, 1)},
                    )
                    self._log_event(
                        robot.robot_id,
                        "CRITICAL",
                        f"Detected {surv.survivor_id} at ({surv.x}, {surv.y}) [{obs.report_id}].",
                    )
                if surv.status == "DETECTED" and robot.role == "MEDIC_EXTRACTOR" and dist <= 1.2:
                    surv.status = "ASSISTED"
                    surv.assisted_tick = self.tick_count
                    if robot.assigned_mission_id:
                        p = self.approvals.get(robot.assigned_mission_id)
                        if p and p.approval_status == "APPROVED":
                            p.approval_status = "EXECUTED"
                    self._log_event(
                        robot.robot_id,
                        "INFO",
                        f"Assisted {surv.survivor_id} at ({surv.x}, {surv.y}).",
                        mission_ref=robot.assigned_mission_id,
                    )
                    robot.assigned_mission_id = None

        if robot.sensor_status != "CONFLICT":
            robot.thermal_c = round(thermal, 1)
            robot.acoustic_db = round(acoustic, 1)
        robot.imu_tilt_deg = round((18.5 if robot.gas_ppm > 200 else 3.2) + self.rng.uniform(0.0, 2.5), 1)

        if not robot.connected or robot.battery_pct <= 0:
            robot.status = "OFFLINE"
            robot.connected = False
        elif robot.battery_pct <= 22.0:
            robot.status = "LOW_BATTERY"
        elif robot.gas_ppm > 240.0 or robot.sensor_status == "CONFLICT":
            robot.status = "DEGRADED"
        else:
            robot.status = "ACTIVE"

    def _record_analytics_point(self) -> None:
        total_cells = self.width * self.height
        explored = sum(1 for row in self.known_grid for cell in row if cell != UNKNOWN)
        explored_pct = round((explored / total_cells) * 100.0, 1)
        point: dict[str, Any] = {
            "tick": self.tick_count,
            "explored_pct": explored_pct,
            "survivors_detected": sum(1 for s in self.survivors if s.status in {"DETECTED", "ASSISTED"}),
            "survivors_assisted": sum(1 for s in self.survivors if s.status == "ASSISTED"),
            "evidence_validation_rate": self.evidence.validation_rate(),
        }
        for r in self.robots:
            point[f"{r.robot_id}_battery"] = r.battery_pct
            point[f"{r.robot_id}_distance"] = round(r.distance_travelled, 1)
        self.analytics_history.append(point)
        if len(self.analytics_history) > 120:
            self.analytics_history = self.analytics_history[-120:]

    def step(self) -> None:
        """Advance simulation by one tick (no-op if emergency_stopped)."""
        if self.emergency_stopped:
            return
        self.tick_count += 1

        if self.tick_count == 12 and self.scenario_id in {"earthquake_sar", "corridor_collapse"}:
            self.spawn_dynamic_obstacle()

        claimed_targets: set[tuple[int, int]] = {
            r.target for r in self.robots if r.connected and r.target is not None
        }
        reserved_next_cells: set[tuple[int, int]] = set()

        for robot in self.robots:
            if not robot.connected or robot.status == "OFFLINE":
                robot.speed_mps = 0.0
                continue

            if (robot.x, robot.y) == BASE_POS and robot.battery_pct < 95.0:
                robot.battery_pct = min(100.0, round(robot.battery_pct + 6.0, 1))

            if (
                robot.target is None
                or (robot.x, robot.y) == robot.target
                or (robot.battery_pct <= 22.0 and robot.target != BASE_POS)
            ):
                self._assign_target(robot, claimed_targets)

            if robot.target is not None:
                need_replan = (
                    not robot.path
                    or robot.path[-1] != robot.target
                    or any(self.known_grid[py][px] in BLOCKED_CELLS for px, py in robot.path[1:])
                )
                if need_replan:
                    robot.path = astar_path(self.known_grid, (robot.x, robot.y), robot.target)
                    if not robot.path:
                        robot.target = None

            if len(robot.path) > 1:
                nx, ny = robot.path[1]
                if self.truth_grid[ny][nx] in BLOCKED_CELLS:
                    self.known_grid[ny][nx] = self.truth_grid[ny][nx]
                    self.evidence.record(
                        robot_id=robot.robot_id,
                        tick=self.tick_count,
                        coordinates=[nx, ny],
                        observation_type="DYNAMIC_DEBRIS",
                        confidence=0.95,
                        sensor_source="LIDAR",
                        summary=f"Obstacle detected at ({nx}, {ny}); A* replanning.",
                    )
                    robot.path = astar_path(self.known_grid, (robot.x, robot.y), robot.target) if robot.target else []
                    robot.speed_mps = 0.0
                elif (nx, ny) in reserved_next_cells:
                    # Collision avoidance: yield this tick
                    robot.speed_mps = 0.0
                else:
                    reserved_next_cells.add((nx, ny))
                    robot.x, robot.y = nx, ny
                    robot.path = robot.path[1:]
                    robot.speed_mps = 1.0
                    robot.distance_travelled = round(robot.distance_travelled + 1.0, 1)
                    drain = 0.65 if robot.gas_ppm > 200 else 0.45
                    robot.battery_pct = max(0.0, round(robot.battery_pct - drain, 1))
                    if robot.target:
                        rem = max(0, len(robot.path) - 1)
                        robot.mission_progress = 100 if rem == 0 else max(10, min(95, 100 - rem * 6))
                        if (robot.x, robot.y) == robot.target and robot.assigned_mission_id:
                            p = self.approvals.get(robot.assigned_mission_id)
                            if p and p.approval_status == "APPROVED":
                                p.approval_status = "EXECUTED"
                                p.decision_note = f"Completed by {robot.robot_id} at T+{self.tick_count}."
                                self._log_event(
                                    robot.robot_id,
                                    "INFO",
                                    f"Completed mission {p.mission_id} at ({robot.x}, {robot.y}).",
                                    mission_ref=p.mission_id,
                                )
                            robot.assigned_mission_id = None
            else:
                robot.speed_mps = 0.0
                robot.battery_pct = max(0.0, round(robot.battery_pct - 0.15, 1))

            rays, min_d, new_dynamic = cast_lidar_rays(
                self.truth_grid, self.known_grid, (robot.x, robot.y)
            )
            robot.lidar_rays = rays
            robot.lidar_min_m = min_d
            if new_dynamic:
                obs = self.evidence.record(
                    robot_id=robot.robot_id,
                    tick=self.tick_count,
                    coordinates=[new_dynamic[0][0], new_dynamic[0][1]],
                    observation_type="DYNAMIC_DEBRIS",
                    confidence=0.94,
                    sensor_source="LIDAR",
                    summary=f"LiDAR mapped dynamic debris at {new_dynamic[0]}.",
                )
                self._log_event(robot.robot_id, "WARNING", f"LiDAR mapped dynamic debris at {new_dynamic[0]} [{obs.report_id}].")

            self._update_sensors(robot)

        self._record_analytics_point()
        if self.tick_count % 10 == 0:
            self.persistence.save_periodic_snapshot(
                self.session_id,
                self.tick_count,
                self.analytics_history[-1],
            )

    def to_telemetry_batch(self) -> SwarmTelemetryBatch:
        now = datetime.now(timezone.utc).isoformat()
        return SwarmTelemetryBatch(
            simulation_label="SYNTHETIC_SIMULATION",
            incident_id=f"SIM-HYD-T{self.tick_count:04d}",
            sector=SCENARIOS[self.scenario_id]["name"],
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

    def to_gemini_context(self) -> dict[str, Any]:
        """Strict discovered-only context for Gemini (NEVER exposes truth_grid or UNDETECTED survivors)."""
        total_cells = self.width * self.height
        explored = sum(1 for row in self.known_grid for cell in row if cell != UNKNOWN)
        discovered_obstacles = [
            [x, y]
            for y in range(self.height)
            for x in range(self.width)
            if self.known_grid[y][x] in BLOCKED_CELLS
        ]
        return {
            "simulation_label": "SYNTHETIC_SIMULATION",
            "scenario": SCENARIOS[self.scenario_id]["name"],
            "tick": self.tick_count,
            "emergency_stopped": self.emergency_stopped,
            "exploration_coverage_pct": round((explored / total_cells) * 100.0, 1),
            "discovered_obstacle_count": len(discovered_obstacles),
            "robots": [
                {
                    "robot_id": r.robot_id,
                    "role": r.role,
                    "connected": r.connected,
                    "status": r.status,
                    "coordinates": [r.x, r.y],
                    "battery_pct": r.battery_pct,
                    "current_task": r.current_task,
                    "sensor_status": r.sensor_status,
                    "sensors": {
                        "thermal_c": r.thermal_c,
                        "gas_ppm": r.gas_ppm,
                        "lidar_min_m": r.lidar_min_m,
                        "imu_tilt_deg": r.imu_tilt_deg,
                        "acoustic_db": r.acoustic_db,
                    },
                }
                for r in self.robots
            ],
            "detected_survivors": [
                {
                    "survivor_id": s.survivor_id,
                    "coordinates": [s.x, s.y],
                    "status": s.status,
                    "vital_signal": s.vital_signal,
                }
                for s in self.survivors
                if s.status != "UNDETECTED"
            ],
            "recent_evidence_observations": [
                {
                    "id": o["report_id"],
                    "robot": o["robot_id"],
                    "type": o["observation_type"],
                    "coords": o["coordinates"],
                    "conf": o["confidence"],
                    "summary": o["summary"],
                }
                for o in self.evidence.list_observations()[:8]
            ],
            "pending_missions": [
                {
                    "id": p["mission_id"],
                    "robot": p["assigned_robot"],
                    "target": p["target_coordinates"],
                    "status": p["approval_status"],
                }
                for p in self.approvals.list_proposals()
                if p["approval_status"] == "PENDING"
            ],
        }

    def get_state(self, reveal_truth: bool = False) -> dict[str, Any]:
        """Return full simulation snapshot. Undetected survivors are hidden in normal operator mode."""
        total_cells = self.width * self.height
        explored = sum(1 for row in self.known_grid for cell in row if cell != UNKNOWN)
        visible_survivors = [
            {
                "survivor_id": s.survivor_id,
                "x": s.x,
                "y": s.y,
                "status": s.status,
                "vital_signal": s.vital_signal,
                "detected_tick": s.detected_tick,
                "assisted_tick": s.assisted_tick,
            }
            for s in self.survivors
            if reveal_truth or s.status != "UNDETECTED"
        ]
        return {
            "simulation_label": "SYNTHETIC_SIMULATION",
            "session_id": self.session_id,
            "persistence": self.persistence.status(),
            "scenario_id": self.scenario_id,
            "scenarios": SCENARIOS,
            "running": self.running,
            "emergency_stopped": self.emergency_stopped,
            "speed_multiplier": self.speed_multiplier,
            "tick": self.tick_count,
            "width": self.width,
            "height": self.height,
            "explored_pct": round((explored / total_cells) * 100.0, 1),
            "known_grid": self.known_grid,
            "hazard_zones": [{"x": hx, "y": hy, "ppm": ppm} for hx, hy, ppm in self.hazard_zones],
            "robots": [
                {
                    "robot_id": r.robot_id,
                    "role": r.role,
                    "connected": r.connected,
                    "x": r.x,
                    "y": r.y,
                    "battery_pct": r.battery_pct,
                    "status": r.status,
                    "current_task": r.current_task,
                    "speed_mps": r.speed_mps,
                    "distance_travelled": r.distance_travelled,
                    "mission_progress": r.mission_progress,
                    "sensor_status": r.sensor_status,
                    "assigned_mission_id": r.assigned_mission_id,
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
            "survivors": visible_survivors,
            "events": self.events[-30:],
            "evidence": self.evidence.list_observations(),
            "evidence_validation_rate": self.evidence.validation_rate(),
            "proposals": self.approvals.list_proposals(),
            "analytics": {
                "history": self.analytics_history,
                "gemini_latencies_ms": self.gemini_latencies_ms,
                "evidence_validation_rate": self.evidence.validation_rate(),
            },
        }
