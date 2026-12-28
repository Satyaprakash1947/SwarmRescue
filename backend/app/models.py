"""Pydantic schemas for SwarmRescue Phase 1 telemetry and Gemini incident analysis."""

from typing import Literal
from pydantic import BaseModel, Field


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
    """Structured schema enforced on Gemini's JSON response."""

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
