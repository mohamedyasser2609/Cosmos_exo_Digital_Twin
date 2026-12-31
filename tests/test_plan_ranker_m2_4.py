"""Tests for M2-4 five-plan SCI FITT catalog and AI4-first plan ranker."""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.ai.a2_data import DEFAULT_DB_PATH
from src.ai.a2_service import A2Service
from src.ai.plan_ranker import (
    PlanComparisonScore,
    SafetyContext,
    SciPlanRanker,
    load_sci_fitt_catalog,
)
from src.clinical.safety_rules import SCREENING_ITEMS


def _complete_measured_context(
    patient_id: str = "SYNTH_M2_4",
    *,
    profile_overrides: dict | None = None,
    assessment_overrides: dict | None = None,
    gait_overrides: dict | None = None,
    telemetry_overrides: list[dict] | None = None,
) -> SafetyContext:
    profile = {
        "patient_id": patient_id,
        "condition": "sci",
        "provenance": "measured",
        "injury_level": "T10",
        "screening": {item: "cleared" for item in SCREENING_ITEMS},
    }
    if profile_overrides:
        profile.update(profile_overrides)

    assessment = {
        "patient_id": patient_id,
        "provenance": "measured",
        "assessment_id": f"{patient_id}-assess",
        "mas_score": 1.5,
    }
    if assessment_overrides:
        assessment.update(assessment_overrides)

    gait = {
        "symmetry_index": 7.0,
        "fatigue_drop_pct": 5.0,
        "consecutive_below_ci": 0,
    }
    if gait_overrides:
        gait.update(gait_overrides)

    telemetry = telemetry_overrides or [
        {"motor_temp_c": 45.0, "motor_current_a": 6.0, "error_code": "NONE"}
    ]
    return SafetyContext(
        patient_id=patient_id,
        profile=profile,
        latest_assessment=assessment,
        gait_metrics=gait,
        telemetry=telemetry,
        forecast_history=None,
        provenance="measured",
        complete=True,
    )


def test_five_plan_sci_fitt_catalog_structure_and_no_invented_effects() -> None:
    plans = load_sci_fitt_catalog()
    assert len(plans) == 5
    assert [p["plan_id"] for p in plans] == [
        "SCI_PLAN_01",
        "SCI_PLAN_02",
        "SCI_PLAN_03",
        "SCI_PLAN_04",
        "SCI_PLAN_05",
    ]
    assert sum(1 for p in plans if p["uses_exoskeleton"]) == 4
    assert sum(1 for p in plans if not p["uses_exoskeleton"]) == 1
    assert all(p["plan_effects_available"] is False for p in plans)
    assert all(p["validated_8_week_effect"] is None for p in plans)


def test_missing_safety_inputs_fail_closed_before_ranking() -> None:
    ranker = SciPlanRanker()
    missing_gait = replace(_complete_measured_context(), gait_metrics=None)
    result = ranker.rank(missing_gait)

    assert result.safety_status == "unavailable"
    assert result.ranking_status == "blocked"
    assert result.plan_effects_available is False
    assert len(result.blocked_plans) == 5
    assert result.allowed_plans == ()
    assert result.ranked_plans == ()
    assert result.clinical_recommendation is False


def test_contraindication_blocks_exoskeleton_plans_first() -> None:
    ranker = SciPlanRanker()
    ctx = _complete_measured_context(
        profile_overrides={"injury_level": "C5", "sbp_rise_mmhg": 26.0}
    )
    result = ranker.rank(ctx)

    assert result.safety_status == "validated_by_ai4"
    assert any(alert["id"] == "CONTRA_05" for alert in result.safety_alerts)
    assert [p["plan_id"] for p in result.allowed_plans] == ["SCI_PLAN_05"]
    assert [p["plan_id"] for p in result.blocked_plans] == [
        "SCI_PLAN_01",
        "SCI_PLAN_02",
        "SCI_PLAN_03",
        "SCI_PLAN_04",
    ]
    assert result.ranking_status == "ranked_experimental"
    assert len(result.ranked_plans) == 1
    assert result.clinical_recommendation is False


def test_fatigue_and_spasticity_flags_attach_advisories_without_inventing_effects() -> None:
    ranker = SciPlanRanker()
    ctx = _complete_measured_context(
        assessment_overrides={"mas_score": 3.0},
        gait_overrides={"fatigue_drop_pct": 19.0},
    )
    result = ranker.rank(ctx)

    alert_ids = {alert["id"] for alert in result.safety_alerts}
    assert {"FLAG_SPASTICITY", "FLAG_FATIGUE"}.issubset(alert_ids)
    assert result.safety_status == "validated_by_ai4"
    assert len(result.allowed_plans) == 5
    assert result.ranking_status == "ranked_experimental"
    assert result.plan_effects_available is False
    assert len(result.ranked_plans) == 5
    assert "SCI_PLAN_02" in result.plan_advisories
    advisory_flags = {item["flag_id"] for item in result.plan_advisories["SCI_PLAN_02"]}
    assert advisory_flags == {"FLAG_SPASTICITY", "FLAG_FATIGUE"}


def test_explicit_comparable_scores_rank_only_ai4_allowed_plans() -> None:
    ranker = SciPlanRanker()
    ctx = _complete_measured_context(profile_overrides={"severe_osteoporosis": True})
    scores = {
        "SCI_PLAN_01": PlanComparisonScore(
            99.0, "test score", "points", "higher", "heuristic", "synthetic-fixture"
        ),
        "SCI_PLAN_05": PlanComparisonScore(
            5.0, "test score", "points", "higher", "heuristic", "synthetic-fixture"
        ),
    }
    result = ranker.rank(ctx, scores=scores)

    assert result.safety_status == "validated_by_ai4"
    assert result.ranking_status == "ranked_experimental"
    assert [item["plan"]["plan_id"] for item in result.ranked_plans] == ["SCI_PLAN_05"]
    assert result.clinical_recommendation is False


def test_tagged_simulated_inputs_produce_ranked_safe_fitt_with_signoff() -> None:
    base = _complete_measured_context("SIM_M2_4")
    profile = {**base.profile, "provenance": "simulated"}
    assessment = {**base.latest_assessment, "provenance": "simulated"}
    context = replace(
        base, profile=profile, latest_assessment=assessment, provenance="simulated",
        gait_metrics={**base.gait_metrics, "provenance": "simulated"},
        telemetry=[{**base.telemetry[0], "provenance": "simulated"}],
    )
    result = SciPlanRanker().rank(context).to_dict()
    assert result["safety_status"] == "validated_by_ai4"
    assert result["ranking_status"] == "ranked_experimental"
    assert len(result["ranked_plans"]) == 5
    assert all(item["requires_clinician_signoff"] for item in result["ranked_plans"])
    assert result["clinician_signoff_required"] is True


def test_service_exposes_catalog_and_fails_closed_for_exostim_without_telemetry() -> None:
    if not DEFAULT_DB_PATH.is_file() or DEFAULT_DB_PATH.stat().st_size == 0:
        pytest.skip("populated database not present")

    service = A2Service()
    assert len(service.get_sci_fitt_catalog()) == 5

    res = service.rank_sci_plans("EXOSTIM_S01")
    assert res["safety_status"] == "unavailable"
    assert res["ranking_status"] == "blocked"
    assert res["ranked_plans"] == ()
    assert res["clinical_recommendation"] is False
