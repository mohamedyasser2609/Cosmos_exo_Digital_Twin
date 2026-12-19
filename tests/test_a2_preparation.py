from __future__ import annotations

import sqlite3
from copy import deepcopy
from pathlib import Path

import pytest

from src.ai.a2_data import A2DataLoader, PatientData
from src.ai.a2_preparation import A2DataPreparer


@pytest.fixture
def synthetic_database(tmp_path: Path) -> Path:
    db_path = tmp_path / "synthetic_preparation.sqlite"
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
            assessment_date TEXT,
            session_number INTEGER,
            fma_le REAL,
            bbs REAL,
            mas_score REAL,
            fac INTEGER,
            lems REAL,
            scim_iii REAL,
            wisci_ii INTEGER,
            sensory_score REAL,
            walk_10m_speed_ms REAL,
            walk_6m_dist_m REAL,
            tug_sec REAL,
            source_dataset TEXT,
            provenance TEXT
        );
        CREATE TABLE rehabilitation_sessions (
            session_id TEXT,
            patient_id TEXT,
            session_number INTEGER,
            session_date TEXT,
            duration_min REAL,
            mean_speed_ms REAL,
            exo_assist_pct REAL,
            step_count INTEGER,
            source_dataset TEXT,
            provenance TEXT
        );
        INSERT INTO patient_profiles VALUES
            ('SYNTH_A', 'sci', 'synthetic_test_fixture', 'simulated'),
            ('SYNTH_B', 'sci', 'synthetic_test_fixture', 'simulated');

        INSERT INTO clinical_assessments VALUES
            ('A-1', 'SYNTH_A', 'baseline', '2025-01-01', 1,
                NULL, NULL, 1, NULL, 20, 50, 8, NULL, 0.20, 60, 30,
                'synthetic_test_fixture', 'simulated'),
            ('A-2', 'SYNTH_A', 'interim', '2025-01-08', 2,
                NULL, NULL, 1.5, NULL, 22, 53, 9, NULL, 0.25, 70, 28,
                'synthetic_test_fixture', 'simulated'),
            ('A-3', 'SYNTH_A', 'followup', '2025-01-15', 3,
                NULL, NULL, 1, NULL, 25, 56, 10, NULL, 0.30, 80, 26,
                'synthetic_test_fixture', 'simulated'),
            ('B-1', 'SYNTH_B', 'baseline', '2025-02-01', 1,
                NULL, NULL, 1, NULL, 10, 30, 4, NULL, 0.10, 20, 50,
                'synthetic_test_fixture', 'simulated'),
            ('B-2', 'SYNTH_B', 'interim', '2025-02-08', 2,
                NULL, NULL, 1, NULL, 12, 32, 5, NULL, 0.12, 25, 45,
                'synthetic_test_fixture', 'simulated'),
            ('B-3', 'SYNTH_B', 'followup', '2025-02-15', 3,
                NULL, NULL, 1, NULL, 14, 34, 6, NULL, 0.14, 30, 40,
                'synthetic_test_fixture', 'simulated'),
            ('B-4', 'SYNTH_B', 'single_visit', '2025-02-20', 4,
                NULL, NULL, 1, NULL, 16, 36, 7, NULL, 0.16, 35, 35,
                'synthetic_test_fixture', 'simulated');

        INSERT INTO rehabilitation_sessions VALUES
            ('AS-1', 'SYNTH_A', 1, '2025-01-01', 30, 0.20, 50, 100,
                'synthetic_test_fixture', 'simulated'),
            ('AS-2', 'SYNTH_A', 2, '2025-01-08', 30, 0.25, 45, 120,
                'synthetic_test_fixture', 'simulated'),
            ('AS-3', 'SYNTH_A', 3, '2025-01-15', 30, 0.30, 40, 140,
                'synthetic_test_fixture', 'simulated'),
            ('BS-1', 'SYNTH_B', 1, '2025-02-01', 30, 0.10, 55, 80,
                'synthetic_test_fixture', 'simulated'),
            ('BS-2', 'SYNTH_B', 2, '2025-02-08', 30, 0.12, 50, 90,
                'synthetic_test_fixture', 'simulated'),
            ('BS-3', 'SYNTH_B', 3, '2025-02-15', 30, 0.14, 45, 100,
                'synthetic_test_fixture', 'simulated'),
            ('BS-4', 'SYNTH_B', 4, '2025-02-20', 30, 0.16, 40, 110,
                'synthetic_test_fixture', 'simulated');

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


