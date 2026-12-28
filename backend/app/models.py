"""Pydantic schemas for SwarmRescue Phase 1-5 telemetry, Gemini intelligence, and approvals."""

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


class Position2D(BaseModel):
    x: float = Field(..., description="X coordinate in meters on the disaster grid")
    y: float = Field(..., description="Y coordinate in meters on the disaster grid")


class SensorReadings(BaseModel):
    thermal_c: float = Field(..., description="Ambient/target thermal reading in Celsius")
    gas_ppm: float = Field(..., ge=0, description="Hazardous gas concentration in ppm")
    lidar_min_m: float = Field(..., ge=0, description="Nearest obstacle distance in meters")
    imu_tilt_deg: float = Field(..., ge=0, description="Chassis tilt angle in degrees")
    acoustic_db: float = Field(0.0, ge=0, description="Acoustic signature in dB")


class RobotTelemetry(BaseModel):
    robot_id: str
    role: Literal["SCOUT", "MEDIC_EXTRACTOR", "COMMS_RELAY"]
    status: Literal["ACTIVE", "DEGRADED", "LOW_BATTERY", "OFFLINE"]
    position: Position2D
    battery_pct: float = Field(..., ge=0, le=100)
    sensors: SensorReadings
    current_task: str
    timestamp_utc: str


class SwarmTelemetryBatch(BaseModel):
    simulation_label: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    incident_id: str
    sector: str
    robots: list[RobotTelemetry] = Field(..., min_length=3, max_length=3)


class RobotAssessment(BaseModel):
    robot_id: str
    health_status: Literal["NOMINAL", "CAUTION", "CRITICAL"]
    recommended_action: str
    priority: Literal["LOW", "MEDIUM", "HIGH", "IMMEDIATE"]


class IncidentAnalysisSchema(BaseModel):
    """Structured schema enforced on Gemini's Phase 1 JSON response."""

    severity_level: Literal["LOW", "MODERATE", "HIGH", "CRITICAL"]
    incident_summary: str
    survivor_likelihood: Literal["UNLIKELY", "POSSIBLE", "PROBABLE", "CONFIRMED_SIGNAL"]
    hazards_detected: list[str]
    robot_assessments: list[RobotAssessment]
    recommended_swarm_orders: list[str]
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    uncertainty_notes: str


class IncidentAnalysisResponse(BaseModel):
    simulation_label: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    incident_id: str
    model_used: str
    analysis: IncidentAnalysisSchema


# --- Phase 4: Advanced Gemini Intelligence Schemas ---


class RecommendedObjective(BaseModel):
    objective: str
    target_robot: str
    target_x: int
    target_y: int
    mission_type: str = Field(
        description="One of ASSIST_SURVIVOR, EXPLORE_FRONTIER, VERIFY_SURVIVOR, RETURN_TO_BASE, REASSIGNMENT"
    )
    priority: str = Field(description="One of LOW, MEDIUM, HIGH, IMMEDIATE")
    supporting_evidence_ids: list[str]

    @field_validator("mission_type")
    @classmethod
    def _norm_mission_type(cls, v: str) -> str:
        allowed = {"ASSIST_SURVIVOR", "EXPLORE_FRONTIER", "VERIFY_SURVIVOR", "RETURN_TO_BASE", "REASSIGNMENT"}
        up = v.strip().upper()
        return up if up in allowed else "EXPLORE_FRONTIER"

    @field_validator("priority")
    @classmethod
    def _norm_priority(cls, v: str) -> str:
        allowed = {"LOW", "MEDIUM", "HIGH", "IMMEDIATE"}
        up = v.strip().upper()
        return up if up in allowed else "HIGH"


class AdvancedIntelligenceSchema(BaseModel):
    """Validated structured JSON response for Phase 4 Real-Time Incident Intelligence."""

    incident_summary: str
    situation_assessment: str
    priority_ranking: list[str]
    potential_survivor_locations: list[str]
    risk_assessment: str
    conflicting_sensor_observations: list[str]
    recommended_objectives: list[RecommendedObjective]
    alternative_strategies: list[str]
    missing_information: list[str]
    uncertainty_explanation: str
    gemini_uncertainty_score: float
    supporting_evidence_ids: list[str]

    @field_validator("gemini_uncertainty_score")
    @classmethod
    def _clamp_uncertainty(cls, v: float) -> float:
        return round(max(0.0, min(1.0, float(v))), 2)


class AdvancedIntelligenceResponse(BaseModel):
    simulation_label: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    model_used: str
    latency_ms: float
    cached: bool = False
    validated_evidence_ids: list[str]
    rejected_evidence_ids: list[str]
    intelligence: AdvancedIntelligenceSchema


class CommanderQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=600)


class CommanderQueryResponse(BaseModel):
    simulation_label: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    model_used: str
    latency_ms: float
    answer: str
    tools_called: list[str]
    validated_evidence_ids: list[str]
    proposed_mission: dict[str, Any] | None = None


class MultimodalMapRequest(BaseModel):
    image_base64: str = Field(..., description="Base64-encoded PNG of the discovered map canvas")


class MultimodalMapSchema(BaseModel):
    exploration_gaps: list[str]
    blocked_corridors: list[str]
    congested_areas: list[str]
    alternative_search_strategies: list[str]
    spatial_summary: str


class MultimodalMapResponse(BaseModel):
    simulation_label: Literal["SYNTHETIC_SIMULATION"] = "SYNTHETIC_SIMULATION"
    model_used: str
    latency_ms: float
    multimodal_available: bool = True
    validated_against_grid: list[str]
    analysis: MultimodalMapSchema


class MissionProposalCreate(BaseModel):
    mission_objective: str
    mission_type: Literal[
        "ASSIST_SURVIVOR",
        "EXPLORE_FRONTIER",
        "VERIFY_SURVIVOR",
        "RETURN_TO_BASE",
        "REASSIGNMENT",
    ]
    target_x: int
    target_y: int
    ai_explanation: str = ""
    supporting_evidence: list[str] = Field(default_factory=list)


class MissionModifyRequest(BaseModel):
    assigned_robot: str | None = None
    target_coordinates: list[int] | None = None
