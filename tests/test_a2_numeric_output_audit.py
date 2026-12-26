"""End-to-end numeric contract checks across the measured and simulated SCI cohort."""

from __future__ import annotations

import math
from numbers import Real
from typing import Any

import pytest

from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
from src.ai.a2_service import A2Service


OUTCOME_BOUNDS = {
    "lems": (0.0, 50.0),
    "scim_iii": (0.0, 100.0),
    "walk_6m_dist_m": (0.0, 1000.0),
    "tug_sec": (0.0, 300.0),
    "wisci_ii": (0.0, 20.0),
    "mas_score": (0.0, 4.0),
    "walk_10m_speed_ms": (0.0, 2.0),
}
CONTINUOUS = {"lems", "scim_iii", "walk_6m_dist_m", "tug_sec", "walk_10m_speed_ms"}
ORDINAL_CATEGORIES = {
    "wisci_ii": tuple(range(21)),
    "mas_score": (0.0, 1.0, 1.5, 2.0, 3.0, 4.0),
}
MEASURED_IDS = A2DataLoader(DEFAULT_DB_PATH).list_measured_sci_patient_ids()
SIMULATED_IDS = tuple(f"SIM_P{number:03d}" for number in range(16, 31))
PATIENT_IDS = MEASURED_IDS + SIMULATED_IDS


@pytest.fixture(scope="module")
def all_patient_payloads() -> dict[str, dict[str, Any]]:
    service = A2Service(A2DataLoader(DEFAULT_DB_PATH))
    return {patient_id: service.prototype_prediction_outputs(patient_id) for patient_id in PATIENT_IDS}


@pytest.fixture(scope="module")
def all_prepared_patients() -> dict[str, Any]:
    service = A2Service(A2DataLoader(DEFAULT_DB_PATH))
    return {patient_id: service._preparer.prepare_patient(patient_id) for patient_id in PATIENT_IDS}


def test_audit_cohort_has_27_measured_and_15_simulated_patients(
    all_patient_payloads: dict[str, dict[str, Any]],
    all_prepared_patients: dict[str, Any],
) -> None:
    assert len(MEASURED_IDS) == 27
    assert len(SIMULATED_IDS) == 15
    assert len(PATIENT_IDS) == len(set(PATIENT_IDS)) == 42

    for patient_id in PATIENT_IDS:
        expected_provenance = "measured" if patient_id in MEASURED_IDS else "simulated"
        assert all_prepared_patients[patient_id].profile["provenance"] == expected_provenance
        assert all_patient_payloads[patient_id]["input_provenance"] == expected_provenance
        assert all_patient_payloads[patient_id]["provenance"] == expected_provenance


def _finite_number(value: Any) -> bool:
    return isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(float(value))


