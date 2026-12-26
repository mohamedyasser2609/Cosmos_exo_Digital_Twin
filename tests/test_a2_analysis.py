from __future__ import annotations

import hashlib
import sqlite3
from pathlib import Path

import pytest

from src.ai.a2_analysis import (
    A2DescriptiveAnalyzer,
    analyze_real_sci_outcomes,
)
from src.ai.a2_data import A2DataLoader


_ASSESSMENT_INSERT = """
INSERT INTO clinical_assessments (
    assessment_id, patient_id, assessment_stage, assessment_date,
    session_number, mas_score, lems, scim_iii, wisci_ii, sensory_score,
    walk_10m_speed_ms, walk_6m_dist_m, tug_sec, source_dataset, provenance
) VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?)
"""

_OUTCOME_VALUES = {
    "SYNTH_MEASURED_A": {
        "baseline": (10, 30, 20, 50, 3, 3, 0),
        "interim": (20, 25, 21, 55, 4, 2, 0.2),
        "followup": (20, 27, 22, 55, 4, 1.25, 0.3),
    },
    "SYNTH_MEASURED_B": {
        "baseline": (100, 20, 40, 80, 15, 1, 0.4),
        "interim": (90, 21, 39, 79, 14, 1, 0.4),
        "followup": (90, 21, 39, 79, 14, 1, 0.4),
    },
    "SYNTH_SIMULATED": {
        "baseline": (30, 40, 10, 30, 2, 4, 0.1),
        "interim": (80, 10, 45, 90, 19, 0, 0.8),
        "followup": (120, 8, 48, 95, 20, 0, 1.0),
    },
}


@pytest.fixture
def synthetic_analysis_database(tmp_path: Path) -> Path:
    db_path = tmp_path / "synthetic_analysis.sqlite"
    with sqlite3.connect(db_path) as connection:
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
        for patient_id, visit_values in _OUTCOME_VALUES.items():
            provenance = (
                "simulated" if patient_id == "SYNTH_SIMULATED" else "measured"
            )
            connection.execute(
                "INSERT INTO patient_profiles VALUES (?, 'sci', ?, ?)",
                (patient_id, "synthetic_test_fixture", provenance),
            )
            for session_number, (stage, values) in enumerate(
                visit_values.items(), start=1
            ):
                six_mwt, tug, lems, scim, wisci, mas, ten_mwt = values
                connection.execute(
                    _ASSESSMENT_INSERT,
                    (
                        f"{patient_id}-{stage}",
                        patient_id,
                        stage,
                        session_number,
                        mas,
                        lems,
                        scim,
                        wisci,
                        ten_mwt,
                        six_mwt,
                        tug,
                        "synthetic_test_fixture",
                        provenance,
                    ),
                )
    return db_path


@pytest.fixture
def analysis(synthetic_analysis_database: Path):
    return analyze_real_sci_outcomes(A2DataLoader(synthetic_analysis_database))


def _outcome(analysis_result, label: str):
    return next(
        outcome for outcome in analysis_result.outcomes if outcome.label == label
    )


def _transition(outcome, from_stage: str, to_stage: str):
    return next(
        transition
        for transition in outcome.transitions
        if transition.from_stage == from_stage and transition.to_stage == to_stage
    )


def test_analysis_isolates_patients_and_excludes_simulated_records(analysis) -> None:
    six_mwt = _outcome(analysis, "6MWT")
    baseline_to_interim = _transition(six_mwt, "baseline", "interim")

    assert analysis.measured_sci_patients_analyzed == 2
    assert analysis.measured_sci_assessment_rows_analyzed == 6
    assert analysis.simulated_sci_patients_excluded == 1
    assert analysis.simulated_sci_assessment_rows_excluded == 3
    assert six_mwt.patients_with_recorded_values == 2
    assert six_mwt.eligible_observations == 6
    assert baseline_to_interim.patient_pairs == 2
    assert baseline_to_interim.improved == 1
    assert baseline_to_interim.deteriorated == 1
    assert "SYNTH_" not in repr(analysis)


def test_outcome_direction_and_ordinal_scales_are_respected(analysis) -> None:
    tug = _transition(_outcome(analysis, "TUG"), "baseline", "interim")
    mas = _transition(_outcome(analysis, "MAS"), "baseline", "interim")

    assert tug.improved == 1
    assert tug.deteriorated == 1
    assert tug.median_raw_change == -2.0
    assert mas.improved == 1
    assert mas.unchanged == 1
    assert mas.median_raw_change is None


