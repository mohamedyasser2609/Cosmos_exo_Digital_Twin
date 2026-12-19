from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from src.ai.a2_forecaster import A2Forecaster
from src.ai.a2_hank_evidence import (
    HANK_WISCI_II_DOI,
    WELCH_T_CRITICAL_95,
    calculate_welch_mean_change_contrast,
)


RECORD_PATH = (
    Path(__file__).parents[1]
    / "knowledge"
    / "research_evidence"
    / "hank_wisci_ii_treatment_contrast.json"
)


def _record() -> dict:
    return json.loads(RECORD_PATH.read_text(encoding="utf-8"))


def test_hank_change_contrast_calculations_match_record() -> None:
    record = _record()
    intervention = record["arm_change_summaries"]["intervention"]
    control = record["arm_change_summaries"]["control"]
    result = calculate_welch_mean_change_contrast(
        intervention_mean=intervention["mean_change"],
        intervention_sd=intervention["sd_change"],
        intervention_n=intervention["analyzed_n"],
        control_mean=control["mean_change"],
        control_sd=control["sd_change"],
        control_n=control["analyzed_n"],
        t_critical_95=WELCH_T_CRITICAL_95,
    )

    stored = record["contrast"]
    assert result.estimate == pytest.approx(2.84)
    assert result.standard_error == pytest.approx(stored["standard_error_approx"], abs=1e-6)
    assert result.degrees_of_freedom == pytest.approx(
        stored["welch_degrees_of_freedom_approx"], abs=1e-6
    )
    assert result.confidence_interval_95 == pytest.approx(
        (
            stored["confidence_interval_95_approx"]["lower"],
            stored["confidence_interval_95_approx"]["upper"],
        ),
        abs=1e-6,
    )
    assert WELCH_T_CRITICAL_95 == pytest.approx(2.1199)


def test_hank_record_preserves_source_and_protocol_provenance() -> None:
    record = _record()

    assert record["source"]["doi"] == HANK_WISCI_II_DOI
    assert record["source"]["correction_doi"] == "10.1186/s12984-023-01281-x"
    assert record["source"]["clinical_trial_id"] == "NCT03477123"
    assert record["population"]["ais_grades_included"] == ["C", "D"]
    assert record["population"]["ais_grade_specific_effects_available"] is False
    assert record["population"]["analyzed_total_n"] == 21
    assert record["protocol"]["duration_weeks"] == 5
    assert record["protocol"]["sessions_total"] == 15
    assert record["protocol"]["walking_minutes_per_session"] == 30
    assert record["arm_change_summaries"]["intervention"]["analyzed_n"] == 11
    assert record["arm_change_summaries"]["control"]["analyzed_n"] == 10


def test_hank_record_is_not_an_active_a2_prior_or_plan() -> None:
    record = _record()

    assert record["evidence_class"] == "research_only_aggregate_treatment_contrast"
    assert record["a2_use"]["active_prior_eligible"] is False
    assert record["a2_use"]["patient_forecast_use"] is False
    assert record["a2_use"]["calibration_or_evaluation_use"] is False
    assert record["a2_use"]["plan_ranking_use"] is False
    assert record["a2_use"]["ais_grade_key"] is None
    assert record["a2_use"]["plan_id"] is None
    assert record["a2_use"]["kept_separate_from_exostim"] is True
    assert not {
        "prior_mean",
        "prior_variance",
        "observation_noise_variance",
    }.intersection(record["contrast"])
    registry = A2Forecaster()._evidence_registry
    assert registry == {}
    assert record["a2_use"]["patient_forecast_use"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("intervention_n", 1),
        ("control_n", 1),
        ("intervention_sd", -0.1),
        ("control_mean", math.inf),
    ],
)
def test_welch_calculation_rejects_invalid_inputs(field: str, value: object) -> None:
    arguments: dict[str, object] = {
        "intervention_mean": 3.54,
        "intervention_sd": 2.65,
        "intervention_n": 11,
        "control_mean": 0.7,
        "control_sd": 1.49,
        "control_n": 10,
        "t_critical_95": WELCH_T_CRITICAL_95,
    }
    arguments[field] = value
    with pytest.raises(ValueError):
        calculate_welch_mean_change_contrast(**arguments)  # type: ignore[arg-type]
