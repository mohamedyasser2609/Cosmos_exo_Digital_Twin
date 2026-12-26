"""Cross-module integration tests for A2 (M2-1..M2-6), AI4 safety, and AI5 schema readiness."""

from __future__ import annotations

import json
import sqlite3

import pytest

from src.ai.a2_data import DEFAULT_DB_PATH, UnknownPatientError
from src.ai.a2_evaluation import evaluate_leave_one_patient_out
from src.ai.a2_service import A2Service
from src.ai.build_priors import (
    DEFAULT_PRIORS_OUTPUT,
    load_active_reviewed_evidence,
    load_clean_priors,
    lookup_keyed_prior,
)
from src.ai.forecaster import PatientIsolatedForecaster
from src.ai.plan_ranker import SafetyContext, SciPlanRanker
from src.clinical.mcid import build_day1_80_prior_band, compare_sci_mcid


def _has_populated_db() -> bool:
    return DEFAULT_DB_PATH.is_file() and DEFAULT_DB_PATH.stat().st_size > 0


def test_end_to_end_a2_interfaces_produce_serializable_ai5_ready_payloads() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    service = A2Service()
    forecaster = PatientIsolatedForecaster()
    priors = load_clean_priors(DEFAULT_PRIORS_OUTPUT)

    # M2-1: Clean registry and keyed lookup
    assert load_active_reviewed_evidence(DEFAULT_PRIORS_OUTPUT) == {}
    keyed_slot = lookup_keyed_prior(
        priors, ais_grade="D", outcome="lems", plan_id="SCI_PLAN_04"
    )
    assert keyed_slot["status"] == "cohort_aggregate_reference"
    assert keyed_slot["active_prior_eligible"] is False
    assert keyed_slot["observation_noise_variance"] is None

    # M2-2: MCID + evidence-gated Day-1 band on EXOSTIM_S01 (24 -> 34 LEMS)
    mcid_res = compare_sci_mcid("lems", 24.0, 34.0, patient_id="EXOSTIM_S01").to_dict()
    day1_band = build_day1_80_prior_band(None, None).to_dict()
    assert mcid_res["status"] == "meaningful_improvement"
    assert day1_band["status"] == "unavailable"

    # M2-3: Next-visit forecast (research-only) and blocked 4-8w calendar forecast
    next_visit = forecaster.forecast_next_visit(
        "EXOSTIM_S01", "lems", origin_stage="interim"
    )
    calendar_blocked = forecaster.forecast_calendar_weeks("EXOSTIM_S01", "lems", 6)
    assert next_visit["status"] == "unavailable"
    assert next_visit["reason_code"] == "no_independent_prior_and_noise_evidence_configured"
    assert next_visit["limitations"]
    assert calendar_blocked["status"] == "unavailable"
    assert calendar_blocked["reason_code"] == "calendar_time_model_or_dates_unavailable"

    # M2-4: Service catalog & fail-closed ranking without gait/telemetry
    catalog = service.get_sci_fitt_catalog()
    assert len(catalog) == 5
    plan_res = service.rank_sci_plans("EXOSTIM_S01")
    assert plan_res["safety_status"] == "unavailable"
    assert plan_res["ranking_status"] == "blocked"
    assert plan_res["clinical_recommendation"] is False
    assert plan_res["clinician_signoff_required"] is True

    # Verify AI5 handoff bundle is strictly JSON-serializable and maps to schema fields
    ai5_handoff = {
        "patient_id": "EXOSTIM_S01",
        "condition": "sci",
        "provenance": next_visit["input_provenance"],
        "model_prediction_row": {
            "patient_id": next_visit["patient_id"],
            "model_name": next_visit["model_version"],
            "target_metric": next_visit["target_field"],
            "horizon_weeks": next_visit["horizon_weeks"],
            "predicted_mean": next_visit["point_estimate"],
            "ci_lower_80": (next_visit["prediction_interval"] or {}).get("lower"),
            "ci_upper_80": (next_visit["prediction_interval"] or {}).get("upper"),
            "evidence_refs": list(next_visit["evidence_refs"]),
            "unavailable_reason": next_visit["reason_code"],
            "provenance": "calculated",
        },
        "mcid": mcid_res,
        "day1_prior_band": day1_band,
        "calendar_forecast": calendar_blocked,
        "plan_ranking": plan_res,
        "priors_keyed_slot": keyed_slot,
        "clinician_status": "pending_review",
    }
    encoded = json.dumps(ai5_handoff)
    decoded = json.loads(encoded)
    assert decoded["model_prediction_row"]["ci_lower_80"] is None
    assert decoded["model_prediction_row"]["ci_upper_80"] is None
    assert decoded["model_prediction_row"]["unavailable_reason"] == "no_independent_prior_and_noise_evidence_configured"
    assert decoded["plan_ranking"]["clinical_recommendation"] is False


