"""Tests for the M2-6 read-only SCI forecaster evaluation protocol."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from scripts.evaluate_forecaster import (
    audit_synthetic_sessions,
    exostim_s01_through_s27_ids,
    load_measured_sci_patients,
)
from src.ai.a2_evaluation import evaluate_leave_one_patient_out
from src.ai.a2_forecaster import A2Forecaster


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECOVERED_DATABASE = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "exo_digital_twin.db"
)
SYNTHETIC_ASSESSMENTS = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "simulated"
    / "longitudinal_assessments.csv"
)
SYNTHETIC_SESSIONS = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "simulated"
    / "longitudinal_sessions.csv"
)


def test_exostim_range_filter_is_scoped_and_ordered() -> None:
    ids = (
        "EXOSTIM_S27",
        "EXOSTIM_S01",
        "EXOSTIM_S11",
        "EXOSTIM_S28",
        "SIM_P016",
    )
    assert exostim_s01_through_s27_ids(ids) == (
        "EXOSTIM_S01",
        "EXOSTIM_S11",
        "EXOSTIM_S27",
    )


def test_synthetic_session_evaluation_is_explicitly_blocked() -> None:
    audit = audit_synthetic_sessions(
        SYNTHETIC_ASSESSMENTS,
        SYNTHETIC_SESSIONS,
    )

    assert audit["status"] == "blocked"
    expected_patient_count = (
        15
        if SYNTHETIC_ASSESSMENTS.is_file() and SYNTHETIC_SESSIONS.is_file()
        else 0
    )
    assert audit["patient_count"] == expected_patient_count
    expected_reason = (
        "not outcome assessments"
        if expected_patient_count
        else "source is unavailable"
    )
    assert expected_reason in audit["reason"]


def test_missing_synthetic_sources_are_reported_as_blocked(tmp_path: Path) -> None:
    audit = audit_synthetic_sessions(
        tmp_path / "missing_assessments.csv",
        tmp_path / "missing_sessions.csv",
    )
    assert audit["status"] == "blocked"
    assert audit["patient_count"] == 0


def test_measured_evaluation_loads_only_s01_through_s27(tmp_path: Path) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    _loader, patient_ids, patients = load_measured_sci_patients(
        RECOVERED_DATABASE
    )

    assert len(patient_ids) == 27
    assert patient_ids[0] == "EXOSTIM_S01"
    assert patient_ids[-1] == "EXOSTIM_S27"
    assert all(patient.profile["condition"] == "sci" for patient in patients)
    assert all(patient.profile["provenance"] == "measured" for patient in patients)
    assert all(len(patient.assessments) == 3 for patient in patients)


def test_synthetic_patient_is_never_added_to_measured_lo_po(tmp_path: Path) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    _loader, _patient_ids, measured = load_measured_sci_patients(
        RECOVERED_DATABASE
    )
    result = evaluate_leave_one_patient_out(
        measured,
        "lems",
        A2Forecaster(),
    )

    assert result.simulated_patients_excluded == 0
    assert result.measured_patients_held_out == 27
    assert result.eligible_holdout_cases == 24
    assert result.forecast_count == 24
    assert all(
        patient.profile["provenance"] == "measured"
        for patient in measured
    )


def test_carried_forward_followups_are_excluded_from_targets_and_fold_training(
    monkeypatch,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    from src.ai.a2_empirical_models import _triplet
    from src.ai.a2_forecaster import ordered_eligible_assessments

    _loader, _patient_ids, measured = load_measured_sci_patients(
        RECOVERED_DATABASE
    )
    target = next(patient for patient in measured if patient.patient_id == "EXOSTIM_S03")
    eligible_s03 = ordered_eligible_assessments(target, "lems")
    assert [row.record["assessment_stage"] for row in eligible_s03] == [
        "baseline",
        "interim",
    ]

    forecaster = A2Forecaster()
    original_forecast = forecaster.forecast_patient
    observed_targets = []
    s03_fold_triplets = []

    def recording_forecast(
        patient, target_field, request=None, *, assessment_history=None,
        training_patients=None,
    ):
        assert all(
            row.record["assessment_stage"] != "followup"
            for row in patient.assessments
        )
        observed_targets.append(patient.patient_id)
        training_patients = training_patients or ()
        s03_training = next(
            (
                candidate
                for candidate in training_patients
                if candidate.patient_id == "EXOSTIM_S03"
            ),
            None,
        )
        if s03_training is not None:
            s03_fold_triplets.append(_triplet(s03_training, "lems"))
        return original_forecast(
            patient,
            target_field,
            request,
            assessment_history=assessment_history,
            training_patients=training_patients,
        )

    monkeypatch.setattr(forecaster, "forecast_patient", recording_forecast)
    result = evaluate_leave_one_patient_out(measured, "lems", forecaster)

    assert result.eligible_holdout_cases == 24
    assert "EXOSTIM_S03" not in observed_targets
    assert result.unavailable_reason_counts[
        "followup_target_source_last_result_carry_forward"
    ] == 3
    assert s03_fold_triplets
    assert all(triplet is None for triplet in s03_fold_triplets)
    assert all(
        row.measurements["lems"].eligible_for_forecast
        for patient in measured
        for row in patient.assessments
        if row.measurements["lems"].source_status == "observed"
    )


def test_reporter_accepts_only_fold_safe_results(tmp_path: Path) -> None:
    from scripts.evaluate_forecaster import evaluate_and_write

    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    results, synthetic_audit, report = evaluate_and_write(
        RECOVERED_DATABASE,
        SYNTHETIC_ASSESSMENTS,
        SYNTHETIC_SESSIONS,
        tmp_path / "forecaster_calibration.md",
    )

    assert len(results) == 7
    assert all(result.disease == "sci" for result in results)
    assert all(result.patient_level_isolation for result in results)
    assert all(result.simulated_patients_excluded == 0 for result in results)
    lems = next(result for result in results if result.target_field == "lems")
    assert lems.model_rmse is not None
    assert lems.no_change_baseline_rmse is not None
    assert lems.intervals_inside + lems.intervals_outside == lems.interval_coverage_count
    assert synthetic_audit["status"] == "blocked"
    assert "M2-6 SCI Forecaster Calibration" in report
    assert "Synthetic records are excluded" in report
    assert "Source status quality layer" in report
    assert "Non-completion markers" in report