@pytest.fixture
def preparer(synthetic_database: Path) -> A2DataPreparer:
    return A2DataPreparer(A2DataLoader(synthetic_database))


def _assessment_by_id(prepared, assessment_id: str):
    return next(
        assessment
        for assessment in prepared.assessments
        if assessment.record["assessment_id"] == assessment_id
    )


def test_preparation_keeps_each_patient_isolated(preparer: A2DataPreparer) -> None:
    patient_a = preparer.prepare_patient("SYNTH_A")
    patient_b = preparer.prepare_patient("SYNTH_B")

    assert patient_a.patient_id == "SYNTH_A"
    assert patient_b.patient_id == "SYNTH_B"
    assert len(patient_a.assessments) == 3
    assert len(patient_b.assessments) == 4
    assert {row.record["patient_id"] for row in patient_a.assessments} == {"SYNTH_A"}
    assert {row.record["patient_id"] for row in patient_b.assessments} == {"SYNTH_B"}
    readiness_a = patient_a.forecast_readiness["lems"]
    readiness_b = patient_b.forecast_readiness["lems"]
    assert readiness_a.clinical_observation_count == 0
    assert readiness_a.simulated_observation_count == 3
    assert not readiness_a.ordinal_trajectory_ready
    assert readiness_a.pipeline_demo_ordinal_ready
    assert readiness_b.simulated_observation_count == 4
    assert not readiness_b.ordinal_trajectory_ready
    assert readiness_b.pipeline_demo_ordinal_ready