def test_a2_service_integrates_with_ai4_using_real_db_patient_and_telemetry() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    con = sqlite3.connect(f"{DEFAULT_DB_PATH.resolve().as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        fault_telem = [
            dict(row)
            for row in con.execute(
                "SELECT motor_temp_c, motor_current_a, error_code "
                "FROM exoskeleton_telemetry WHERE error_code != 'NONE' LIMIT 3"
            ).fetchall()
        ]
    finally:
        con.close()
    assert fault_telem

    service = A2Service()
    trajectory = service.outcome_trajectory("EXOSTIM_S01", "lems")
    latest_assessment_id = next(
        row for row in trajectory["trajectory"] if row["assessment_stage"] == "followup"
    )
    # Use exact latest DB assessment_id via loader for SafetyContext verification
    loaded = service._preparer.loader.load_patient("EXOSTIM_S01")
    latest_record = loaded.assessments[-1]

    ctx = SafetyContext(
        patient_id="EXOSTIM_S01",
        profile=dict(loaded.profile),
        latest_assessment=dict(latest_record),
        gait_metrics={
            "symmetry_index": 8.0,
            "fatigue_drop_pct": 18.0,  # triggers FLAG_FATIGUE
            "consecutive_below_ci": 0,
        },
        telemetry=fault_telem,  # triggers FLAG_ACTUATOR_THERMAL_CURRENT
        forecast_history=None,
        provenance="measured",
        complete=True,
    )
    res = service.rank_sci_plans("EXOSTIM_S01", safety_context=ctx)

    alert_ids = {alert["id"] for alert in res["safety_alerts"]}
    assert res["safety_status"] == "validated_by_ai4"
    assert "FLAG_ACTUATOR_THERMAL_CURRENT" in alert_ids
    assert "FLAG_FATIGUE" in alert_ids
    assert [p["plan_id"] for p in res["allowed_plans"]] == ["SCI_PLAN_05"]
    assert len(res["blocked_plans"]) == 4
    assert res["ranking_status"] == "ranked_experimental"
    assert len(res["ranked_plans"]) == 1
    assert res["clinical_recommendation"] is False
    assert res["clinician_signoff_required"] is True
    assert "SCI_PLAN_05" in res["plan_advisories"]


def test_a2_ai4_contraindication_on_high_sci_db_profile_blocks_exoskeleton() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    service = A2Service()
    loaded = service._preparer.loader.load_patient("EXOSTIM_S04")
    assert loaded.profile["injury_level"] == "T4"

    # Merge clinician-observed SBP rise onto DB profile to test CONTRA_05 end-to-end
    profile = dict(loaded.profile)
    profile["sbp_rise_mmhg"] = 25.0
    ctx = SafetyContext(
        patient_id="EXOSTIM_S04",
        profile=profile,
        latest_assessment=dict(loaded.assessments[-1]),
        gait_metrics={
            "symmetry_index": 5.0,
            "fatigue_drop_pct": 4.0,
            "consecutive_below_ci": 0,
        },
        telemetry=[{"motor_temp_c": 42.0, "motor_current_a": 4.5, "error_code": "NONE"}],
        forecast_history=None,
        provenance="measured",
        complete=True,
    )
    res = SciPlanRanker().rank(ctx).to_dict()

    assert res["safety_status"] == "validated_by_ai4"
    assert any(a["id"] == "CONTRA_05" for a in res["safety_alerts"])
    assert [p["plan_id"] for p in res["allowed_plans"]] == ["SCI_PLAN_05"]
    assert len(res["blocked_plans"]) == 4
    assert res["ranking_status"] == "ranked_experimental"
    assert res["clinical_recommendation"] is False


def test_a2_ai4_plateau_adapter_integrates_via_service() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    service = A2Service()
    history = [
        {
            "patient_id": "EXOSTIM_S01",
            "target_field": "walk_10m_speed_ms",
            "input_provenance": "measured",
            "interval_type": "posterior_predictive",
            "nominal_level": 0.80,
            "actual": 0.18,
            "ci_lower_80": 0.24,
        }
        for _ in range(3)
    ]
    plateau = service.assess_plateau("EXOSTIM_S01", "walk_10m_speed_ms", history)
    assert plateau["status"] == "ai4_flag_present"
    assert plateau["source"] == "AI4"
    assert plateau["ai4_alerts"][0]["id"] == "FLAG_PLATEAU"
    assert plateau["clinician_review_required"] is True


def test_a2_integration_guards_reject_stroke_and_non_sci_evaluation() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    service = A2Service()
    with pytest.raises(UnknownPatientError):
        service.forecast("SIM_P001", "lems")
    with pytest.raises(ValueError, match="SCI-only"):
        evaluate_leave_one_patient_out((), "lems", service._forecaster, disease="stroke")