@pytest.mark.parametrize("patient_id", PATIENT_IDS)
@pytest.mark.parametrize("outcome", tuple(OUTCOME_BOUNDS))
def test_each_patient_outcome_has_complete_bounded_numeric_forecasts(
    all_patient_payloads: dict[str, dict[str, Any]], patient_id: str, outcome: str
) -> None:
    payload = all_patient_payloads[patient_id]
    assert payload["patient_id"] == patient_id
    assert payload["cross_patient_reads"] == 0
    assert payload["patient_isolation"] == "single_patient_only"
    assert payload["clinical_validity_claimed"] is False
    assert len(payload["outcomes"]) == len(OUTCOME_BOUNDS)

    item = next(row for row in payload["outcomes"] if row["outcome"] == outcome)
    low, high = OUTCOME_BOUNDS[outcome]
    forecast = item["forecast"]
    assert forecast["status"] == "available_prototype_assumption"
    assert forecast["provenance"] in {"prototype_assumption", "simulated"}
    expected_forecast_provenance = (
        "simulated" if payload["input_provenance"] == "simulated" else "prototype_assumption"
    )
    assert forecast["provenance"] == expected_forecast_provenance
    assert "reason_code" not in forecast
    for key in ("mean", "ci_lower_80", "ci_upper_80"):
        assert key in forecast and _finite_number(forecast[key]), (patient_id, outcome, key, forecast)
    assert low <= forecast["ci_lower_80"] <= forecast["mean"] <= forecast["ci_upper_80"] <= high

    detail = item["prototype_forecast"]
    anchor = detail["anchor"]["value"]
    assert _finite_number(anchor), (patient_id, outcome, detail["anchor"])
    assert low <= anchor <= high
    assert detail["parameter_provenance"] == "prototype_assumption"
    assert detail["provenance"] == expected_forecast_provenance
    assert detail["assumptions"]
    assert detail["input_provenance"] == payload["input_provenance"]
    if detail["anchor"]["eligible_patient_observations"]:
        assert detail["anchor"]["kind"] == "last_eligible_patient_observation"
        assert detail["anchor"]["source_provenance"] == payload["input_provenance"]
    else:
        assert detail["anchor"]["kind"].startswith("configured_neutral_")
        assert detail["anchor"]["source_provenance"] == "prototype_assumption"

    if outcome in CONTINUOUS:
        assert [point["weeks_ahead"] for point in detail["forecasts"]] == [4, 8]
        for point in detail["forecasts"]:
            assert all(_finite_number(point[key]) for key in ("predicted_mean", "ci_lower_80", "ci_upper_80"))
            assert low <= point["ci_lower_80"] <= point["predicted_mean"] <= point["ci_upper_80"] <= high
    else:
        categories = ORDINAL_CATEGORIES[outcome]
        assert detail["valid_categories"] == list(categories)
        for horizon in ("4", "8"):
            point = detail["forecasts"][horizon]
            probabilities = point["category_probabilities"]
            assert tuple(entry["category"] for entry in probabilities) == categories
            assert all(_finite_number(entry["probability"]) and 0 <= entry["probability"] <= 1 for entry in probabilities)
            assert sum(entry["probability"] for entry in probabilities) == pytest.approx(1.0)
            assert _finite_number(point["expected_score"])
            assert low <= point["expected_score"] <= high

    for observation in item["observations"]:
        assert observation["stage"] in {"baseline", "interim", "followup"}
        assert _finite_number(observation["value"])
        assert low <= observation["value"] <= high
        assert observation["provenance"] == payload["input_provenance"]
    def reject_nulls(value: Any, path: str = "outcome") -> None:
        if value is None:
            pytest.fail(f"unexpected null at {patient_id}/{outcome}/{path}")
        if isinstance(value, dict):
            for key, child in value.items():
                reject_nulls(child, f"{path}.{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                reject_nulls(child, f"{path}[{index}]")
    reject_nulls(item)


@pytest.mark.parametrize("patient_id", PATIENT_IDS)
@pytest.mark.parametrize("outcome", tuple(OUTCOME_BOUNDS))
def test_each_patient_stage_observation_matches_only_eligible_source_rows(
    all_prepared_patients: dict[str, Any],
    all_patient_payloads: dict[str, dict[str, Any]],
    patient_id: str,
    outcome: str,
) -> None:
    patient = all_prepared_patients[patient_id]
    input_provenance = patient.profile.get("provenance")
    expected = []
    for row in patient.assessments:
        measurement = row.measurements.get(outcome)
        eligible = measurement is not None and (
            measurement.eligible_for_forecast
            or (input_provenance == "simulated" and measurement.eligible_for_pipeline_demo)
        )
        if eligible:
            expected.append((row.record.get("assessment_stage"), measurement.value, input_provenance))
    item = next(
        row for row in all_patient_payloads[patient_id]["outcomes"]
        if row["outcome"] == outcome
    )
    observed = [(row["stage"], row["value"], row["provenance"]) for row in item["observations"]]
    assert observed == expected


def test_day1_bands_are_numeric_assumptions_and_ordinal_day1_is_not_claimed(
    all_patient_payloads: dict[str, dict[str, Any]],
) -> None:
    for patient_id, payload in all_patient_payloads.items():
        bands = payload["day1_prior_predictive_bands"]
        assert set(bands) == CONTINUOUS
        for outcome, band in bands.items():
            assert band["status"] == "available_prototype_assumption"
            assert band["provenance"] == "prototype_assumption"
            assert all(_finite_number(band[key]) for key in ("predicted_mean", "ci_lower_80", "ci_upper_80"))
            maximum_gain = OUTCOME_BOUNDS[outcome][1] - OUTCOME_BOUNDS[outcome][0]
            assert (
                -maximum_gain
                <= band["ci_lower_80"]
                <= band["predicted_mean"]
                <= band["ci_upper_80"]
                <= maximum_gain
            )
        assert "wisci_ii" not in bands and "mas_score" not in bands


@pytest.mark.parametrize("patient_id", PATIENT_IDS)
def test_patient_without_supplied_safety_context_fails_closed(
    patient_id: str,
) -> None:
    result = A2Service(A2DataLoader(DEFAULT_DB_PATH)).rank_sci_plans(patient_id)
    assert result["safety_status"] == "unavailable"
    assert result["ranking_status"] == "blocked"
    assert result["ranked_plans"] == ()
    assert not result["allowed_plans"]
    assert len(result["blocked_plans"]) == 5
    assert all(
        plan["blocked_by"] == ["AI4_VALIDATION_UNAVAILABLE"]
        for plan in result["blocked_plans"]
    )
    assert result["reason"]
