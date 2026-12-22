"""
M5-3 · Exoskeleton Actuator Thermal, Current & Wear Joint Health Scorer (AI 3).

NOTE ON CURRENT DATA GRANULARITY:
Both data/simulated/actuator_degradation.csv and the 50 Hz gait telemetry files
contain a single shared device-level motor_temp_c and motor_current_a stream rather
than four separate per-actuator streams. Therefore, with the current dataset, the
four returned joint health dictionaries (hip_l, hip_r, knee_l, knee_r) have identical
scores and carry basis="shared_device_telemetry", unless optional per_joint overrides
are explicitly passed (which set basis="per_joint" for each overridden joint).
"""

import sys
from pathlib import Path
from typing import Any, Mapping

import joblib
import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import IsolationForest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.contracts.schemas import HardwareHealth

# Project paths for reference bench wear data, hardware limits YAML, and saved model
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEGRADATION_CSV_PATH = PROJECT_ROOT / "data" / "simulated" / "actuator_degradation.csv"
LIMITS_YAML_PATH = PROJECT_ROOT / "config" / "device_limits.yaml"
SCENARIOS_DIR = PROJECT_ROOT / "data" / "simulated" / "scenarios"
MODEL_OUT_PATH = PROJECT_ROOT / "models" / "motor_if.joblib"

# Four exoskeleton lower-limb actuated joints
JOINT_NAMES = ("hip_l", "hip_r", "knee_l", "knee_r")
WEAR_FEATURES = ["vibration_rms", "motor_current_a", "motor_temp_c"]

# ---------------------------------------------------------------------------
# DEMO HEURISTICS (NOT CLINICALLY OR OEM VALIDATED):
# Every weight, piecewise anchor, and status threshold below is a prototype
# engineering heuristic calibrated on simulated bench data until Cosmos Bionics
# supplies official OEM actuator wear curves.
# ---------------------------------------------------------------------------

# IsolationForest training window and hyperparameters (normal bench hours 0..360 h)
NORMAL_HOURS_MAX = 360.0
IF_CONTAMINATION = 0.05
IF_RANDOM_STATE = 42

# Wear score anchors mapping IsolationForest decision_function -> 0..100%:
# - WEAR_DECISION_LOW_0 (-0.14): calibrated from degraded bench rows 210..299
#   (operating_hours 420..598 h in actuator_degradation.csv, where decision_function ~ -0.144)
# - WEAR_DECISION_MID_70 (0.00): calibrated at the IsolationForest(contamination=0.05)
#   anomaly boundary on normal bench rows 0..180 (operating_hours 0..360 h)
# - WEAR_DECISION_HIGH_100 (+0.12): calibrated from the inlier mean/median (+0.115..+0.12)
#   of normal bench rows 0..180 (operating_hours 0..360 h)
WEAR_DECISION_ANCHORS = [-0.14, 0.00, 0.12]
WEAR_PCT_ANCHORS = [0.0, 70.0, 100.0]

# Thermal margin anchors (motor_temp_max_c = 65.0 C comes from config/device_limits.yaml)
TEMP_IDEAL_MAX_C = 40.0
TEMP_OVERLIMIT_SPAN_C = 5.0
THERMAL_PCT_IDEAL = 100.0
THERMAL_PCT_AT_LIMIT = 25.0
THERMAL_PCT_ZERO = 0.0

# Current margin anchors (motor_current_peak_a = 12.0 A comes from config/device_limits.yaml)
CURRENT_IDEAL_MAX_A = 4.8
CURRENT_OVERLIMIT_SPAN_A = 2.0
CURRENT_PCT_IDEAL = 100.0
CURRENT_PCT_AT_LIMIT = 25.0
CURRENT_PCT_ZERO = 0.0

# Component blend weights (must sum to 1.0) and over-limit safety ceiling multiplier
WEIGHT_WEAR = 0.40
WEIGHT_THERMAL = 0.35
WEIGHT_CURRENT = 0.25
SAFETY_CEILING_MULTIPLIER = 1.2

# Joint health status tier cutoffs (0..100%)
TIER_HEALTHY_MIN = 75.0
TIER_INSPECT_MIN = 40.0


def load_hardware_limits(limits_path: Path = LIMITS_YAML_PATH) -> dict[str, Any]:
    """Read hardware temperature, current, and error-code limits from device_limits.yaml."""
    # Parse YAML configuration without hardcoding safety thresholds
    raw = yaml.safe_load(limits_path.read_text(encoding="utf-8"))
    return dict(raw.get("hardware_limits", {}))


