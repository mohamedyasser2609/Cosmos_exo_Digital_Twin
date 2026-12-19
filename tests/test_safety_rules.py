"""
Unit tests for M1-1: Clinical Contraindication & Configurable Safety-Flag Engine.
Verifies all 5 CONTRA_01..05 blocking rules, all 5 FLAG_* warning/critical rules,
clean normal patient behavior, AI 4 -> AI 2 plan filtering, and SQLite DB integration.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.clinical.safety_rules import (
    PROJECT_ROOT,
    check_patient,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
)


def test_clean_patient_triggers_zero_alerts():
    alerts = check_patient(
        profile={"patient_id": "TEST_01", "condition": "sci", "injury_level": "T10", "ais_grade": "D"},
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
    alerts = check_patient(profile={"severe_osteoporosis": True})
    assert len(alerts) == 1
    assert alerts[0]["id"] == "CONTRA_01"
    assert alerts[0]["severity"] == "block"
    assert alerts[0]["blocks_exoskeleton"] is True
    assert alerts[0]["source"] == "clinical_rule"


def test_contra_02_cardiovascular_instability_blocks():
    alerts = check_patient(profile={"severe_orthostatic_hypotension": True})
    assert [a["id"] for a in alerts] == ["CONTRA_02"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_03_pressure_injury_blocks():
    alerts = check_patient(profile={"unhealed_pressure_injury": True})
    assert [a["id"] for a in alerts] == ["CONTRA_03"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_04_fixed_contracture_blocks():
    alerts = check_patient(profile={"fixed_contracture": True})
    assert [a["id"] for a in alerts] == ["CONTRA_04"]
    assert alerts[0]["blocks_exoskeleton"] is True


def test_contra_05_autonomic_dysreflexia_high_sci_sbp_rise():
    assert is_lesion_at_or_above_t6("C4") is True
    assert is_lesion_at_or_above_t6("T6") is True
    assert is_lesion_at_or_above_t6("T10") is False

    # T4 (>= T6) with +25 mmHg systolic rise must block
    alerts_high = check_patient(profile={"injury_level": "T4", "sbp_rise_mmhg": 25.0})
    assert [a["id"] for a in alerts_high] == ["CONTRA_05"]
    assert alerts_high[0]["blocks_exoskeleton"] is True

    # T10 (< T6) without explicit AD flag does not trigger automatic T6 rule
    alerts_low = check_patient(profile={"injury_level": "T10", "sbp_rise_mmhg": 25.0})
    assert alerts_low == []


def test_flag_spasticity_mas_3_or_higher():
    alerts = check_patient(latest_assessment={"mas_score": 3.0})
    assert [a["id"] for a in alerts] == ["FLAG_SPASTICITY"]
    assert alerts[0]["severity"] == "warning"
    assert alerts[0]["blocks_exoskeleton"] is False


def test_flag_asymmetry_over_15_pct():
    alerts = check_patient(gait_metrics={"stance_pct_l": 52.0, "stance_pct_r": 64.0})
    assert [a["id"] for a in alerts] == ["FLAG_ASYMMETRY"]
    assert alerts[0]["severity"] == "warning"


def test_flag_fatigue_speed_drop_and_rpe():
    alerts_drop = check_patient(gait_metrics={"fatigue_drop_pct": 18.5})
    assert [a["id"] for a in alerts_drop] == ["FLAG_FATIGUE"]

    alerts_rpe = check_patient(latest_assessment={"rpe": 17})
    assert [a["id"] for a in alerts_rpe] == ["FLAG_FATIGUE"]


def test_flag_plateau_three_consecutive_sessions_below_ci():
    # Only 2 consecutive below -> no plateau flag
    two_below = [
        {"actual": 0.25, "ci_lower_80": 0.30},
        {"actual": 0.26, "ci_lower_80": 0.31},
        {"actual": 0.35, "ci_lower_80": 0.32},
    ]
    assert check_patient(forecast_history=two_below) == []

    # 3 consecutive below -> triggers FLAG_PLATEAU
    three_below = [
        {"actual": 0.35, "ci_lower_80": 0.30},
        {"actual": 0.28, "ci_lower_80": 0.32},
        {"actual": 0.29, "ci_lower_80": 0.34},
        {"actual": 0.30, "ci_lower_80": 0.35},
    ]
    alerts = check_patient(forecast_history=three_below)
    assert [a["id"] for a in alerts] == ["FLAG_PLATEAU"]


def test_flag_actuator_thermal_current_and_error_code():
    alerts = check_patient(
        telemetry=[
            {"motor_temp_c": 50.0, "motor_current_a": 5.0, "error_code": "NONE"},
            {"motor_temp_c": 67.4, "motor_current_a": 13.2, "error_code": "WARN_THERMAL_DRIFT"},
        ]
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
    alerts = check_patient(profile={"severe_osteoporosis": True})
    res = filter_safe_plans(plans, alerts)
    assert [p["plan_id"] for p in res["allowed_plans"]] == ["P2"]
    assert [p["plan_id"] for p in res["blocked_plans"]] == ["P1"]
    assert res["blocked_plans"][0]["blocked_by"] == ["CONTRA_01"]


def test_real_db_exostim_integration():
    from src.ai.a2_data import DEFAULT_DB_PATH

    db_path = DEFAULT_DB_PATH
    if not db_path.is_file() or db_path.stat().st_size == 0:
        pytest.skip("populated exo_digital_twin.db not present")
    con = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    # Find any real EXOSTIM assessment with MAS >= 3.0
    row = con.execute(
        "SELECT * FROM v_sci_assessments WHERE provenance = 'measured' AND mas_score >= 3.0 LIMIT 1"
    ).fetchone()
    con.close()
    assert row is not None
    alerts = check_patient(latest_assessment=dict(row))
    assert any(a["id"] == "FLAG_SPASTICITY" for a in alerts)