def test_zero_10mwt_and_invalid_mas_remain_excluded_with_reasons(analysis) -> None:
    ten_mwt = _outcome(analysis, "10MWT")
    mas = _outcome(analysis, "MAS")
    exclusion_reasons = dict(ten_mwt.excluded_by_reason)

    assert ten_mwt.recorded_observations == 6
    assert ten_mwt.eligible_observations == 5
    assert ten_mwt.excluded_recorded_observations == 1
    assert exclusion_reasons["zero_speed_interpretation_unknown"] == 1
    assert mas.recorded_observations == 6
    assert mas.eligible_observations == 5
    assert dict(mas.excluded_by_reason)["outside_documented_scale"] == 1


def test_post_followup_raw_vector_repetition_is_a_quality_check_only(
    analysis,
) -> None:
    assert analysis.raw_post_followup_vectors_compared == 2
    assert analysis.identical_raw_post_followup_vectors == 1
    assert analysis.raw_vector_field_count == 7
    assert _transition(
        _outcome(analysis, "6MWT"), "interim", "followup"
    ).unchanged == 2


def test_missing_timestamps_are_reported_without_calendar_inference(analysis) -> None:
    assert analysis.measured_rows_missing_timestamps == 6
    assert not hasattr(analysis, "calendar_forecast_ready")


def test_missing_measurements_are_counted_without_imputation(
    synthetic_analysis_database: Path,
) -> None:
    with sqlite3.connect(synthetic_analysis_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET walk_6m_dist_m = '' "
            "WHERE assessment_id = 'SYNTH_MEASURED_A-followup'"
        )

    result = analyze_real_sci_outcomes(A2DataLoader(synthetic_analysis_database))
    six_mwt = _outcome(result, "6MWT")

    assert six_mwt.missing_observations == 1
    assert six_mwt.recorded_observations == 5
    assert six_mwt.eligible_observations == 5
    assert six_mwt.patients_with_recorded_values == 2


def test_simulated_assessment_inside_measured_profile_is_still_excluded(
    synthetic_analysis_database: Path,
) -> None:
    with sqlite3.connect(synthetic_analysis_database) as connection:
        connection.execute(
            _ASSESSMENT_INSERT,
            (
                "SYNTH_MIXED_SIMULATED",
                "SYNTH_MEASURED_A",
                "single_visit",
                4,
                1,
                20,
                50,
                3,
                0.5,
                500,
                20,
                "synthetic_test_fixture",
                "simulated",
            ),
        )

    result = analyze_real_sci_outcomes(A2DataLoader(synthetic_analysis_database))

    assert result.measured_sci_assessment_rows_analyzed == 6
    assert result.non_measured_rows_skipped_within_measured_profiles == 1
    assert _outcome(result, "6MWT").eligible_observations == 6


def test_step_two_order_conflict_blocks_that_patients_transitions(
    synthetic_analysis_database: Path,
) -> None:
    with sqlite3.connect(synthetic_analysis_database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 4 "
            "WHERE assessment_id = 'SYNTH_MEASURED_A-baseline'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 1 "
            "WHERE assessment_id = 'SYNTH_MEASURED_A-interim'"
        )
        connection.execute(
            "UPDATE clinical_assessments SET session_number = 2 "
            "WHERE assessment_id = 'SYNTH_MEASURED_A-followup'"
        )

    result = analyze_real_sci_outcomes(A2DataLoader(synthetic_analysis_database))
    six_mwt = _outcome(result, "6MWT")
    baseline_to_interim = _transition(six_mwt, "baseline", "interim")

    assert result.measured_rows_with_order_conflicts == 1
    assert six_mwt.ordinal_ready_patients == 1
    assert baseline_to_interim.patient_pairs == 1
    assert baseline_to_interim.deteriorated == 1


def test_analysis_does_not_modify_database(synthetic_analysis_database: Path) -> None:
    def checksum(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    before = checksum(synthetic_analysis_database)
    A2DescriptiveAnalyzer(A2DataLoader(synthetic_analysis_database)).analyze()
    after = checksum(synthetic_analysis_database)

    assert after == before