def fit_and_save_motor_model(
    csv_path: Path = DEGRADATION_CSV_PATH,
    model_path: Path = MODEL_OUT_PATH,
) -> dict[str, Any]:
    """Fit IsolationForest on 0-360 h normal bench rows and save model + healthy medians."""
    # Load bench degradation trace and isolate the 0..360 h normal baseline rows
    df = pd.read_csv(csv_path)
    normal_df = df[df["operating_hours"] <= NORMAL_HOURS_MAX]

    # Record healthy 0..360 h medians for one-sided upward clamping and vibration imputation
    healthy_medians = {
        col: float(normal_df[col].median())
        for col in WEAR_FEATURES
    }

    # Fit IsolationForest on the three physical wear columns
    iso_model = IsolationForest(
        contamination=IF_CONTAMINATION,
        random_state=IF_RANDOM_STATE,
    )
    iso_model.fit(normal_df[WEAR_FEATURES])

    # Save model and healthy medians together in models/motor_if.joblib
    bundle = {
        "model": iso_model,
        "healthy_medians": healthy_medians,
        "feature_names": WEAR_FEATURES,
        "normal_hours_max": NORMAL_HOURS_MAX,
    }
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, model_path)
    return bundle


def load_motor_model(model_path: Path = MODEL_OUT_PATH) -> dict[str, Any]:
    """Load models/motor_if.joblib if present, otherwise fit and save it first."""
    # Auto-fit on first call if the saved joblib artifact does not exist yet
    if model_path.exists():
        return joblib.load(model_path)
    return fit_and_save_motor_model(model_path=model_path)


def _peak_from_value(val: Any) -> float:
    """Return the maximum float from a scalar, list, numpy array, or pandas Series."""
    # Convert scalars or 1-D sequences cleanly to their peak (max) float value
    arr = np.asarray(val, dtype=np.float64).ravel()
    return float(np.nanmax(arr))


def _extract_unsafe_error_codes(values: Any, safe_codes: set[str]) -> list[str]:
    """Return sorted distinct error_code strings outside the safe_error_codes set."""
    # Treat None or NaN as empty/safe; collect stripped codes that are not in safe_codes
    if values is None:
        return []
    items = [values] if isinstance(values, str) else list(pd.Series(values).dropna())
    found = {
        str(item).strip()
        for item in items
        if str(item).strip().upper() not in safe_codes
    }
    return sorted(found)


def _has_unsafe_error_code(values: Any, safe_codes: set[str]) -> bool:
    """Return True if any error_code entry is outside the safe_error_codes set."""
    return bool(_extract_unsafe_error_codes(values, safe_codes))


