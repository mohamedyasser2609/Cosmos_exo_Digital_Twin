"""Tests for M2-3 patient-isolated forecasting interface."""

from __future__ import annotations

import pytest

from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH, PatientData, UnknownPatientError
from src.ai.a2_preparation import A2DataPreparer
from src.ai.forecaster import (
    PatientIsolatedForecaster,
    fit_single_patient_log_time,
)


def _has_populated_db() -> bool:
    return DEFAULT_DB_PATH.is_file() and DEFAULT_DB_PATH.stat().st_size > 0


def test_default_forecaster_uses_populated_readonly_db_and_blocks_calendar() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    forecaster = PatientIsolatedForecaster()
    s01_next = forecaster.forecast_next_visit(
        "EXOSTIM_S01", "lems", origin_stage="interim"
    )
    assert s01_next["status"] == "unavailable"
    assert s01_next["reason_code"] == "no_independent_prior_and_noise_evidence_configured"
    assert s01_next["input_provenance"] == "measured"
    assert s01_next["prediction_interval"] is None
    assert s01_next["point_estimate"] is None

    s03_next = forecaster.forecast_next_visit(
        "EXOSTIM_S03", "lems", origin_stage="interim"
    )
    assert s03_next["status"] == "unavailable"
    assert s03_next["point_estimate"] is None

    # Unsupported calendar forecast must be blocked
    cal = forecaster.forecast_calendar_weeks("EXOSTIM_S01", "lems", 6)
    assert cal["status"] == "unavailable"
    assert cal["reason_code"] == "calendar_time_model_or_dates_unavailable"

    # Simulated patient produces a clearly labeled demo-only forecast.
    sim = forecaster.forecast_next_visit("SIM_P016", "lems")
    assert sim["status"] == "unavailable"
    assert sim["input_provenance"] == "simulated"


def test_simulated_forecast_slots_cover_all_demo_patients_without_invented_noise() -> None:
    forecaster = PatientIsolatedForecaster()
    for patient_no in range(16, 31):
        result = forecaster.forecast_simulated_progress(f"SIM_P{patient_no:03d}")
        assert result["provenance"] == "simulated"
        assert len(result["session_origins"]) == 16
        first = result["session_origins"][0]["forecasts"][2]
        last = result["session_origins"][-1]["forecasts"][2]
        assert first["weeks_ahead"] == last["weeks_ahead"] == 6
        assert result["forecast_status"] == "unavailable"
        assert first["status"] == last["status"] == "unavailable"
        assert first["interval_width"] is last["interval_width"] is None
        assert first["reason_code"] == "no_independently_supported_prior_and_observation_noise"
        assert all(row["cross_patient_reads"] == 0 for row in result["session_origins"])


def test_default_forecaster_rejects_stroke_patients() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    forecaster = PatientIsolatedForecaster()
    with pytest.raises(UnknownPatientError):
        forecaster.forecast_next_visit("SIM_P001", "lems")


def test_single_patient_log_time_blocks_measured_without_independent_evidence() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    forecaster = PatientIsolatedForecaster()
    blocked_measured = forecaster.forecast_single_patient_log_time(
        "EXOSTIM_S01", "lems"
    )
    assert blocked_measured["status"] == "unavailable"
    assert (
        blocked_measured["reason_code"]
        == "no_longitudinal_session_outcome_history"
    )
    assert blocked_measured["cross_patient_reads"] == 0

    blocked_sim = forecaster.forecast_single_patient_log_time(
        "SIM_P016",
        "lems",
        observations=[(1, 20.0), (2, 21.0)],
        prior_mean=(20.0, 2.0),
        prior_covariance=((16.0, 0.0), (0.0, 4.0)),
        observation_noise_variance=2.0,
        allow_simulated_demo=False,
    )
    assert blocked_sim["status"] == "unavailable"
    assert blocked_sim["reason_code"] == "clinical_forecasting_requires_measured_sci"


def test_single_patient_log_time_bounds_shrink_over_sessions_1_to_12_without_cross_reads() -> None:
    preparer = A2DataPreparer(A2DataLoader("unused.sqlite"))
    sim_patient = preparer.prepare_loaded_patient(
        PatientData(
            profile={
                "patient_id": "SIM_LOG_DEMO",
                "condition": "sci",
                "provenance": "simulated",
                "source_dataset": "deterministic_test",
            },
            assessments=(),
            sessions=(),
            quality_flags=(),
        )
    )
    full_series = [(t, 20.0 + 3.0 * (t ** 0.5)) for t in range(1, 13)]
    widths: list[float] = []
    for k in range(1, 13):
        result = fit_single_patient_log_time(
            sim_patient,
            "lems",
            observations=full_series[:k],
            target_session=13,
            prior_mean=(20.0, 2.0),
            prior_covariance=((25.0, 0.0), (0.0, 9.0)),
            observation_noise_variance=4.0,
            allow_simulated_demo=True,
        )
        assert result.status == "available_simulated_demo_only"
        assert result.simulated_only is True
        assert result.clinical_validity_claimed is False
        assert result.cross_patient_reads == 0
        assert result.prediction_interval is not None
        assert result.prediction_interval["nominal_level"] == 0.80
        widths.append(result.prediction_interval["width"])

    # Predictive interval width must strictly shrink as sessions 1..12 accumulate
    assert all(later < earlier for earlier, later in zip(widths, widths[1:]))
