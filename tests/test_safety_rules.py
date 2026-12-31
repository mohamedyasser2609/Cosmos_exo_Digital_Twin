"""
Unit tests for M1-1: Clinical Contraindication, Crutch-Exo Screening & Safety-Flag Engine.
"""

from __future__ import annotations

import sqlite3

import pytest

from src.clinical.safety_rules import (
    PROJECT_ROOT,
    SCREENING_ITEMS,
    check_patient,
    evaluate_clearance,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
)


def _cleared_screening(**overrides: str) -> dict[str, str]:
    base = {item: "cleared" for item in SCREENING_ITEMS}
    base.update(overrides)
    return base


def test_missing_screening_never_clears_and_lists_missing_items():
    alerts = check_patient(profile={"patient_id": "TEST_NO_SCREENING", "condition": "sci"})
    assert len(alerts) == 1
    assert alerts[0]["id"] == "SCREENING_INCOMPLETE"
    assert alerts[0]["blocks_exoskeleton"] is True
    assert alerts[0]["title"] == "Screening incomplete, exo not cleared"
    assert set(alerts[0]["missing_items"]) == set(SCREENING_ITEMS)

    res = evaluate_clearance(profile={"patient_id": "TEST_NO_SCREENING", "condition": "sci"})
    assert res["clearance"]["level"] == "screening_incomplete"
    assert res["clearance"]["label"] == "Screening incomplete, exo not cleared"
    assert res["gait_status"] == "not recorded"
    assert res["telemetry_status"] == "not recorded"


def test_high_lems_does_not_bypass_missing_screening():
    res = evaluate_clearance(
        profile={"patient_id": "TEST_HIGH_LEMS", "condition": "sci"},
        latest_assessment={"lems": 50, "mas_score": 0.0},
    )
    assert res["clearance"]["level"] == "screening_incomplete"
    assert res["clearance"]["label"] == "Screening incomplete, exo not cleared"


def test_partial_unknown_screening_lists_only_missing_items():
    partial = _cleared_screening(arm_shoulder_strength="unknown", fall_risk="unknown")
    alerts = check_patient(profile={"patient_id": "TEST_PARTIAL", "screening": partial})
    assert [a["id"] for a in alerts] == ["SCREENING_INCOMPLETE"]
    assert alerts[0]["missing_items"] == ["arm_shoulder_strength", "fall_risk"]


@pytest.mark.parametrize(
    "item",
    [
        "arm_shoulder_strength",
        "shoulder_wrist_pain",
        "trunk_standing_balance",
        "range_of_motion",
        "blood_pressure_drop_on_standing",
        "fall_risk",
    ],
)
def test_crutch_exo_screening_contraindicated_blocks_exoskeleton(item: str):
    screening = _cleared_screening(**{item: "contraindicated"})
    res = evaluate_clearance(profile={"patient_id": f"TEST_{item.upper()}", "screening": screening})
    assert res["clearance"]["level"] == "hold"
    assert any(a["blocks_exoskeleton"] for a in res["alerts"])


def test_clean_patient_with_cleared_screening_triggers_zero_alerts():
    alerts = check_patient(
        profile={
            "patient_id": "TEST_01",
            "condition": "sci",
            "injury_level": "T10",
            "ais_grade": "D",
            "screening": _cleared_screening(),
        },
        latest_assessment={"mas_score": 1.5, "rpe": 13},
        gait_metrics={"symmetry_index": 8.0, "fatigue_drop_pct": 6.0},
        telemetry=[{"motor_temp_c": 44.0, "motor_current_a": 5.2, "error_code": "NONE"}],
        forecast_history=[
            {"actual": 0.35, "ci_lower_80": 0.30},
            {"actual": 0.38, "ci_lower_80": 0.33},
        ],
    )
    assert alerts == []


def test_contra_01_osteoporosis_blocks_exoskeleton():
    alerts = check_patient(
        profile={"severe_osteoporosis": True, "screening": _cleared_screening()}
    )
    assert len(alerts) == 1
    assert alerts[0]["id"] == "CONTRA_01"
    assert alerts[0]["severity"] == "block"
    assert alerts[0]["blocks_exoskeleton"] is True
    assert alerts[0]["source"] == "clinical_rule"