def _score_single_actuator(
    peak_temp_c: float,
    peak_current_a: float,
    peak_vibration_rms: float | None,
    unsafe_error_codes: list[str],
    basis: str,
    model_bundle: Mapping[str, Any],
    hw_limits: Mapping[str, Any],
) -> dict[str, Any]:
    """Compute the 0-100% health score dictionary for a single joint/actuator."""
    has_unsafe_error = bool(unsafe_error_codes)
    # Impute missing vibration_rms with the 0..360 h healthy median when scoring gait telemetry
    medians = model_bundle["healthy_medians"]
    if peak_vibration_rms is None or np.isnan(peak_vibration_rms):
        vib_val = float(medians["vibration_rms"])
        vibration_imputed = True
    else:
        vib_val = float(peak_vibration_rms)
        vibration_imputed = False

    # Apply one-sided upward clamping at healthy medians so cooler/lighter loads are not penalized
    clamped_row = pd.DataFrame(
        [
            {
                "vibration_rms": max(vib_val, float(medians["vibration_rms"])),
                "motor_current_a": max(peak_current_a, float(medians["motor_current_a"])),
                "motor_temp_c": max(peak_temp_c, float(medians["motor_temp_c"])),
            }
        ]
    )

    # Map IsolationForest decision_function to a 0..100% wear score via calibrated anchors
    decision_val = float(model_bundle["model"].decision_function(clamped_row[WEAR_FEATURES])[0])
    wear_pct = float(np.interp(decision_val, WEAR_DECISION_ANCHORS, WEAR_PCT_ANCHORS))

    # Compute 0..100% thermal margin against motor_temp_max_c from device_limits.yaml
    temp_limit_c = float(hw_limits.get("motor_temp_max_c", 65.0))
    temp_anchors = [TEMP_IDEAL_MAX_C, temp_limit_c, temp_limit_c + TEMP_OVERLIMIT_SPAN_C]
    thermal_pct = float(
        np.interp(
            peak_temp_c,
            temp_anchors,
            [THERMAL_PCT_IDEAL, THERMAL_PCT_AT_LIMIT, THERMAL_PCT_ZERO],
        )
    )

    # Compute 0..100% current margin against motor_current_peak_a (0% if error_code is unsafe)
    curr_limit_a = float(hw_limits.get("motor_current_peak_a", 12.0))
    curr_anchors = [CURRENT_IDEAL_MAX_A, curr_limit_a, curr_limit_a + CURRENT_OVERLIMIT_SPAN_A]
    if has_unsafe_error:
        current_pct = 0.0
    else:
        current_pct = float(
            np.interp(
                peak_current_a,
                curr_anchors,
                [CURRENT_PCT_IDEAL, CURRENT_PCT_AT_LIMIT, CURRENT_PCT_ZERO],
            )
        )

    # Combine wear (40%), thermal (35%), and current (25%) into one blended score
    blended = (
        WEIGHT_WEAR * wear_pct
        + WEIGHT_THERMAL * thermal_pct
        + WEIGHT_CURRENT * current_pct
    )

    # Apply safety ceiling whenever peak temp/current exceeds YAML limits or error_code is unsafe
    limit_breached = (
        (peak_temp_c > temp_limit_c)
        or (peak_current_a > curr_limit_a)
        or has_unsafe_error
    )
    if limit_breached:
        ceiling = SAFETY_CEILING_MULTIPLIER * min(thermal_pct, current_pct)
        final_score = min(blended, ceiling)
        safety_ceiling_applied = True
    else:
        final_score = blended
        safety_ceiling_applied = False

    # Clamp final score strictly within [0.0, 100.0] and assign Healthy / Inspect / Critical tier
    final_score = float(np.clip(final_score, 0.0, 100.0))
    if final_score >= TIER_HEALTHY_MIN:
        status = "Healthy"
    elif final_score >= TIER_INSPECT_MIN:
        status = "Inspect"
    else:
        status = "Critical"

    return {
        "score": round(final_score, 2),
        "status": status,
        "wear_pct": round(float(np.clip(wear_pct, 0.0, 100.0)), 2),
        "thermal_pct": round(float(np.clip(thermal_pct, 0.0, 100.0)), 2),
        "current_pct": round(float(np.clip(current_pct, 0.0, 100.0)), 2),
        "peak_temp_c": round(float(peak_temp_c), 2),
        "peak_current_a": round(float(peak_current_a), 2),
        "basis": basis,
        "vibration_imputed": vibration_imputed,
        "safety_ceiling_applied": safety_ceiling_applied,
        "unsafe_error_codes": list(unsafe_error_codes),
    }


