"""Unit tests for M5-3 actuator thermal, current, and wear Joint Health Scorer."""

import pandas as pd

from src.maintenance.motor_health import (
    DEGRADATION_CSV_PATH,
    JOINT_NAMES,
    MODEL_OUT_PATH,
    fit_and_save_motor_model,
    load_motor_model,
    score_joint_health,
)
from src.maintenance.simulate_scenarios import (
    make_asymmetry,
    make_fatigue,
    make_normal_walk,
    make_thermal,
)

EXPECTED_RESULT_KEYS = {
    "score",
    "status",
    "wear_pct",
    "thermal_pct",
    "current_pct",
    "peak_temp_c",
    "peak_current_a",
    "basis",
    "vibration_imputed",
    "safety_ceiling_applied",
    "unsafe_error_codes",
}


def test_scores_within_0_100_and_input_dataframe_unchanged():
    # Verify scores stay in [0, 100], all 10 keys exist, and the input DataFrame is never mutated
    df = make_normal_walk()
    snapshot = df.copy(deep=True)

    res = score_joint_health(df)
    pd.testing.assert_frame_equal(df, snapshot)

    assert tuple(res.keys()) == JOINT_NAMES
    for joint in JOINT_NAMES:
        j_res = res[joint]
        assert set(j_res.keys()) == EXPECTED_RESULT_KEYS
        assert 0.0 <= j_res["score"] <= 100.0
        assert j_res["basis"] == "shared_device_telemetry"
        assert j_res["vibration_imputed"] is True

    # Also check extreme out-of-range inputs stay clamped inside [0, 100]
    extreme_df = pd.DataFrame([{"motor_temp_c": 150.0, "motor_current_a": 40.0, "vibration_rms": 9.0}])
    extreme_res = score_joint_health(extreme_df)
    assert 0.0 <= extreme_res["hip_l"]["score"] <= 100.0
    assert extreme_res["hip_l"]["vibration_imputed"] is False


def test_normal_asymmetry_and_fatigue_score_85_to_100():
    # Verify normal, asymmetry, and fatigue bouts each score in 85..100% (Healthy hardware)
    for builder in (make_normal_walk, make_asymmetry, make_fatigue):
        res = score_joint_health(builder())
        for joint in JOINT_NAMES:
            assert 85.0 <= res[joint]["score"] <= 100.0
            assert res[joint]["status"] == "Healthy"


def test_thermal_scenario_scores_below_40_critical():
    # Verify thermal ramp (39 -> 70 C) drops below 40% with status Critical
    res = score_joint_health(make_thermal())
    for joint in JOINT_NAMES:
        assert res[joint]["score"] < 40.0
        assert res[joint]["status"] == "Critical"
        assert res[joint]["safety_ceiling_applied"] is True


def test_unsafe_error_code_triggers_critical():
    # Verify an unsafe hardware error_code forces Critical status (< 40%) even at normal temp/current
    df = make_normal_walk().copy()
    df.loc[df.index[-1], "error_code"] = "ERR_ENCODER_SLIP"

    res = score_joint_health(df)
    for joint in JOINT_NAMES:
        assert res[joint]["score"] < 40.0
        assert res[joint]["status"] == "Critical"
        assert res[joint]["safety_ceiling_applied"] is True


def test_per_joint_inputs_override_shared_telemetry():
    # Verify optional per_joint inputs override only that joint and set basis="per_joint"
    df = make_normal_walk()
    res = score_joint_health(
        df,
        per_joint={"knee_r": {"motor_temp_c": 69.0, "motor_current_a": 11.5}},
    )

    assert res["knee_r"]["basis"] == "per_joint"
    assert res["knee_r"]["score"] < 40.0
    assert res["knee_r"]["status"] == "Critical"

    for other_joint in ("hip_l", "hip_r", "knee_l"):
        assert res[other_joint]["basis"] == "shared_device_telemetry"
        assert res[other_joint]["score"] >= 85.0
        assert res[other_joint]["status"] == "Healthy"


def test_scorer_and_saved_model_are_deterministic():
    # Verify saved model artifact exists and repeated scoring produces identical results
    fit_and_save_motor_model()
    assert MODEL_OUT_PATH.exists()

    bundle = load_motor_model()
    assert "model" in bundle and "healthy_medians" in bundle

    df = make_normal_walk()
    res1 = score_joint_health(df)
    res2 = score_joint_health(df)
    assert res1 == res2


def test_mean_score_decreases_across_four_bench_degradation_segments():
    # Verify mean health score strictly decreases across 0-360, 362-418, 420-528, and 530-598 h
    bundle = load_motor_model()
    bench_df = pd.read_csv(DEGRADATION_CSV_PATH)
    scores = [
        score_joint_health(bench_df.iloc[[i]], model_bundle=bundle)["hip_l"]["score"]
        for i in range(len(bench_df))
    ]
    bench_df = bench_df.assign(health_score=scores)

    mean_0_360 = float(bench_df[bench_df["operating_hours"] <= 360.0]["health_score"].mean())
    mean_362_418 = float(
        bench_df[(bench_df["operating_hours"] >= 362.0) & (bench_df["operating_hours"] <= 418.0)]["health_score"].mean()
    )
    mean_420_528 = float(
        bench_df[(bench_df["operating_hours"] >= 420.0) & (bench_df["operating_hours"] <= 528.0)]["health_score"].mean()
    )
    mean_530_598 = float(bench_df[bench_df["operating_hours"] >= 530.0]["health_score"].mean())

    assert mean_0_360 > mean_362_418 > mean_420_528 > mean_530_598


def test_unsafe_error_codes_field_and_unchanged_scores():
    # Verify unsafe_error_codes reports distinct codes cleanly without changing scores
    therm_res = score_joint_health(make_thermal())
    assert therm_res["hip_l"]["unsafe_error_codes"] == []
    assert therm_res["hip_l"]["score"] == 0.0

    df_warn = make_normal_walk().copy()
    df_warn.loc[df_warn.index[-5:], "error_code"] = "WARN_THERMAL_DRIFT"
    warn_res = score_joint_health(df_warn)
    assert warn_res["hip_l"]["unsafe_error_codes"] == ["WARN_THERMAL_DRIFT"]
    assert warn_res["hip_l"]["score"] == 0.0
    assert warn_res["hip_l"]["status"] == "Critical"
