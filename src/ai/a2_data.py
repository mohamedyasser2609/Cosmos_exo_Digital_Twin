"""SCI-only, patient-isolated, read-only access to the active SCI data views.

A2 must not execute against Stroke profiles. Shared Stroke source data may
exist in the repository, but it is outside A2 forecasting and calibration.
"""

from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROOT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"
SNAPSHOT_DB_PATH = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "exo_digital_twin.db"
)
DEFAULT_DB_PATH = (
    ROOT_DB_PATH
    if ROOT_DB_PATH.is_file() and ROOT_DB_PATH.stat().st_size > 0
    else SNAPSHOT_DB_PATH
    if SNAPSHOT_DB_PATH.is_file() and SNAPSHOT_DB_PATH.stat().st_size > 0
    else ROOT_DB_PATH
)

PROVENANCE_VALUES = frozenset(
    {"measured", "calculated", "simulated", "published_aggregate"}
)
ASSESSMENT_STAGES = frozenset({"baseline", "interim", "followup", "single_visit"})
ASSESSMENT_VALUE_FIELDS = (
    "mas_score",
    "lems",
    "scim_iii",
    "wisci_ii",
    "sensory_score",
    "walk_10m_speed_ms",
    "walk_6m_dist_m",
    "tug_sec",
)

REQUIRED_VIEW_COLUMNS = {
    "v_sci_patients": {"patient_id", "source_dataset", "provenance"},
    "v_sci_assessments": {
        "patient_id",
        "assessment_id",
        "assessment_stage",
        "source_dataset",
        "provenance",
    },
    "v_sci_sessions": {
        "patient_id",
        "session_id",
        "source_dataset",
        "provenance",
    },
}
PATIENT_SCOPED_VIEWS = tuple(REQUIRED_VIEW_COLUMNS)
RECORD_ID_FIELDS = {
    "assessments": "assessment_id",
    "sessions": "session_id",
}


class A2DataError(RuntimeError):
    """Base error for A2 data loading failures."""


class DatabaseNotFoundError(A2DataError):
    """Raised when the configured SQLite database does not exist."""


class DatabaseReadError(A2DataError):
    """Raised when the SQLite database cannot be read."""


class MissingViewsError(A2DataError):
    """Raised when one or more required SCI views are absent."""


class InvalidViewSchemaError(A2DataError):
    """Raised when a required SCI view lacks columns expected by the schema."""


class UnknownPatientError(A2DataError):
    """Raised when a patient ID is not present in the SCI patient view."""


class NonUniquePatientError(A2DataError):
    """Raised when the SCI patient view returns multiple profiles for one ID."""


class PatientIsolationError(A2DataError):
    """Raised if a patient-scoped query unexpectedly returns another patient."""


@dataclass(frozen=True)
class DataQualityFlag:
    """A non-mutating data-quality observation attached to a patient load."""

    entity: str
    record_id: Any | None
    code: str
    field: str | None
    message: str


@dataclass(frozen=True)
class PatientData:
    """Rows for one patient, preserving database values and their provenance."""

    profile: dict[str, Any]
    assessments: tuple[dict[str, Any], ...]
    sessions: tuple[dict[str, Any], ...]
    quality_flags: tuple[DataQualityFlag, ...]