def score_joint_health(
    telemetry_df: pd.DataFrame,
    per_joint: Mapping[str, Mapping[str, Any]] | None = None,
    *,
    model_bundle: Mapping[str, Any] | None = None,
    limits_path: Path = LIMITS_YAML_PATH,
) -> dict[str, dict[str, Any]]:
    """
    Score 0-100% health for all four joints (hip_l, hip_r, knee_l, knee_r) over a bout.

    With the current dataset (single device-level motor_temp_c and motor_current_a),
    all four joints receive identical scores with basis="shared_device_telemetry".
    If optional per_joint overrides (e.g., {"knee_r": {"motor_temp_c": 68.0}}) are
    provided, those joints are scored with their own readings and basis="per_joint".
    """
    # Load model bundle and hardware safety limits without modifying telemetry_df
    bundle = model_bundle if model_bundle is not None else load_motor_model()
    hw_limits = load_hardware_limits(limits_path)
    safe_codes = {str(c).strip().upper() for c in hw_limits.get("safe_error_codes", ["NONE", ""])}

    # Extract shared device-level peak readings from the input DataFrame
    shared_temp_c = _peak_from_value(telemetry_df["motor_temp_c"])
    shared_curr_a = _peak_from_value(telemetry_df["motor_current_a"])
    if "vibration_rms" in telemetry_df.columns and telemetry_df["vibration_rms"].notna().any():
        shared_vib = _peak_from_value(telemetry_df["vibration_rms"])
    else:
        shared_vib = None
    shared_unsafe_codes = (
        _extract_unsafe_error_codes(telemetry_df["error_code"], safe_codes)
        if "error_code" in telemetry_df.columns
        else []
    )

    # Compute the shared device-level score once
    shared_result = _score_single_actuator(
        peak_temp_c=shared_temp_c,
        peak_current_a=shared_curr_a,
        peak_vibration_rms=shared_vib,
        unsafe_error_codes=shared_unsafe_codes,
        basis="shared_device_telemetry",
        model_bundle=bundle,
        hw_limits=hw_limits,
    )

    # Populate all four joints, overriding any joint supplied in per_joint
    overrides = per_joint or {}
    results: dict[str, dict[str, Any]] = {}
    for joint in JOINT_NAMES:
        if joint in overrides and overrides[joint]:
            j_cfg = overrides[joint]
            temp_raw = j_cfg.get("motor_temp_c", j_cfg.get("temp_c"))
            curr_raw = j_cfg.get("motor_current_a", j_cfg.get("current_a"))
            vib_raw = j_cfg.get("vibration_rms", shared_vib)
            err_raw = j_cfg.get("error_code")

            j_temp = _peak_from_value(temp_raw) if temp_raw is not None else shared_temp_c
            j_curr = _peak_from_value(curr_raw) if curr_raw is not None else shared_curr_a
            j_vib = _peak_from_value(vib_raw) if vib_raw is not None else None
            j_err_codes = (
                _extract_unsafe_error_codes(err_raw, safe_codes)
                if err_raw is not None
                else shared_unsafe_codes
            )

            results[joint] = _score_single_actuator(
                peak_temp_c=j_temp,
                peak_current_a=j_curr,
                peak_vibration_rms=j_vib,
                unsafe_error_codes=j_err_codes,
                basis="per_joint",
                model_bundle=bundle,
                hw_limits=hw_limits,
            )
        else:
            results[joint] = dict(shared_result)

    # Preserve the four joint keys expected by legacy dashboard callers.
    return HardwareHealth.model_validate(results).model_dump(mode="json", exclude_unset=True)


if __name__ == "__main__":
    # Fit and save models/motor_if.joblib from the 0..360 h bench baseline
    saved_bundle = fit_and_save_motor_model()
    print(f"Saved IsolationForest bundle to: {MODEL_OUT_PATH}")
    print(f"Healthy 0-360 h medians: {saved_bundle['healthy_medians']}\n")

    # Score each of the four 10-second simulated gait scenarios
    print("=== Four Simulated 50 Hz Gait Scenarios ===")
    for scenario_name in ("normal", "asymmetry", "fatigue", "thermal"):
        scen_df = pd.read_csv(SCENARIOS_DIR / f"{scenario_name}.csv")
        res = score_joint_health(scen_df, model_bundle=saved_bundle)
        hip_l = res["hip_l"]
        print(
            f"  {scenario_name:10s} -> score={hip_l['score']:6.2f}% ({hip_l['status']:8s}) | "
            f"wear={hip_l['wear_pct']:5.1f}%, thermal={hip_l['thermal_pct']:5.1f}%, "
            f"curr={hip_l['current_pct']:5.1f}% | vib_imputed={hip_l['vibration_imputed']} | "
            f"ceiling={hip_l['safety_ceiling_applied']}"
        )

    # Score actuator_degradation.csv row-by-row across the four operating-hour segments
    print("\n=== Bench Degradation Segments (actuator_degradation.csv) ===")
    bench_df = pd.read_csv(DEGRADATION_CSV_PATH)
    row_scores = []
    for idx in range(len(bench_df)):
        one_row = bench_df.iloc[[idx]]
        s = score_joint_health(one_row, model_bundle=saved_bundle)["hip_l"]["score"]
        row_scores.append(s)
    bench_df = bench_df.assign(health_score=row_scores)

    for seg_label, lo, hi in [
        ("0-360 h (normal fit)", 0.0, 360.0),
        ("362-418 h (late normal)", 362.0, 418.0),
        ("420-528 h (early wear / warning)", 420.0, 528.0),
        ("530-598 h (critical wear)", 530.0, 600.0),
    ]:
        seg = bench_df[(bench_df["operating_hours"] >= lo) & (bench_df["operating_hours"] <= hi)]
        scores = seg["health_score"]
        below_40_frac = float((scores < 40.0).mean())
        print(
            f"  {seg_label:32s} (n={len(seg):3d}) -> "
            f"mean={scores.mean():6.2f}%, min={scores.min():6.2f}%, max={scores.max():6.2f}% | "
            f"frac < 40 = {below_40_frac:.3f} ({int((scores < 40.0).sum())}/{len(seg)})"
        )