def test_missing_invalid_and_zero_measurements_have_explicit_status(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET lems = 51, scim_iii = NULL, "
            "mas_score = 1.25, walk_10m_speed_ms = 0, walk_6m_dist_m = 0 "
            "WHERE assessment_id = 'A-1'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET walk_6m_dist_m = 701 "
            "WHERE assessment_id = 'A-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    baseline = _assessment_by_id(prepared, "A-1")
    interim = _assessment_by_id(prepared, "A-2")

    assert baseline.measurements["lems"].status == "invalid"
    assert baseline.measurements["lems"].flags[0].code == "outside_documented_range"
    assert baseline.measurements["scim_iii"].status == "missing"
    assert baseline.measurements["mas_score"].status == "invalid"
    assert (
        baseline.measurements["walk_10m_speed_ms"].status
        == "interpretation_unknown_requires_confirmation"
    )
    assert not baseline.measurements["walk_10m_speed_ms"].eligible_for_forecast
    assert not baseline.measurements["walk_10m_speed_ms"].eligible_for_pipeline_demo
    assert baseline.measurements["walk_10m_speed_ms"].value == 0
    assert any(
        flag.code == "zero_speed_interpretation_unknown"
        for flag in baseline.measurements["walk_10m_speed_ms"].flags
    )
    assert (
        baseline.measurements["walk_6m_dist_m"].status
        == "interpretation_unknown_requires_confirmation"
    )
    assert not baseline.measurements["walk_6m_dist_m"].eligible_for_forecast
    assert any(
        flag.code == "zero_distance_interpretation_unknown"
        for flag in baseline.measurements["walk_6m_dist_m"].flags
    )
    assert interim.measurements["walk_6m_dist_m"].status == "review_required"
    assert baseline.measurements["sensory_score"].status == "missing"
    assert not baseline.measurements["sensory_score"].eligible_for_forecast


def test_fma_le_is_not_applicable_to_sci_patient(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET fma_le = 24 "
            "WHERE assessment_id = 'A-1'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    fma = _assessment_by_id(prepared, "A-1").measurements["fma_le"]

    assert fma.value == 24
    assert fma.status == "not_applicable"
    assert fma.applicability_status == "not_applicable"
    assert not fma.eligible_for_forecast
    assert not fma.eligible_for_pipeline_demo
    assert any(flag.code == "measurement_not_applicable" for flag in fma.flags)


def test_measured_and_simulated_provenance_have_distinct_eligibility(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET provenance = 'measured' "
            "WHERE assessment_id = 'A-1'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    measured = _assessment_by_id(prepared, "A-1")
    simulated = _assessment_by_id(prepared, "A-2")

    assert measured.provenance_eligibility.status == "measured"
    assert measured.provenance_eligibility.eligible_for_clinical_evidence
    assert not measured.provenance_eligibility.eligible_for_pipeline_demo
    assert measured.measurements["lems"].eligible_for_forecast
    assert simulated.provenance_eligibility.status == "simulated_only"
    assert not simulated.provenance_eligibility.eligible_for_clinical_evidence
    assert simulated.provenance_eligibility.eligible_for_pipeline_demo
    assert not simulated.measurements["lems"].eligible_for_forecast
    assert simulated.measurements["lems"].eligible_for_pipeline_demo


@pytest.fixture
def mixed_provenance_order_conflict_preparer(
    synthetic_database: Path,
) -> A2DataPreparer:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET provenance = 'measured' "
            "WHERE assessment_id IN ('A-1', 'A-3')"
        )
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = '2025-01-20' "
            "WHERE assessment_id = 'A-2'"
        )
    return A2DataPreparer(A2DataLoader(synthetic_database))


def test_simulated_order_conflict_does_not_block_clinical_readiness(
    mixed_provenance_order_conflict_preparer: A2DataPreparer,
) -> None:
    prepared = mixed_provenance_order_conflict_preparer.prepare_patient("SYNTH_A")
    simulated = _assessment_by_id(prepared, "A-2")
    readiness = prepared.forecast_readiness["lems"]

    assert simulated.provenance_eligibility.status == "simulated_only"
    assert any(
        flag.code == "assessment_stage_timestamp_conflict"
        for flag in simulated.quality_flags
    )
    assert readiness.clinical_observation_count == 2
    assert readiness.ordinal_trajectory_ready
    assert readiness.calendar_input_ready
    assert "assessment_order_inconsistent" not in readiness.ordinal_reasons
    assert "assessment_order_inconsistent" not in readiness.calendar_reasons


def test_simulated_order_conflict_is_reported_for_demo_readiness(
    mixed_provenance_order_conflict_preparer: A2DataPreparer,
) -> None:
    prepared = mixed_provenance_order_conflict_preparer.prepare_patient("SYNTH_A")
    readiness = prepared.forecast_readiness["lems"]

    assert not readiness.pipeline_demo_ordinal_ready
    assert (
        "assessment_order_inconsistent"
        in readiness.pipeline_demo_ordinal_reasons
    )


def test_target_readiness_is_independent_and_calendar_readiness_needs_dates(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET provenance = 'measured' "
            "WHERE patient_id = 'SYNTH_A'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET bbs = 28 "
            "WHERE assessment_id = 'A-1'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = NULL, "
            "lems = 22, bbs = NULL WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET lems = NULL, bbs = 30 "
            "WHERE assessment_id = 'A-3'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    lems = prepared.forecast_readiness["lems"]
    bbs = prepared.forecast_readiness["bbs"]

    assert lems.ordinal_trajectory_ready
    assert not lems.calendar_input_ready
    assert (
        "calendar_forecasting_not_supported_missing_or_insufficient_dates"
        in lems.calendar_reasons
    )
    assert bbs.ordinal_trajectory_ready
    assert bbs.calendar_input_ready
    assert bbs.distinct_timestamp_count == 2
    assert prepared.assessments[1].record["assessment_date"] is None


def test_missing_timestamp_makes_target_not_forecast_ready(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = NULL "
            "WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "UPDATE rehabilitation_sessions SET session_date = 'not-a-date' "
            "WHERE session_id = 'AS-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    assessment = _assessment_by_id(prepared, "A-2")

    assert any(flag.code == "missing_timestamp" for flag in assessment.quality_flags)
    assert any(
        flag.code == "invalid_timestamp"
        for session in prepared.sessions
        if session.record["session_id"] == "AS-2"
        for flag in session.quality_flags
    )
    readiness = prepared.forecast_readiness["lems"]
    assert not readiness.calendar_input_ready
    assert (
        "calendar_forecasting_not_supported_missing_or_insufficient_dates"
        in readiness.calendar_reasons
    )


def test_duplicate_assessment_and_session_records_are_flagged(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "INSERT INTO clinical_assessments SELECT * FROM clinical_assessments "
            "WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "INSERT INTO rehabilitation_sessions SELECT * FROM rehabilitation_sessions "
            "WHERE session_id = 'AS-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    duplicate_assessments = [
        assessment
        for assessment in prepared.assessments
        if assessment.record["assessment_id"] == "A-2"
    ]
    duplicate_sessions = [
        session
        for session in prepared.sessions
        if session.record["session_id"] == "AS-2"
    ]

    assert len(duplicate_assessments) == 2
    assert all(
        any(
            flag.code in {"duplicate_record_id", "duplicate_assessment_record"}
            for flag in assessment.quality_flags
        )
        for assessment in duplicate_assessments
    )
    assert len(duplicate_sessions) == 2
    assert all(
        any(flag.code == "duplicate_record_id" for flag in session.quality_flags)
        for session in duplicate_sessions
    )
    assert prepared.forecast_readiness["lems"].simulated_observation_count == 2
    assert prepared.forecast_readiness["lems"].pipeline_demo_ordinal_ready


def test_inconsistent_assessment_order_is_flagged(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = '2025-01-10' "
            "WHERE assessment_id = 'A-1'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = '2025-01-05' "
            "WHERE assessment_id = 'A-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    interim = _assessment_by_id(prepared, "A-2")

    assert any(
        flag.code == "assessment_stage_timestamp_conflict"
        for assessment in prepared.assessments
        for flag in assessment.quality_flags
    )
    assert not prepared.forecast_readiness["lems"].pipeline_demo_ordinal_ready
    assert (
        "assessment_order_inconsistent"
        in prepared.forecast_readiness["lems"].pipeline_demo_ordinal_reasons
    )


def test_invalid_assessment_stage_is_flagged(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET assessment_stage = 'unexpected' "
            "WHERE assessment_id = 'A-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    interim = _assessment_by_id(prepared, "A-2")

    assert any(
        flag.code == "invalid_assessment_stage" for flag in interim.quality_flags
    )
    assert prepared.forecast_readiness["lems"].simulated_observation_count == 3
    assert prepared.forecast_readiness["lems"].pipeline_demo_ordinal_ready


def test_insufficient_observations_are_not_marked_forecast_ready(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET lems = NULL "
            "WHERE assessment_id IN ('A-2', 'A-3')"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    readiness = prepared.forecast_readiness["lems"]

    assert readiness.simulated_observation_count == 1
    assert not readiness.pipeline_demo_ordinal_ready
    assert (
        "insufficient_pipeline_demo_observations"
        in readiness.pipeline_demo_ordinal_reasons
    )


def test_missing_or_non_patient_provenance_blocks_target_observation(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET provenance = 'published_aggregate' "
            "WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET lems = NULL "
            "WHERE assessment_id = 'A-3'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    interim = _assessment_by_id(prepared, "A-2")

    assert not interim.measurements["lems"].eligible_for_forecast
    assert not interim.measurements["lems"].eligible_for_pipeline_demo
    assert (
        interim.provenance_eligibility.status == "review_required"
    )
    assert not prepared.forecast_readiness["lems"].ordinal_trajectory_ready


def test_provenance_and_original_values_are_preserved_without_mutation(
    preparer: A2DataPreparer,
) -> None:
    source = preparer.loader.load_patient("SYNTH_A")
    original_snapshot = deepcopy(source)

    prepared = preparer.prepare_loaded_patient(source)

    assert source == original_snapshot
    assert prepared.profile["provenance"] == "simulated"
    assert all(
        assessment.record["provenance"] == "simulated"
        for assessment in prepared.assessments
    )
    assert all(
        assessment.provenance_eligibility.status == "simulated_only"
        and not assessment.provenance_eligibility.eligible_for_clinical_evidence
        and assessment.provenance_eligibility.eligible_for_pipeline_demo
        for assessment in prepared.assessments
    )
    assert all(
        session.record["provenance"] == "simulated"
        for session in prepared.sessions
    )
    assert _assessment_by_id(prepared, "A-1").record["walk_10m_speed_ms"] == 0.20


def test_visit_number_is_never_converted_to_elapsed_time(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET assessment_date = NULL "
            "WHERE patient_id = 'SYNTH_A'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")

    assert [row.record["session_number"] for row in prepared.assessments] == [1, 2, 3]
    assert all("elapsed_weeks" not in row.record for row in prepared.assessments)
    readiness = prepared.forecast_readiness["lems"]
    assert readiness.pipeline_demo_ordinal_ready
    assert not readiness.calendar_input_ready
    assert (
        "calendar_forecasting_not_supported_missing_or_insufficient_dates"
        in readiness.calendar_reasons
    )
    assert all(row.record["assessment_date"] is None for row in prepared.assessments)


def test_session_measurements_are_quality_checked_without_invented_ranges(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE rehabilitation_sessions SET duration_min = 'invalid' "
            "WHERE session_id = 'AS-1'"
        )
        connection.execute(
            "UPDATE rehabilitation_sessions SET step_count = NULL "
            "WHERE session_id = 'AS-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    first = next(
        session for session in prepared.sessions if session.record["session_id"] == "AS-1"
    )
    second = next(
        session for session in prepared.sessions if session.record["session_id"] == "AS-2"
    )

    assert first.measurements["duration_min"].status == "invalid"
    assert second.measurements["step_count"].status == "missing"
    assert first.measurements["mean_speed_ms"].status == "unvalidated"
    assert not first.measurements["mean_speed_ms"].eligible_for_forecast


def test_visit_and_session_order_conflicts_are_flagged(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 4 "
            "WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 2 "
            "WHERE assessment_id = 'A-3'"
        )
        connection.execute(
            "UPDATE rehabilitation_sessions SET session_date = '2024-12-31' "
            "WHERE session_id = 'AS-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")

    assert any(
        flag.code == "assessment_stage_visit_conflict"
        for assessment in prepared.assessments
        for flag in assessment.quality_flags
    )
    assert any(
        flag.code == "session_timestamp_order_conflict"
        for session in prepared.sessions
        for flag in session.quality_flags
    )


def test_duplicate_visit_numbers_are_not_independent_observations(
    preparer: A2DataPreparer,
    synthetic_database: Path,
) -> None:
    with sqlite3.connect(synthetic_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 1 "
            "WHERE assessment_id = 'A-2'"
        )
        connection.execute(
            "UPDATE rehabilitation_sessions SET session_number = 1 "
            "WHERE session_id = 'AS-2'"
        )

    prepared = preparer.prepare_patient("SYNTH_A")
    interim = _assessment_by_id(prepared, "A-2")
    session = next(
        row for row in prepared.sessions if row.record["session_id"] == "AS-2"
    )

    assert any(flag.code == "duplicate_visit_number" for flag in interim.quality_flags)
    assert not interim.measurements["lems"].eligible_for_forecast
    assert not interim.measurements["lems"].eligible_for_pipeline_demo
    assert any(flag.code == "duplicate_visit_number" for flag in session.quality_flags)


def test_preparation_rejects_mixed_patient_input(
    preparer: A2DataPreparer,
) -> None:
    patient_a = preparer.loader.load_patient("SYNTH_A")
    mixed = PatientData(
        profile=patient_a.profile,
        assessments=patient_a.assessments
        + ({**patient_a.assessments[0], "patient_id": "SYNTH_B"},),
        sessions=patient_a.sessions,
        quality_flags=patient_a.quality_flags,
    )

    with pytest.raises(ValueError, match="Mixed patient IDs"):
        preparer.prepare_loaded_patient(mixed)
