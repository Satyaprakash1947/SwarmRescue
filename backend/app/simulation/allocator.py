"""Deterministic multi-robot task allocation with hard constraints and normalized scoring."""

from typing import Any
from app.simulation.grid import astar_path

CAPABILITY_MATRIX: dict[str, dict[str, float]] = {
    "SCOUT": {
        "EXPLORE_FRONTIER": 1.0,
        "VERIFY_SURVIVOR": 0.9,
        "ASSIST_SURVIVOR": 0.45,
        "MAINTAIN_RELAY": 0.5,
        "RETURN_TO_BASE": 1.0,
    },
    "MEDIC_EXTRACTOR": {
        "ASSIST_SURVIVOR": 1.0,
        "VERIFY_SURVIVOR": 0.85,
        "EXPLORE_FRONTIER": 0.65,
        "MAINTAIN_RELAY": 0.4,
        "RETURN_TO_BASE": 1.0,
    },
    "COMMS_RELAY": {
        "MAINTAIN_RELAY": 1.0,
        "EXPLORE_FRONTIER": 0.6,
        "VERIFY_SURVIVOR": 0.55,
        "ASSIST_SURVIVOR": 0.35,
        "RETURN_TO_BASE": 1.0,
    },
}


def score_robots_for_task(
    robots: list[Any],
    known_grid: list[list[int]],
    target: tuple[int, int],
    task_type: str,
    priority_weight: float = 0.8,
    hazard_zones: list[tuple[int, int, float]] | None = None,
) -> dict[str, Any]:
    """Evaluate all robots against hard constraints and normalized scoring parameters."""
    eligible: list[dict[str, Any]] = []
    ineligible: list[dict[str, Any]] = []
    hazards = hazard_zones or []

    # Environmental risk at target
    target_risk = 0.0
    for hx, hy, ppm in hazards:
        dist = ((target[0] - hx) ** 2 + (target[1] - hy) ** 2) ** 0.5
        if dist < 4.5:
            target_risk = max(target_risk, min(1.0, (ppm / 350.0) * (1.0 - dist / 5.0)))

    for r in robots:
        if not r.connected or r.status == "OFFLINE":
            ineligible.append({"robot_id": r.robot_id, "reason": "Robot offline / disconnected"})
            continue

        path = astar_path(known_grid, (r.x, r.y), target)
        if not path:
            ineligible.append({"robot_id": r.robot_id, "reason": "No valid A* path on discovered map"})
            continue

        path_len = max(0, len(path) - 1)
        est_battery_cost = round(path_len * (0.65 if target_risk > 0.5 else 0.45), 1)
        reserve = 0.0 if task_type == "RETURN_TO_BASE" else 15.0

        if r.battery_pct < est_battery_cost + reserve:
            ineligible.append(
                {
                    "robot_id": r.robot_id,
                    "reason": f"Insufficient battery ({r.battery_pct}% < {est_battery_cost + reserve:.1f}% required)",
                }
            )
            continue

        battery_norm = round(min(1.0, r.battery_pct / 100.0), 3)
        distance_norm = round(1.0 / (1.0 + path_len / 12.0), 3)
        capability_norm = CAPABILITY_MATRIX.get(r.role, {}).get(task_type, 0.5)
        safety_norm = round(1.0 - target_risk, 3)
        comms_norm = 1.0 if r.connected else 0.0
        priority_norm = round(max(0.0, min(1.0, priority_weight)), 3)

        total_score = round(
            0.22 * priority_norm
            + 0.20 * battery_norm
            + 0.23 * distance_norm
            + 0.20 * capability_norm
            + 0.10 * safety_norm
            + 0.05 * comms_norm,
            3,
        )

        eligible.append(
            {
                "robot_id": r.robot_id,
                "role": r.role,
                "total_score": total_score,
                "estimated_path_length": path_len,
                "estimated_battery_cost": est_battery_cost,
                "breakdown": {
                    "priority": priority_norm,
                    "battery": battery_norm,
                    "distance": distance_norm,
                    "capability": capability_norm,
                    "safety": safety_norm,
                    "comms": comms_norm,
                },
            }
        )

    eligible.sort(key=lambda item: item["total_score"], reverse=True)
    return {
        "task_type": task_type,
        "target": list(target),
        "selected_robot": eligible[0]["robot_id"] if eligible else None,
        "eligible_robots": eligible,
        "ineligible_robots": ineligible,
        "risk_level": "HIGH" if target_risk > 0.6 else ("MODERATE" if target_risk > 0.25 else "LOW"),
    }
