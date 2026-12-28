"""Human-in-the-loop Mission Approval Center with stale-recommendation rejection."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal
from app.simulation.allocator import score_robots_for_task

ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "CANCELLED", "EXECUTED", "STALE"]


@dataclass
class MissionProposal:
    mission_id: str
    mission_objective: str
    mission_type: str
    assigned_robot: str
    target_coordinates: list[int]
    estimated_path_length: int
    battery_cost_estimate: float
    risk_assessment: str
    supporting_evidence: list[str]
    ai_explanation: str
    alternative_robot_options: list[dict[str, Any]]
    approval_status: ApprovalStatus = "PENDING"
    created_tick: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    decision_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission_id,
            "mission_objective": self.mission_objective,
            "mission_type": self.mission_type,
            "assigned_robot": self.assigned_robot,
            "target_coordinates": self.target_coordinates,
            "estimated_path_length": self.estimated_path_length,
            "battery_cost_estimate": self.battery_cost_estimate,
            "risk_assessment": self.risk_assessment,
            "supporting_evidence": self.supporting_evidence,
            "ai_explanation": self.ai_explanation,
            "alternative_robot_options": self.alternative_robot_options,
            "approval_status": self.approval_status,
            "created_tick": self.created_tick,
            "created_at": self.created_at,
            "decision_note": self.decision_note,
        }


class ApprovalCenter:
    """Manages human-in-the-loop mission proposals and state revalidation."""

    STALE_TICK_THRESHOLD = 25

    def __init__(self) -> None:
        self._proposals: list[MissionProposal] = []
        self._counter = 0

    def reset(self) -> None:
        self._proposals.clear()
        self._counter = 0

    def create_proposal(
        self,
        mission_objective: str,
        mission_type: str,
        assigned_robot: str,
        target_coordinates: list[int],
        estimated_path_length: int,
        battery_cost_estimate: float,
        risk_assessment: str,
        supporting_evidence: list[str],
        ai_explanation: str,
        alternative_robot_options: list[dict[str, Any]],
        created_tick: int,
    ) -> MissionProposal:
        self._counter += 1
        proposal = MissionProposal(
            mission_id=f"MSN-{self._counter:03d}",
            mission_objective=mission_objective,
            mission_type=mission_type,
            assigned_robot=assigned_robot,
            target_coordinates=target_coordinates,
            estimated_path_length=estimated_path_length,
            battery_cost_estimate=battery_cost_estimate,
            risk_assessment=risk_assessment,
            supporting_evidence=supporting_evidence,
            ai_explanation=ai_explanation,
            alternative_robot_options=alternative_robot_options,
            created_tick=created_tick,
        )
        self._proposals.append(proposal)
        return proposal

    def list_proposals(self) -> list[dict[str, Any]]:
        return [p.to_dict() for p in reversed(self._proposals)]

    def get(self, mission_id: str) -> MissionProposal | None:
        return next((p for p in self._proposals if p.mission_id == mission_id), None)

    def suspend_for_robot(self, robot_id: str, reason: str) -> list[MissionProposal]:
        suspended: list[MissionProposal] = []
        for p in self._proposals:
            if p.assigned_robot == robot_id and p.approval_status in {"PENDING", "APPROVED"}:
                p.approval_status = "STALE"
                p.decision_note = reason
                suspended.append(p)
        return suspended

    def revalidate_and_approve(self, mission_id: str, sim: Any) -> tuple[bool, str, MissionProposal | None]:
        """Revalidate simulation state before approving/executing a proposal."""
        proposal = self.get(mission_id)
        if proposal is None:
            return False, f"Mission {mission_id} not found.", None

        if proposal.approval_status != "PENDING":
            return False, f"Mission {mission_id} is {proposal.approval_status}, not PENDING.", proposal

        if sim.emergency_stopped:
            return False, "Emergency stop is active; clear emergency stop before approving.", proposal

        if sim.tick_count - proposal.created_tick > self.STALE_TICK_THRESHOLD:
            proposal.approval_status = "STALE"
            proposal.decision_note = "Rejected as stale (simulation advanced beyond validity window)."
            return False, proposal.decision_note, proposal

        robot = sim.get_robot(proposal.assigned_robot)
        if robot is None or not robot.connected or robot.status == "OFFLINE":
            proposal.approval_status = "STALE"
            proposal.decision_note = f"Assigned robot {proposal.assigned_robot} is offline/disconnected."
            return False, proposal.decision_note, proposal

        # Re-score against current live state
        scoring = score_robots_for_task(
            sim.robots,
            sim.known_grid,
            (proposal.target_coordinates[0], proposal.target_coordinates[1]),
            proposal.mission_type,
            hazard_zones=sim.hazard_zones,
        )
        eligible_match = next(
            (e for e in scoring["eligible_robots"] if e["robot_id"] == proposal.assigned_robot),
            None,
        )
        if eligible_match is None:
            proposal.approval_status = "STALE"
            proposal.decision_note = f"Revalidation failed for {proposal.assigned_robot} on current map/battery."
            return False, proposal.decision_note, proposal

        # Apply mission to robot
        proposal.estimated_path_length = eligible_match["estimated_path_length"]
        proposal.battery_cost_estimate = eligible_match["estimated_battery_cost"]
        proposal.approval_status = "APPROVED"
        proposal.decision_note = f"Approved by operator at T+{sim.tick_count}."
        sim.apply_approved_mission(proposal)
        return True, f"Mission {mission_id} approved and dispatched to {proposal.assigned_robot}.", proposal

    def reject(self, mission_id: str, reason: str = "Rejected by operator") -> MissionProposal | None:
        p = self.get(mission_id)
        if p and p.approval_status == "PENDING":
            p.approval_status = "REJECTED"
            p.decision_note = reason
        return p

    def cancel(self, mission_id: str, reason: str = "Cancelled by operator") -> MissionProposal | None:
        p = self.get(mission_id)
        if p and p.approval_status in {"PENDING", "APPROVED"}:
            p.approval_status = "CANCELLED"
            p.decision_note = reason
        return p

    def modify(
        self,
        mission_id: str,
        sim: Any,
        assigned_robot: str | None = None,
        target_coordinates: list[int] | None = None,
    ) -> tuple[bool, str, MissionProposal | None]:
        p = self.get(mission_id)
        if p is None or p.approval_status != "PENDING":
            return False, "Only PENDING missions can be modified.", p
        if assigned_robot:
            p.assigned_robot = assigned_robot
        if target_coordinates and len(target_coordinates) == 2:
            p.target_coordinates = target_coordinates
        scoring = score_robots_for_task(
            sim.robots,
            sim.known_grid,
            (p.target_coordinates[0], p.target_coordinates[1]),
            p.mission_type,
            hazard_zones=sim.hazard_zones,
        )
        p.alternative_robot_options = scoring["eligible_robots"]
        match = next((e for e in scoring["eligible_robots"] if e["robot_id"] == p.assigned_robot), None)
        if match:
            p.estimated_path_length = match["estimated_path_length"]
            p.battery_cost_estimate = match["estimated_battery_cost"]
            p.risk_assessment = scoring["risk_level"]
            p.decision_note = f"Modified at T+{sim.tick_count}."
            return True, f"Mission {mission_id} updated.", p
        return False, f"Robot {p.assigned_robot} is not eligible for target {p.target_coordinates}.", p