class A2DataLoader:
    """Load one SCI patient's profile, assessments, and sessions without writes."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)

    def _connect(self) -> sqlite3.Connection:
        if not self.db_path.is_file():
            raise DatabaseNotFoundError(
                f"SQLite database does not exist: {self.db_path}"
            )

        database_uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        try:
            connection = sqlite3.connect(database_uri, uri=True)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA query_only = ON")
        except sqlite3.Error as exc:
            raise DatabaseReadError(
                f"Unable to open SQLite database read-only: {self.db_path}: {exc}"
            ) from exc
        return connection

    def _validate_views(self, connection: sqlite3.Connection) -> None:
        rows = connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'view'"
        ).fetchall()
        existing_views = {row["name"] for row in rows}
        missing_views = sorted(set(PATIENT_SCOPED_VIEWS) - existing_views)
        if missing_views:
            raise MissingViewsError(
                "Required SQLite view(s) are missing: " + ", ".join(missing_views)
            )

        for view_name, required_columns in REQUIRED_VIEW_COLUMNS.items():
            columns = {
                row["name"]
                for row in connection.execute(f"PRAGMA table_info({view_name})")
            }
            missing_columns = sorted(required_columns - columns)
            if missing_columns:
                raise InvalidViewSchemaError(
                    f"View {view_name} is missing required column(s): "
                    + ", ".join(missing_columns)
                )

    @staticmethod
    def _fetch_patient_rows(
        connection: sqlite3.Connection, view_name: str, patient_id: str
    ) -> list[dict[str, Any]]:
        rows = connection.execute(
            f"SELECT * FROM {view_name} WHERE patient_id = ?",
            (patient_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _append_common_flags(
        flags: list[DataQualityFlag],
        *,
        entity: str,
        record: dict[str, Any],
        record_id: Any | None,
    ) -> None:
        source_dataset = record.get("source_dataset")
        if source_dataset is None or (
            isinstance(source_dataset, str) and not source_dataset.strip()
        ):
            flags.append(
                DataQualityFlag(
                    entity=entity,
                    record_id=record_id,
                    code="missing_source_dataset",
                    field="source_dataset",
                    message="Source dataset provenance is missing.",
                )
            )

        provenance = record.get("provenance")
        if provenance is None or (
            isinstance(provenance, str) and not provenance.strip()
        ):
            flags.append(
                DataQualityFlag(
                    entity=entity,
                    record_id=record_id,
                    code="missing_provenance",
                    field="provenance",
                    message="Record provenance is missing.",
                )
            )
        elif provenance not in PROVENANCE_VALUES:
            flags.append(
                DataQualityFlag(
                    entity=entity,
                    record_id=record_id,
                    code="invalid_provenance",
                    field="provenance",
                    message=f"Unrecognized provenance value: {provenance!r}.",
                )
            )

    @staticmethod
    def _append_duplicate_id_flags(
        flags: list[DataQualityFlag],
        *,
        entity: str,
        records: tuple[dict[str, Any], ...],
        id_field: str,
    ) -> None:
        counts = Counter(
            record[id_field]
            for record in records
            if record.get(id_field) is not None and record[id_field] != ""
        )
        for record in records:
            record_id = record.get(id_field)
            if record_id is None or record_id == "":
                flags.append(
                    DataQualityFlag(
                        entity=entity,
                        record_id=None,
                        code="missing_record_id",
                        field=id_field,
                        message=f"{id_field} is missing.",
                    )
                )
            elif counts[record_id] > 1:
                flags.append(
                    DataQualityFlag(
                        entity=entity,
                        record_id=record_id,
                        code="duplicate_record_id",
                        field=id_field,
                        message=f"Multiple {entity} rows have this {id_field}.",
                    )
                )

    @classmethod
    def _collect_quality_flags(
        cls,
        profile: dict[str, Any],
        assessments: tuple[dict[str, Any], ...],
        sessions: tuple[dict[str, Any], ...],
    ) -> tuple[DataQualityFlag, ...]:
        flags: list[DataQualityFlag] = []
        cls._append_common_flags(
            flags,
            entity="profile",
            record=profile,
            record_id=profile.get("patient_id"),
        )

        for assessment in assessments:
            assessment_id = assessment.get("assessment_id")
            cls._append_common_flags(
                flags,
                entity="assessment",
                record=assessment,
                record_id=assessment_id,
            )
            stage = assessment.get("assessment_stage")
            if stage is None or (isinstance(stage, str) and not stage.strip()):
                flags.append(
                    DataQualityFlag(
                        entity="assessment",
                        record_id=assessment_id,
                        code="missing_assessment_stage",
                        field="assessment_stage",
                        message="Assessment stage is missing.",
                    )
                )
            elif stage not in ASSESSMENT_STAGES:
                flags.append(
                    DataQualityFlag(
                        entity="assessment",
                        record_id=assessment_id,
                        code="invalid_assessment_stage",
                        field="assessment_stage",
                        message=f"Unrecognized assessment stage: {stage!r}.",
                    )
                )

            for field in ASSESSMENT_VALUE_FIELDS:
                if field in assessment and assessment[field] is None:
                    flags.append(
                        DataQualityFlag(
                            entity="assessment",
                            record_id=assessment_id,
                            code="missing_assessment_value",
                            field=field,
                            message=f"Assessment value for {field} is missing.",
                        )
                    )

            if assessment.get("walk_10m_speed_ms") == 0:
                flags.append(
                    DataQualityFlag(
                        entity="assessment",
                        record_id=assessment_id,
                        code="zero_walk_10m_speed_review",
                        field="walk_10m_speed_ms",
                        message=(
                            "Recorded zero retained unchanged; its sentinel or "
                            "clinical meaning is not inferred."
                        ),
                    )
                )

        for session in sessions:
            cls._append_common_flags(
                flags,
                entity="session",
                record=session,
                record_id=session.get("session_id"),
            )

        cls._append_duplicate_id_flags(
            flags,
            entity="assessment",
            records=assessments,
            id_field=RECORD_ID_FIELDS["assessments"],
        )
        cls._append_duplicate_id_flags(
            flags,
            entity="session",
            records=sessions,
            id_field=RECORD_ID_FIELDS["sessions"],
        )
        return tuple(flags)

    def load_patient(self, patient_id: str) -> PatientData:
        """Return one patient's rows, with quality flags and no value changes."""
        if not isinstance(patient_id, str):
            raise TypeError("patient_id must be a string")
        if not patient_id or not patient_id.strip():
            raise ValueError("patient_id must not be empty")

        connection = self._connect()
        try:
            self._validate_views(connection)
            profiles = self._fetch_patient_rows(
                connection, "v_sci_patients", patient_id
            )
            if not profiles:
                raise UnknownPatientError(
                    f"Patient ID {patient_id!r} is not present in v_sci_patients."
                )
            if len(profiles) != 1:
                raise NonUniquePatientError(
                    f"Expected one profile for patient ID {patient_id!r}; "
                    f"found {len(profiles)}."
                )

            profile = profiles[0]
            assessments = tuple(
                self._fetch_patient_rows(
                    connection, "v_sci_assessments", patient_id
                )
            )
            sessions = tuple(
                self._fetch_patient_rows(connection, "v_sci_sessions", patient_id)
            )
            for entity, records in (
                ("profile", (profile,)),
                ("assessment", assessments),
                ("session", sessions),
            ):
                if any(record.get("patient_id") != patient_id for record in records):
                    raise PatientIsolationError(
                        f"Patient-scoped {entity} query returned a different patient."
                    )
        except sqlite3.Error as exc:
            raise DatabaseReadError(
                f"Unable to read patient data from {self.db_path}: {exc}"
            ) from exc
        finally:
            connection.close()

        quality_flags = self._collect_quality_flags(profile, assessments, sessions)
        return PatientData(
            profile=profile,
            assessments=assessments,
            sessions=sessions,
            quality_flags=quality_flags,
        )

    def list_measured_sci_patient_ids(self) -> tuple[str, ...]:
        """List measured IDs from the SCI view for fold-local cohort loading."""
        connection = self._connect()
        try:
            self._validate_views(connection)
            rows = connection.execute(
                "SELECT patient_id FROM v_sci_patients "
                "WHERE provenance = ? ORDER BY patient_id",
                ("measured",),
            ).fetchall()
        except sqlite3.Error as exc:
            raise DatabaseReadError(
                f"Unable to enumerate measured SCI patients from {self.db_path}: {exc}"
            ) from exc
        finally:
            connection.close()

        patient_ids = tuple(row["patient_id"] for row in rows)
        if any(
            not isinstance(patient_id, str) or not patient_id.strip()
            for patient_id in patient_ids
        ):
            raise PatientIsolationError(
                "Measured SCI view contains an invalid patient identifier."
            )
        if len(set(patient_ids)) != len(patient_ids):
            raise NonUniquePatientError(
                "Measured SCI view contains duplicate patient identifiers."
            )
        return patient_ids

