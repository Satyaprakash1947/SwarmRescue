"""Firestore persistence for SwarmRescue with explicit LOCAL_FALLBACK when ADC/Firestore is unavailable."""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid

try:
    from google.cloud import firestore
except ImportError:  # pragma: no cover
    firestore = None  # type: ignore[assignment]


class MissionPersistence:
    """Persists meaningful mission events, proposals, decisions, Gemini analyses, and periodic snapshots.

    Uses official google-cloud-firestore with Application Default Credentials on project
    gen-lang-client-0051684219, falling back cleanly to a local JSON store labeled LOCAL_FALLBACK
    when ADC or Firestore is not configured/reachable.
    """

    def __init__(self, project_id: str = "gen-lang-client-0051684219", local_dir: Path | None = None) -> None:
        self.project_id = project_id
        self.mode: str = "LOCAL_FALLBACK"
        self.status_detail: str = "Uninitialized"
        self._db: Any = None
        self._local_dir = local_dir or (Path(__file__).resolve().parent.parent / "local_fallback_store")
        self._local_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: dict[str, dict[str, Any]] = {}
        self._init_firestore()

    def _init_firestore(self) -> None:
        if firestore is None:
            self.mode = "LOCAL_FALLBACK"
            self.status_detail = "google-cloud-firestore SDK not installed; using LOCAL_FALLBACK."
            return
        try:
            client = firestore.Client(project=self.project_id)
            # Lightweight probe with short timeout to verify ADC + Firestore database existence
            list(client.collections(timeout=3.0))
            self._db = client
            self.mode = "FIRESTORE"
            self.status_detail = f"Connected to Cloud Firestore ({self.project_id})."
        except Exception as exc:
            self._db = None
            self.mode = "LOCAL_FALLBACK"
            self.status_detail = f"Firestore unavailable ({type(exc).__name__}); using explicit LOCAL_FALLBACK."

    def new_session_id(self) -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        return f"sess-{stamp}-{uuid.uuid4().hex[:6]}"

    def status(self) -> dict[str, Any]:
        return {
            "storage_mode": self.mode,
            "project_id": self.project_id,
            "detail": self.status_detail,
        }

    def _write_local(self, session_id: str, collection: str, payload: dict[str, Any]) -> None:
        sess = self._memory_cache.setdefault(
            session_id,
            {
                "session_id": session_id,
                "storage_mode": "LOCAL_FALLBACK",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "records": {},
            },
        )
        bucket = sess["records"].setdefault(collection, [])
        bucket.append(payload)
        if len(bucket) > 100:
            sess["records"][collection] = bucket[-100:]
        target = self._local_dir / f"{session_id}.json"
        try:
            target.write_text(json.dumps(sess, indent=2), encoding="utf-8")
        except OSError:
            pass

    def persist_record(self, session_id: str, collection: str, doc_id: str, data: dict[str, Any]) -> str:
        """Persist a structured document under swarmrescue_sessions/{session_id}/{collection}/{doc_id}."""
        envelope = {
            **data,
            "session_id": session_id,
            "persisted_at": datetime.now(timezone.utc).isoformat(),
            "storage_mode": self.mode,
        }
        if self.mode == "FIRESTORE" and self._db is not None:
            try:
                (
                    self._db.collection("swarmrescue_sessions")
                    .document(session_id)
                    .collection(collection)
                    .document(doc_id)
                    .set(envelope, merge=True, timeout=4.0)
                )
                return "FIRESTORE"
            except Exception as exc:
                # Degrade gracefully to local fallback without crashing mission operations
                self.mode = "LOCAL_FALLBACK"
                self.status_detail = f"Firestore write failed ({type(exc).__name__}); switched to LOCAL_FALLBACK."

        self._write_local(session_id, collection, {"doc_id": doc_id, **envelope})
        return "LOCAL_FALLBACK"

    def save_session_meta(self, session_id: str, scenario_id: str, scenario_name: str) -> str:
        return self.persist_record(
            session_id,
            "meta",
            "session_info",
            {"scenario_id": scenario_id, "scenario_name": scenario_name},
        )

    def save_evidence(self, session_id: str, observation: dict[str, Any]) -> str:
        return self.persist_record(
            session_id,
            "evidence_reports",
            observation.get("report_id", uuid.uuid4().hex[:8]),
            observation,
        )

    def save_proposal(self, session_id: str, proposal: dict[str, Any]) -> str:
        return self.persist_record(
            session_id,
            "mission_proposals",
            proposal.get("mission_id", uuid.uuid4().hex[:8]),
            proposal,
        )

    def save_human_decision(self, session_id: str, mission_id: str, action: str, note: str) -> str:
        return self.persist_record(
            session_id,
            "human_decisions",
            f"{mission_id}-{action}-{uuid.uuid4().hex[:4]}",
            {"mission_id": mission_id, "action": action, "note": note},
        )

    def save_gemini_analysis(self, session_id: str, kind: str, payload: dict[str, Any]) -> str:
        return self.persist_record(
            session_id,
            "gemini_analyses",
            f"{kind}-{uuid.uuid4().hex[:6]}",
            {"analysis_kind": kind, **payload},
        )

    def save_periodic_snapshot(self, session_id: str, tick: int, summary: dict[str, Any]) -> str:
        return self.persist_record(
            session_id,
            "analytics_snapshots",
            f"tick-{tick:04d}",
            summary,
        )

    def get_session_summary(self, session_id: str) -> dict[str, Any]:
        if session_id in self._memory_cache:
            data = self._memory_cache[session_id]
            return {
                "session_id": session_id,
                "storage_mode": self.mode,
                "collections": {k: len(v) for k, v in data.get("records", {}).items()},
            }
        return {"session_id": session_id, "storage_mode": self.mode, "collections": {}}
