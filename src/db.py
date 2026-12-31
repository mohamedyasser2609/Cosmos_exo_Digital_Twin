"""Read-only, single-patient access to the Cosmos clinical database."""

import sqlite3
from contextlib import closing
from pathlib import Path
from time import monotonic

from pydantic import TypeAdapter, ValidationError

from src.contracts.schemas import (
    ClinicalAssessment,
    PatientID,
    PatientOverview,
    PatientProfile,
    PatientSummary,
    RehabilitationSession,
    TelemetryFrame,
)

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "exo_digital_twin.db"
_ID = TypeAdapter(PatientID)


class ReadLimit(Exception):
    """An unpaged result exceeded the API budget."""


class PatientNotFound(ValueError):
    """The identifier is absent or outside the configured cohort."""


class CheckpointUnavailable(ValueError):
    """No unique recorded visit for the selected stage."""


def validate_single_patient_id(patient_id: object) -> str:
    try:
        return _ID.validate_python(patient_id)
    except ValidationError as exc:
        raise ValueError("Invalid single patient_id. Expected one exact patient ID") from exc


class PatientIsolatedRepository:
    """Only the selector can list records. Each detailed read uses one SQLite snapshot."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH, *, include_phase2_stroke: bool = False,
                 row_limit: int | None = None):
        self.row_limit = row_limit
        self.db_path = Path(db_path)
        if include_phase2_stroke is True:
            self._profiles = "patient_profiles"
            self._assessments = "clinical_assessments"
            self._sessions = "rehabilitation_sessions"
        else:
            self._profiles = "v_sci_patients"
            self._assessments = "v_sci_assessments"
            self._sessions = "v_sci_sessions"

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path.resolve().as_uri() + "?mode=ro", uri=True, timeout=3.0)
        deadline = monotonic() + 4
        conn.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
        conn.row_factory = sqlite3.Row
        return conn

    def check_ready(self) -> None:
        with closing(self._connect()) as conn:
            for table in (self._profiles, self._sessions, self._assessments, "gait_measurements",
                          "doctor_reports", "exoskeleton_telemetry"):
                conn.execute(f"SELECT patient_id FROM {table} LIMIT 1").fetchone()

    def _bounded(self, rows):
        for index, row in enumerate(rows):
            if self.row_limit is not None and index >= self.row_limit:
                raise ReadLimit()
            yield row

    def list_patients(self, allowed: frozenset[str] | None = None, *,
                      limit: int = -1, offset: int = 0) -> list[PatientSummary]:
        """Return only the existing dashboard selector columns."""
        with closing(self._connect()) as conn:
            ids = tuple(allowed or ())
            clause = "" if allowed is None else "AND patient_id IN (" + ",".join("?" for _ in ids) + ")"
            rows = conn.execute(f"""
                SELECT patient_id, condition, age, sex, injury_level, ais_grade,
                       source_dataset, provenance
                FROM {self._profiles}
                WHERE condition IN ('sci', 'stroke')
                {clause}
                ORDER BY patient_id LIMIT ? OFFSET ?
            """, (*ids, limit, offset))
            return [PatientSummary.model_validate(dict(row)) for row in self._bounded(rows)]

    def _profile(self, conn: sqlite3.Connection, pid: str) -> PatientProfile:
        row = conn.execute(
            f"SELECT * FROM {self._profiles} WHERE patient_id = ? AND condition IN ('sci', 'stroke')",
            (pid,),
        ).fetchone()
        if row is None:
            raise PatientNotFound("Patient not found in the active cohort")
        return PatientProfile.model_validate(dict(row))

    def get_patient(self, patient_id: str) -> PatientProfile:
        pid = validate_single_patient_id(patient_id)
        with closing(self._connect()) as conn:
            return self._profile(conn, pid)

    def _history(self, conn: sqlite3.Connection, pid: str, table: str, order: str,
                 limit: int = -1, offset: int = 0) -> list[dict]:
        # Table and sort expressions are internal constants. IDs are always bound values.
        cursor = conn.execute(f"SELECT * FROM {table} WHERE patient_id = ? ORDER BY {order} LIMIT ? OFFSET ?",
                              (pid, limit, offset))
        return [dict(row) for row in self._bounded(cursor)]

    def get_assessments(self, patient_id: str, *, limit: int = -1, offset: int = 0) -> list[ClinicalAssessment]:
        pid = validate_single_patient_id(patient_id)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            self._profile(conn, pid)
            rows = self._history(conn, pid, self._assessments, "session_number, assessment_id", limit, offset)
            return [ClinicalAssessment.model_validate(row) for row in rows]

    def get_sessions(self, patient_id: str, *, limit: int = -1, offset: int = 0) -> list[RehabilitationSession]:
        pid = validate_single_patient_id(patient_id)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            self._profile(conn, pid)
            rows = self._history(conn, pid, self._sessions, "session_number, session_id", limit, offset)
            return [RehabilitationSession.model_validate(row) for row in rows]

    def get_session_telemetry(self, patient_id: str, session_id: str) -> list[TelemetryFrame]:
        pid = validate_single_patient_id(patient_id)
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("Expected one session ID")
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            self._profile(conn, pid)
            rows = conn.execute(f"""
                SELECT t.* FROM exoskeleton_telemetry AS t
                JOIN {self._sessions} AS s
                  ON t.patient_id = s.patient_id AND t.session_id = s.session_id
                WHERE t.patient_id = ? AND t.session_id = ?
                ORDER BY t.timestamp_sec, t.telemetry_id
            """, (pid, session_id))
            return [TelemetryFrame.model_validate(dict(row)) for row in self._bounded(rows)]

    def get_overview(self, patient_id: str) -> PatientOverview:
        pid = validate_single_patient_id(patient_id)
        with closing(self._connect()) as conn:
            conn.execute("BEGIN")
            profile = self._profile(conn, pid)
            # The safety panel uses the last gait row. IDs are not chronological.
            gait = conn.execute(f"""
                SELECT g.* FROM gait_measurements AS g
                LEFT JOIN {self._sessions} AS s
                  ON g.patient_id = s.patient_id AND g.session_id = s.session_id
                WHERE g.patient_id = ?
                ORDER BY s.session_number, g.rowid
            """, (pid,))
            return PatientOverview(
                patient_id=pid,
                profile=profile,
                assessments=self._history(conn, pid, self._assessments, "session_number, assessment_id"),
                sessions=self._history(conn, pid, self._sessions, "session_number, session_id"),
                gait_measurements=[dict(row) for row in self._bounded(gait)],
                patient_telemetry=self._history(
                    conn, pid, "exoskeleton_telemetry", "session_id, timestamp_sec, telemetry_id"
                ),
                doctor_reports=self._history(conn, pid, "doctor_reports", "created_at DESC, report_id"),
            )

    def get_history_through(self, patient_id: str, stage: str | None) -> PatientOverview:
        """Select a clinical checkpoint by its recorded visit, including only linked history."""
        history = self.get_overview(patient_id)
        if stage is None:
            return history
        stage = stage.strip().lower()
        visits = [a.session_number for a in history.assessments if a.assessment_stage == stage]
        if len(visits) != 1 or visits[0] is None:
            raise CheckpointUnavailable("Expected one recorded assessment stage")
        cutoff = visits[0]
        sessions = [s for s in history.sessions if s.session_number <= cutoff]
        owned = {s.session_id for s in sessions}
        return PatientOverview(
            patient_id=history.patient_id,
            profile=history.profile,
            assessments=[a for a in history.assessments
                         if a.session_number is not None and a.session_number <= cutoff],
            sessions=sessions,
            gait_measurements=[g for g in history.gait_measurements if g.session_id in owned],
            patient_telemetry=[t for t in history.patient_telemetry if t.session_id in owned],
            # Reports can be written retrospectively, even for an earlier session.
            doctor_reports=(),
        )