def test_contra_02_cardiovascular_instability_blocks():
    alerts = check_patient(
        profile={"severe_orthostatic_hypotension": True, "screening": _cleared_screening()}
    )
    assert [a["id"] for a in alerts] == ["CONTRA_02"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_03_pressure_injury_blocks():
    alerts = check_patient(
        profile={"unhealed_pressure_injury": True, "screening": _cleared_screening()}
    )
    assert [a["id"] for a in alerts] == ["CONTRA_03"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_04_fixed_contracture_blocks():
    alerts = check_patient(
        profile={"fixed_contracture": True, "screening": _cleared_screening()}
    )
    assert [a["id"] for a in alerts] == ["CONTRA_04"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_05_autonomic_dysreflexia_high_sci_sbp_rise():
    assert is_lesion_at_or_above_t6("C4") is True
    assert is_lesion_at_or_above_t6("T6") is True
    assert is_lesion_at_or_above_t6("T10") is False

    alerts_high = check_patient(
        profile={"injury_level": "T4", "sbp_rise_mmhg": 25.0, "screening": _cleared_screening()}
    )
    assert [a["id"] for a in alerts_high] == ["CONTRA_05"]
    assert alerts_high[0]["blocks_exoskeleton"] is True

    alerts_low = check_patient(
        profile={"injury_level": "T10", "sbp_rise_mmhg": 25.0, "screening": _cleared_screening()}
    )
    assert alerts_low == []


def test_flag_spasticity_mas_3_or_higher():
    alerts = check_patient(
        profile={"screening": _cleared_screening()},
        latest_assessment={"mas_score": 3.0},
    )
    assert [a["id"] for a in alerts] == ["FLAG_SPASTICITY"]
    assert alerts[0]["severity"] == "warning"
    assert alerts[0]["blocks_exoskeleton"] is False


def test_flag_asymmetry_over_15_pct():
    alerts = check_patient(
        profile={"screening": _cleared_screening()},
        gait_metrics={"stance_pct_l": 52.0, "stance_pct_r": 64.0},
    )
    assert [a["id"] for a in alerts] == ["FLAG_ASYMMETRY"]
    assert alerts[0]["severity"] == "warning"


def test_flag_fatigue_speed_drop_and_rpe():
    alerts_drop = check_patient(
        profile={"screening": _cleared_screening()},
        gait_metrics={"fatigue_drop_pct": 18.5},
    )
    assert [a["id"] for a in alerts_drop] == ["FLAG_FATIGUE"]

    alerts_rpe = check_patient(
        profile={"screening": _cleared_screening()},
        latest_assessment={"rpe": 17},
    )
    assert [a["id"] for a in alerts_rpe] == ["FLAG_FATIGUE"]


def test_flag_plateau_three_consecutive_sessions_below_ci():
    two_below = [
        {"actual": 0.25, "ci_lower_80": 0.30},
        {"actual": 0.26, "ci_lower_80": 0.31},
        {"actual": 0.35, "ci_lower_80": 0.32},
    ]
    assert check_patient(
        profile={"screening": _cleared_screening()}, forecast_history=two_below
    ) == []

    three_below = [
        {"actual": 0.35, "ci_lower_80": 0.30},
        {"actual": 0.28, "ci_lower_80": 0.32},
        {"actual": 0.29, "ci_lower_80": 0.34},
        {"actual": 0.30, "ci_lower_80": 0.35},
    ]
    alerts = check_patient(
        profile={"screening": _cleared_screening()}, forecast_history=three_below
    )
    assert [a["id"] for a in alerts] == ["FLAG_PLATEAU"]


def test_flag_actuator_thermal_current_and_error_code():
    alerts = check_patient(
        profile={"screening": _cleared_screening()},
        telemetry=[
            {"motor_temp_c": 50.0, "motor_current_a": 5.0, "error_code": "NONE"},
            {"motor_temp_c": 67.4, "motor_current_a": 13.2, "error_code": "WARN_THERMAL_DRIFT"},
        ],
    )
    assert len(alerts) == 1
    assert alerts[0]["id"] == "FLAG_ACTUATOR_THERMAL_CURRENT"
    assert alerts[0]["severity"] == "critical"
    assert alerts[0]["source"] == "simulated_hw_limit"
    assert alerts[0]["blocks_exoskeleton"] is True


def test_filter_safe_plans_blocks_exo_when_contraindicated():
    plans = [
        {"plan_id": "P1", "name": "Overground Exoskeleton 3x/wk", "uses_exoskeleton": True},
        {"plan_id": "P2", "name": "Seated Balance & Stretching", "uses_exoskeleton": False},
    ]
    alerts = check_patient(
        profile={"severe_osteoporosis": True, "screening": _cleared_screening()}
    )
    res = filter_safe_plans(plans, alerts)
    assert [p["plan_id"] for p in res["allowed_plans"]] == ["P2"]
    assert [p["plan_id"] for p in res["blocked_plans"]] == ["P1"]
    assert res["blocked_plans"][0]["blocked_by"] == ["CONTRA_01"]


def test_real_db_exostim_integration():
    db_path = PROJECT_ROOT / "data" / "exo_digital_twin.db"
    if not db_path.exists():
        pytest.skip("exo_digital_twin.db not present")
    con = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute(
        "SELECT * FROM v_sci_assessments WHERE provenance = 'measured' AND mas_score >= 3.0 LIMIT 1"
    ).fetchone()
    con.close()
    assert row is not None
    alerts = check_patient(latest_assessment=dict(row))
    assert any(a["id"] == "FLAG_SPASTICITY" for a in alerts)


def test_screening_demo_patients_isolated_from_db_and_show_required_states():
    from src.ui.data_access import (
        DEMO_SCREENING_LABEL,
        list_active_sci_patients,
        list_screening_demo_patients,
        load_single_sci_patient_bundle,
    )

    # Demo patients must not appear in the 42 DB patients or in SQLite
    active_ids = {p["patient_id"] for p in list_active_sci_patients()}
    assert active_ids.isdisjoint({"DEMO_CLEAR", "DEMO_BLOCKED", "DEMO_UNKNOWN"})
    assert {p["patient_id"] for p in list_screening_demo_patients()} == {
        "DEMO_CLEAR",
        "DEMO_BLOCKED",
        "DEMO_UNKNOWN",
    }

    b_clear = load_single_sci_patient_bundle("DEMO_CLEAR")
    assert b_clear["is_demo"] is True
    assert b_clear["demo_notice"] == DEMO_SCREENING_LABEL
    assert b_clear["clearance"] == {"level": "clear", "label": "CLEAR FOR EXOSKELETON"}
    assert b_clear["gait_status"] == "recorded"
    assert b_clear["telemetry_status"] == "recorded"
    assert b_clear["alerts"] == []

    b_blocked = load_single_sci_patient_bundle("DEMO_BLOCKED")
    assert b_blocked["is_demo"] is True
    assert b_blocked["demo_notice"] == DEMO_SCREENING_LABEL
    assert b_blocked["clearance"] == {"level": "hold", "label": "CLINICAL HOLD · EXO BLOCKED"}
    assert [a["id"] for a in b_blocked["alerts"]] == ["CONTRA_SCREENING_SHOULDER_WRIST_PAIN"]
    assert b_blocked["gait_status"] == "not recorded"
    assert b_blocked["telemetry_status"] == "not recorded"

    b_unknown = load_single_sci_patient_bundle("DEMO_UNKNOWN")
    assert b_unknown["is_demo"] is True
    assert b_unknown["demo_notice"] == DEMO_SCREENING_LABEL
    assert b_unknown["clearance"] == {
        "level": "screening_incomplete",
        "label": "Screening incomplete, exo not cleared",
    }
    assert [a["id"] for a in b_unknown["alerts"]] == ["SCREENING_INCOMPLETE"]
    assert b_unknown["alerts"][0]["missing_items"] == ["bone_density_fracture"]
    assert b_unknown["gait_status"] == "not recorded"
    assert b_unknown["telemetry_status"] == "not recorded"
