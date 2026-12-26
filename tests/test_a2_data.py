from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.ai.a2_data import (
    A2DataLoader,
    DatabaseNotFoundError,
    MissingViewsError,
    UnknownPatientError,
)


@pytest.fixture
def patient_database(tmp_path: Path) -> Path:
    db_path = tmp_path / "synthetic_patients.sqlite"
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        CREATE TABLE patient_profiles (
            patient_id TEXT,
            condition TEXT,
            source_dataset TEXT,
            provenance TEXT
        );
        CREATE TABLE clinical_assessments (
            assessment_id TEXT,
            patient_id TEXT,
            assessment_stage TEXT,
            lems REAL,
            scim_iii REAL,
            walk_10m_speed_ms REAL,
            walk_6m_dist_m REAL,
            source_dataset TEXT,
            provenance TEXT
        );
        CREATE TABLE rehabilitation_sessions (
            session_id TEXT,
            patient_id TEXT,
            session_number INTEGER,
            source_dataset TEXT,
            provenance TEXT
        );
        INSERT INTO patient_profiles VALUES
            ('SYNTH_A', 'sci', 'synthetic_test_fixture', 'simulated'),
            ('SYNTH_B', 'sci', 'synthetic_test_fixture', 'simulated'),
            ('SYNTH_STROKE', 'stroke', 'synthetic_test_fixture', 'simulated');
        INSERT INTO clinical_assessments VALUES
            ('A-1', 'SYNTH_A', NULL, 18, NULL, 0, NULL,
                '', 'unrecognized'),
            ('A-1', 'SYNTH_A', 'not-a-stage', 22, 40, 0.45, 80,
                'synthetic_test_fixture', 'simulated'),
            ('A-1', 'SYNTH_B', 'baseline', 12, 30, 0.2, 20,
                'synthetic_test_fixture', 'simulated'),
            ('A-S', 'SYNTH_STROKE', 'baseline', 1, 2, 0.1, 10,
                'synthetic_test_fixture', 'simulated');
        INSERT INTO rehabilitation_sessions VALUES
            ('S-1', 'SYNTH_A', 1, 'synthetic_test_fixture', 'simulated'),
            ('S-1', 'SYNTH_A', 2, 'synthetic_test_fixture', 'simulated'),
            ('S-1', 'SYNTH_B', 1, 'synthetic_test_fixture', 'simulated');

        CREATE VIEW v_sci_patients AS
            SELECT * FROM patient_profiles WHERE condition = 'sci';
        CREATE VIEW v_sci_assessments AS
            SELECT ca.* FROM clinical_assessments ca
            JOIN patient_profiles pp ON ca.patient_id = pp.patient_id
            WHERE pp.condition = 'sci';
        CREATE VIEW v_sci_sessions AS
            SELECT rs.* FROM rehabilitation_sessions rs
            JOIN patient_profiles pp ON rs.patient_id = pp.patient_id
            WHERE pp.condition = 'sci';
        """
    )
    connection.commit()
    connection.close()
    return db_path


def test_loader_returns_only_requested_patient_and_preserves_provenance(
    patient_database: Path,
) -> None:
    result = A2DataLoader(patient_database).load_patient("SYNTH_A")

    assert result.profile["patient_id"] == "SYNTH_A"
    assert result.profile["provenance"] == "simulated"
    assert {row["patient_id"] for row in result.assessments} == {"SYNTH_A"}
    assert {row["patient_id"] for row in result.sessions} == {"SYNTH_A"}
    original = next(
        row for row in result.assessments if row["provenance"] == "unrecognized"
    )
    assert original["walk_10m_speed_ms"] == 0


def test_all_patient_queries_are_read_only(patient_database: Path) -> None:
    loader = A2DataLoader(patient_database)
    connection = loader._connect()
    try:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute(
                "UPDATE patient_profiles SET provenance = 'measured' "
                "WHERE patient_id = 'SYNTH_A'"
            )
    finally:
        connection.close()

    assert loader.load_patient("SYNTH_A").profile["provenance"] == "simulated"


def test_missing_database_raises_clear_error_without_creating_file(
    tmp_path: Path,
) -> None:
    missing_path = tmp_path / "missing.sqlite"

    with pytest.raises(DatabaseNotFoundError, match="does not exist"):
        A2DataLoader(missing_path).load_patient("SYNTH_A")

    assert not missing_path.exists()


def test_missing_required_views_raise_clear_error(tmp_path: Path) -> None:
    db_path = tmp_path / "without_views.sqlite"
    sqlite3.connect(db_path).close()

    with pytest.raises(MissingViewsError, match="v_sci_patients"):
        A2DataLoader(db_path).load_patient("SYNTH_A")


def test_unknown_patient_id_is_rejected(patient_database: Path) -> None:
    with pytest.raises(UnknownPatientError, match="not present"):
        A2DataLoader(patient_database).load_patient("SYNTH_UNKNOWN")


def test_quality_flags_report_missing_invalid_and_zero_values_without_changes(
    patient_database: Path,
) -> None:
    result = A2DataLoader(patient_database).load_patient("SYNTH_A")
    flags = {(flag.code, flag.field) for flag in result.quality_flags}

    assert ("missing_assessment_stage", "assessment_stage") in flags
    assert ("invalid_assessment_stage", "assessment_stage") in flags
    assert ("missing_source_dataset", "source_dataset") in flags
    assert ("invalid_provenance", "provenance") in flags
    assert ("missing_assessment_value", "scim_iii") in flags
    assert ("zero_walk_10m_speed_review", "walk_10m_speed_ms") in flags
    original = next(
        row for row in result.assessments if row["provenance"] == "unrecognized"
    )
    assert original["assessment_stage"] is None
    assert original["walk_10m_speed_ms"] == 0


def test_duplicate_ids_are_flagged_only_within_requested_patient(
    patient_database: Path,
) -> None:
    result = A2DataLoader(patient_database).load_patient("SYNTH_A")
    duplicate_flags = [
        flag
        for flag in result.quality_flags
        if flag.entity == "assessment" and flag.code == "duplicate_record_id"
    ]
    duplicate_session_flags = [
        flag
        for flag in result.quality_flags
        if flag.entity == "session" and flag.code == "duplicate_record_id"
    ]

    assert [flag.record_id for flag in duplicate_flags] == ["A-1", "A-1"]
    assert [flag.record_id for flag in duplicate_session_flags] == ["S-1", "S-1"]
    other_patient = A2DataLoader(patient_database).load_patient("SYNTH_B")
    assert not any(
        flag.code == "duplicate_record_id" for flag in other_patient.quality_flags
    )


def test_empty_patient_id_is_rejected(patient_database: Path) -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        A2DataLoader(patient_database).load_patient(" ")


def test_measured_cohort_id_enumeration_excludes_simulated_records(
    patient_database: Path,
) -> None:
    with sqlite3.connect(patient_database) as connection:
        connection.execute(
            "INSERT INTO patient_profiles VALUES "
            "('MEASURED_C', 'sci', 'test_source', 'measured')"
        )

    assert A2DataLoader(patient_database).list_measured_sci_patient_ids() == (
        "MEASURED_C",
    )
