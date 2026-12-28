"""Evidence observation registry and strict ID validation for Gemini reasoning."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class EvidenceObservation:
    report_id: str
    robot_id: str
    timestamp_utc: str
    tick: int
    coordinates: list[int]
    observation_type: str
    confidence: float
    sensor_source: str
    summary: str
    raw_data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "robot_id": self.robot_id,
            "timestamp_utc": self.timestamp_utc,
            "tick": self.tick,
            "coordinates": self.coordinates,
            "observation_type": self.observation_type,
            "confidence": self.confidence,
            "sensor_source": self.sensor_source,
            "summary": self.summary,
            "raw_data": self.raw_data,
        }


class EvidenceRegistry:
    """Stores timestamped sensor observations and validates Gemini evidence citations."""

    def __init__(self) -> None:
        self._observations: list[EvidenceObservation] = []
        self._by_id: dict[str, EvidenceObservation] = {}
        self._counter = 0
        self.total_cited = 0
        self.valid_cited = 0
        self.rejected_ids: list[str] = []

    def reset(self) -> None:
        self._observations.clear()
        self._by_id.clear()
        self._counter = 0
        self.total_cited = 0
        self.valid_cited = 0
        self.rejected_ids.clear()

    def record(
        self,
        robot_id: str,
        tick: int,
        coordinates: list[int],
        observation_type: str,
        confidence: float,
        sensor_source: str,
        summary: str,
        raw_data: dict[str, Any] | None = None,
    ) -> EvidenceObservation:
        self._counter += 1
        report_id = f"OBS-{self._counter:04d}"
        obs = EvidenceObservation(
            report_id=report_id,
            robot_id=robot_id,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            tick=tick,
            coordinates=coordinates,
            observation_type=observation_type,
            confidence=round(max(0.0, min(1.0, confidence)), 2),
            sensor_source=sensor_source,
            summary=summary,
            raw_data=raw_data or {},
        )
        self._observations.append(obs)
        self._by_id[report_id] = obs
        if len(self._observations) > 200:
            oldest = self._observations.pop(0)
            self._by_id.pop(oldest.report_id, None)
        return obs

    def list_observations(
        self, robot_id: str | None = None, observation_type: str | None = None
    ) -> list[dict[str, Any]]:
        items = self._observations
        if robot_id:
            items = [o for o in items if o.robot_id == robot_id]
        if observation_type:
            items = [o for o in items if o.observation_type == observation_type]
        return [o.to_dict() for o in reversed(items)]

    def get(self, report_id: str) -> EvidenceObservation | None:
        return self._by_id.get(report_id)

    def validate_ids(self, candidate_ids: list[str]) -> tuple[list[str], list[str]]:
        """Validate evidence IDs against actual recorded observations.

        Returns (valid_ids, invalid_ids) and updates validation metrics.
        """
        valid: list[str] = []
        invalid: list[str] = []
        for cid in candidate_ids:
            self.total_cited += 1
            if cid in self._by_id:
                if cid not in valid:
                    valid.append(cid)
                self.valid_cited += 1
            else:
                if cid not in invalid:
                    invalid.append(cid)
                self.rejected_ids.append(cid)
        return valid, invalid

    def validation_rate(self) -> float:
        if self.total_cited == 0:
            return 1.0
        return round(self.valid_cited / self.total_cited, 3)
