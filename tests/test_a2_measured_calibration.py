"""Optional read-only SCI-only calibration against the recovered database."""

from pathlib import Path

import pytest

from src.ai.a2_data import A2DataLoader
from src.ai.a2_evaluation import evaluate_calibration_matrix
from src.ai.a2_forecaster import A2Forecaster
from src.ai.a2_preparation import A2DataPreparer


def test_measured_sci_calibration_is_patient_held_out_and_no_stroke_execution() -> None:
    database = (
        Path(__file__).resolve().parents[1]
        / "external_data"
        / "github_snapshot"
        / "data"
        / "exo_digital_twin.db"
    )
    if not database.is_file():
        pytest.skip("recovered measured database is not present")

    loader = A2DataLoader(database)
    preparer = A2DataPreparer(loader)
    patients = tuple(
        preparer.prepare_loaded_patient(loader.load_patient(patient_id))
        for patient_id in loader.list_measured_sci_patient_ids()
    )
    assert len(patients) == 27
    assert all(patient.profile["condition"] == "sci" for patient in patients)
    assert all(patient.profile["provenance"] == "measured" for patient in patients)
    assert all(len(patient.assessments) == 3 for patient in patients)

    results = evaluate_calibration_matrix(patients, A2Forecaster())

    assert len(results) == 7
    assert all(result.disease == "sci" for result in results)
    assert all(result.measured_patients_available == 27 for result in results)
    assert all(result.simulated_patients_excluded == 0 for result in results)
    assert all(
        result.patient_level_isolation
        and not result.clinical_validity_claimed
        for result in results
    )
    for result in results:
        if result.interval_coverage_count:
            assert result.intervals_inside + result.intervals_outside == result.interval_coverage_count
            assert result.unique_patients_with_intervals == result.interval_coverage_count
            assert result.calibration_plot_point is not None
            assert result.interval_width_quantiles is not None
            assert result.mean_interval_score is not None
