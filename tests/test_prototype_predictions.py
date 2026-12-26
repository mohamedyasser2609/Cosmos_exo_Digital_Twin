from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ai.prototype_predictions import day1_prior_bands, patient_continuous_forecasts, wisci_ordinal_forecast


def test_day1_80_bands_use_configured_normal_predictive_spread() -> None:
    bands = day1_prior_bands()
    item = bands["lems"]
    assert item["status"] == "available_prototype_assumption"
    assert item["provenance"] == "prototype_assumption"
    assert item["ci_lower_80"] == pytest.approx(-1.2815515655446004 * 4.0)
    assert item["ci_upper_80"] == pytest.approx(1.2815515655446004 * 4.0)
    assert item["uncertainty"]["central_coverage"] == 0.8
    assert "literature-derived" in item["limitations"][0]


def test_patient_forecasts_are_patient_local_at_4_and_8_weeks() -> None:
    patient = {"patient_id": "P1", "provenance": "measured", "assessments": [
        {"lems": 12.0, "provenance": "measured"},
        {"lems": 16.0, "provenance": "measured"},
    ]}
    result = patient_continuous_forecasts(patient)
    lems = result["lems"]
    assert lems["anchor"]["value"] == 16.0
    assert lems["anchor"]["eligible_patient_observations"] == 2
    assert [x["weeks_ahead"] for x in lems["forecasts"]] == [4, 8]
    assert all(x["ci_lower_80"] <= x["predicted_mean"] <= x["ci_upper_80"] for x in lems["forecasts"])
    assert lems["provenance"] == "prototype_assumption"
    assert lems["input_provenance"] == "measured"
    assert "not clinically calibrated" in lems["limitations"][1]


def test_insufficient_history_uses_explicit_assumed_anchor_without_inventing_history() -> None:
    result = patient_continuous_forecasts({"patient_id": "P0", "provenance": "measured", "assessments": []})
    assert result["lems"]["anchor"]["value"] == 0.0
    assert result["lems"]["anchor"]["kind"] == "configured_neutral_anchor_no_eligible_patient_value"
    assert result["lems"]["anchor"]["eligible_patient_observations"] == 0


def test_forecast_is_patient_local_deterministic_and_respects_score_limits() -> None:
    first = {"patient_id": "A", "provenance": "measured", "assessments": [{"lems": 18.0, "provenance": "measured"}]}
    other = {"patient_id": "B", "provenance": "measured", "assessments": [{"lems": 3.0, "provenance": "measured"}]}
    a1, a2 = patient_continuous_forecasts(first), patient_continuous_forecasts(first)
    b = patient_continuous_forecasts(other)
    assert a1 == a2
    assert a1["lems"]["forecasts"][0]["predicted_mean"] != b["lems"]["forecasts"][0]["predicted_mean"]
    assert all(0 <= x["ci_lower_80"] <= x["ci_upper_80"] <= 50 for x in a1["lems"]["forecasts"])
    assert all(x["ci_lower_80"] >= 0 for x in a1["walk_10m_speed_ms"]["forecasts"])


def test_wisci_ordinal_probabilities_sum_to_one_and_respect_boundaries() -> None:
    result = wisci_ordinal_forecast({"patient_id": "P20", "provenance": "simulated", "assessments": [
        {"wisci_ii": 20, "provenance": "simulated"}
    ]})
    for horizon in ("4", "8"):
        forecast = result["forecasts"][horizon]
        values = forecast["category_probabilities"]
        assert [x["category"] for x in values] == list(range(21))
        assert all(x["probability"] >= 0 for x in values)
        assert sum(x["probability"] for x in values) == pytest.approx(1.0)
        assert forecast["expected_score"] <= 20
        assert forecast["most_likely_category"] in range(21)
    assert result["provenance"] == "simulated"
    assert result["validation_status"] == "probability_math_tested_not_empirically_validated"


def test_a2_service_exposes_all_three_outputs_with_zero_cross_patient_reads() -> None:
    from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
    from src.ai.a2_service import A2Service

    result = A2Service(A2DataLoader(DEFAULT_DB_PATH)).prototype_prediction_outputs("EXOSTIM_S01")
    assert result["patient_id"] == "EXOSTIM_S01"
    assert result["condition"] == "sci"
    assert result["requires_clinician_signoff"] is True
    assert len(result["outcomes"]) == 7
    assert result["cross_patient_reads"] == 0
    assert set(result["day1_prior_predictive_bands"]) == {
        "lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii"
    }
    assert set(result["continuous_forecasts"]) == {
        "lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii"
    }
    assert len(result["wisci_ii_ordinal_forecast"]["forecasts"]["4"]["category_probabilities"]) == 21


def test_ui_schema_validates_actual_service_payload() -> None:
    from jsonschema import Draft202012Validator
    from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
    from src.ai.a2_service import A2Service

    root = Path(__file__).resolve().parents[1]
    schema = json.loads((root / "schema/a2_patient_progress.schema.json").read_text(encoding="utf-8-sig"))
    Draft202012Validator.check_schema(schema)
    payload = A2Service(A2DataLoader(DEFAULT_DB_PATH)).prototype_prediction_outputs("EXOSTIM_S01")
    errors = sorted(Draft202012Validator(schema).iter_errors(payload), key=lambda error: list(map(str, error.path)))
    assert not errors, "\n".join(f"{list(error.path)}: {error.message}" for error in errors)


def test_evidence_registry_and_coverage_are_aggregate_only() -> None:
    import csv
    root = Path(__file__).resolve().parents[1]
    registry = json.loads((root / "docs/evidence_registry.json").read_text(encoding="utf-8-sig"))
    assert "patients" not in registry
    assert registry["literature_discovery_records"]
    with (root / "docs/patient_output_coverage.csv").open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
    assert rows
    assert "patient_id" not in reader.fieldnames
    assert "latest_value" not in reader.fieldnames
    assert {"condition", "provenance", "outcome", "patients_with_eligible_measurements"}.issubset(reader.fieldnames)
