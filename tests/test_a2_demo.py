"""Tests for the executable A2 measured-SCI demonstration."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_a2_demo import (
    DEFAULT_JSON_OUT,
    DEFAULT_MD_OUT,
    run_demo,
)
from src.ai.a2_data import DEFAULT_DB_PATH


def test_executable_a2_demo_runs_on_measured_db_and_produces_outputs(
    tmp_path: Path,
) -> None:
    if not DEFAULT_DB_PATH.is_file() or DEFAULT_DB_PATH.stat().st_size == 0:
        pytest.skip("populated database not present")

    json_out = tmp_path / "a2_demo_output.json"
    md_out = tmp_path / "a2_demo_report.md"
    payload = run_demo(
        database=DEFAULT_DB_PATH,
        json_out=json_out,
        md_out=md_out,
    )

    assert json_out.is_file()
    assert md_out.is_file()
    persisted = json.loads(json_out.read_text(encoding="utf-8"))
    assert persisted == json.loads(json.dumps(payload))

    assert payload["demo_metadata"]["measured_only_cohort"] is True
    assert payload["demo_metadata"]["simulated_data_used_as_clinical_evidence"] is False
    assert payload["demo_metadata"]["clinical_validity_claimed"] is False
    assert payload["measured_cohort_analysis"]["measured_sci_patients_analyzed"] == 27

    s01_fc = payload["forecasts"]["EXOSTIM_S01_lems_next_visit"]
    assert s01_fc["status"] == "available_research_only"
    assert s01_fc["prediction_interval"]["nominal_level"] == 0.80
    assert s01_fc["prediction_interval"]["lower"] < s01_fc["point_estimate"]
    assert s01_fc["point_estimate"] < s01_fc["prediction_interval"]["upper"]

    cal_fc = payload["forecasts"]["EXOSTIM_S01_lems_calendar_6w"]
    assert cal_fc["status"] == "unavailable"
    assert cal_fc["reason_code"] == "calendar_time_model_or_dates_unavailable"

    assert payload["mcid_and_plateau"]["mcid_s01_lems_baseline_to_followup"]["status"] == "meaningful_improvement"
    assert payload["mcid_and_plateau"]["mcid_s11_lems_baseline_to_followup"]["status"] == "no_change"
    assert payload["mcid_and_plateau"]["mcid_s11_10mwt_baseline_to_followup"]["status"] == "ambiguous_zero"
    assert payload["mcid_and_plateau"]["day1_80_prior_band"]["status"] == "unavailable"

    safety = payload["safety_and_plan_ranking"]
    assert safety["rejected_incomplete_measured_db_case"]["safety_status"] == "unavailable"
    assert safety["rejected_incomplete_measured_db_case"]["ranking_status"] == "blocked"
    assert safety["real_db_spasticity_flag_s15"]["alerts"][0]["id"] == "FLAG_SPASTICITY"
    contra_res = safety["caller_supplied_contraindication_gate_check_s04"]["result"]
    assert contra_res["safety_status"] == "validated_by_ai4"
    assert contra_res["allowed_plans"]
    assert [p["plan_id"] for p in contra_res["allowed_plans"]] == ["SCI_PLAN_05"]
    assert contra_res["ranking_status"] == "unavailable"
    assert contra_res["clinical_recommendation"] is False

    report_text = md_out.read_text(encoding="utf-8")
    assert "A2 Executable Demonstration Report" in report_text
    assert "80% Prediction Interval" in report_text


def test_persisted_demo_artifacts_exist_and_match_schema() -> None:
    if not DEFAULT_DB_PATH.is_file() or DEFAULT_DB_PATH.stat().st_size == 0:
        pytest.skip("populated database not present")
    assert DEFAULT_JSON_OUT.is_file()
    assert DEFAULT_MD_OUT.is_file()
    data = json.loads(DEFAULT_JSON_OUT.read_text(encoding="utf-8"))
    assert data["demo_metadata"]["measured_only_cohort"] is True
