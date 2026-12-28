"""Synthetic 3-robot disaster telemetry generator (clearly labeled as simulation)."""

from datetime import datetime, timezone
from app.models import Position2D, RobotTelemetry, SensorReadings, SwarmTelemetryBatch


def generate_phase1_sample_telemetry() -> SwarmTelemetryBatch:
    """Return a deterministic synthetic telemetry snapshot from three rescue robots."""
    now = datetime.now(timezone.utc).isoformat()
    return SwarmTelemetryBatch(
        simulation_label="SYNTHETIC_SIMULATION",
        incident_id="INC-HYD-2026-001",
        sector="Collapsed Industrial Wing B (Synthetic)",
        robots=[
            RobotTelemetry(
                robot_id="SR-01",
                role="SCOUT",
                status="ACTIVE",
                position=Position2D(x=14.2, y=8.7),
                battery_pct=74.5,
                sensors=SensorReadings(
                    thermal_c=37.1,
                    gas_ppm=145.0,
                    lidar_min_m=0.85,
                    imu_tilt_deg=11.4,
                    acoustic_db=68.5,
                ),
                current_task="Thermal & acoustic sweep near rubble pocket North-2",
                timestamp_utc=now,
            ),
            RobotTelemetry(
                robot_id="SR-02",
                role="MEDIC_EXTRACTOR",
                status="DEGRADED",
                position=Position2D(x=9.5, y=4.1),
                battery_pct=28.0,
                sensors=SensorReadings(
                    thermal_c=29.4,
                    gas_ppm=310.0,
                    lidar_min_m=0.45,
                    imu_tilt_deg=24.8,
                    acoustic_db=52.0,
                ),
                current_task="Holding position; high gas and chassis tilt detected",
                timestamp_utc=now,
            ),
            RobotTelemetry(
                robot_id="SR-03",
                role="COMMS_RELAY",
                status="ACTIVE",
                position=Position2D(x=5.0, y=5.0),
                battery_pct=88.0,
                sensors=SensorReadings(
                    thermal_c=25.2,
                    gas_ppm=40.0,
                    lidar_min_m=2.30,
                    imu_tilt_deg=2.1,
                    acoustic_db=44.0,
                ),
                current_task="Maintaining mesh link between base station and SR-01/SR-02",
                timestamp_utc=now,
            ),
        ],
    )
