"""
M3-1 · 50 Hz Gait Digital Signal Processing & Feature Extraction (AI 1).

Processes 50 Hz exoskeleton and wearable gait telemetry using:
  - 4th-order zero-phase Butterworth low-pass filtering (8 Hz cutoff)
  - Heel-strike / toe-off segmentation from bilateral foot pressure
    (with automatic fallback to knee-angle swing peaks when pressure is absent)
  - Biomechanical metric extraction: cadence, L/R stance %, symmetry index,
    hip/knee ROM, peak knee angular velocity, and intra-session fatigue drop %

Enforces Cosmos Bionics guardrails:
  - Explicitly separates `robot_*` actuator angles from `anatomical_*` joint angles
  - Tags derived metrics as `provenance="calculated"` while preserving input source provenance
  - Reads safety flag thresholds from `config/device_limits.yaml`
  - Enforces single-patient isolation (`patient_id` required for DB queries)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd
import yaml
from scipy.signal import butter, filtfilt, find_peaks

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"
DEFAULT_LIMITS_PATH = PROJECT_ROOT / "config" / "device_limits.yaml"

DEFAULT_SAMPLING_HZ = 50.0
DEFAULT_LOWPASS_HZ = 8.0
BUTTERWORTH_ORDER = 4

ROBOT_ANGLE_COLS = (
    "robot_hip_angle_l_deg",
    "robot_hip_angle_r_deg",
    "robot_knee_angle_l_deg",
    "robot_knee_angle_r_deg",
)
ANATOMICAL_ANGLE_COLS = (
    "anatomical_hip_angle_l_deg",
    "anatomical_hip_angle_r_deg",
    "anatomical_knee_angle_l_deg",
    "anatomical_knee_angle_r_deg",
)


def _load_clinical_limits(limits_path: Path = DEFAULT_LIMITS_PATH) -> dict[str, float]:
    """Load asymmetry and fatigue thresholds from config/device_limits.yaml."""
    if not limits_path.is_file():
        return {"gait_asymmetry_max_pct": 15.0, "session_fatigue_drop_max_pct": 15.0}
    cfg = yaml.safe_load(limits_path.read_text(encoding="utf-8")) or {}
    cl = cfg.get("clinical_thresholds", {})
    return {
        "gait_asymmetry_max_pct": float(cl.get("gait_asymmetry_max_pct", 15.0)),
        "session_fatigue_drop_max_pct": float(cl.get("session_fatigue_drop_max_pct", 15.0)),
    }


def _clean_series(values: Iterable[float] | np.ndarray) -> np.ndarray:
    """Convert iterable to 1D float64 numpy array, linearly interpolating any NaNs."""
    arr = np.asarray(values, dtype=np.float64).ravel()
    if arr.size == 0:
        return arr
    nans = ~np.isfinite(arr)
    if np.all(nans):
        return np.zeros_like(arr)
    if np.any(nans):
        idx = np.arange(arr.size)
        arr = arr.copy()
        arr[nans] = np.interp(idx[nans], idx[~nans], arr[~nans])
    return arr


def butter_lowpass_filter(
    signal: Iterable[float] | np.ndarray,
    fs: float = DEFAULT_SAMPLING_HZ,
    cutoff_hz: float = DEFAULT_LOWPASS_HZ,
    order: int = BUTTERWORTH_ORDER,
) -> np.ndarray:
    """
    Apply a 4th-order zero-phase Butterworth low-pass filter (`scipy.signal.filtfilt`).

    Returns a float64 array of the same length. If the signal has fewer samples than
    required by `filtfilt`'s default padding, returns the cleaned signal unchanged.
    """
    if fs <= 0:
        raise ValueError(f"Sampling frequency fs must be > 0, got {fs}")
    nyq = 0.5 * fs
    if cutoff_hz <= 0 or cutoff_hz >= nyq:
        raise ValueError(f"cutoff_hz ({cutoff_hz}) must satisfy 0 < cutoff_hz < Nyquist ({nyq})")

    arr = _clean_series(signal)
    if arr.size == 0:
        return arr

    b, a = butter(order, cutoff_hz / nyq, btype="low", analog=False)
    min_len = 3 * max(len(a), len(b)) + 1
    if arr.size <= min_len:
        return arr
    return filtfilt(b, a, arr)


def compute_angular_velocity(
    angle_deg: Iterable[float] | np.ndarray,
    timestamps_sec: Iterable[float] | np.ndarray,
) -> np.ndarray:
    """Compute central-difference angular velocity (deg/s) with respect to timestamps."""
    ang = _clean_series(angle_deg)
    t = _clean_series(timestamps_sec)
    if ang.size < 2 or t.size != ang.size:
        return np.zeros_like(ang)
    if np.any(np.diff(t) <= 0):
        raise ValueError("timestamps_sec must be strictly increasing to compute angular velocity")
    return np.gradient(ang, t)


def _estimate_sampling_hz(timestamps_sec: np.ndarray, fallback_hz: float = DEFAULT_SAMPLING_HZ) -> float:
    """Estimate sampling frequency from timestamp differences."""
    if timestamps_sec.size < 2:
        return fallback_hz
    diffs = np.diff(timestamps_sec)
    pos = diffs[diffs > 0]
    if pos.size == 0:
        return fallback_hz
    med_dt = float(np.median(pos))
    if med_dt <= 0:
        return fallback_hz
    return round(1.0 / med_dt, 3)


def segment_gait_cycles_pressure(
    foot_pressure_n: Iterable[float] | np.ndarray,
    timestamps_sec: Iterable[float] | np.ndarray,
    *,
    min_stride_sec: float = 0.45,
    min_stance_sec: float = 0.15,
    min_pressure_span_n: float = 25.0,
) -> dict[str, Any]:
    """
    Detect heel-strike (initial contact) and toe-off events from filtered plantar pressure.

    Uses dual-threshold hysteresis to avoid double triggers near contact transitions.
    Returns heel-strike indices/times, toe-off indices/times, stride intervals, and stance %.
    """
    p = _clean_series(foot_pressure_n)
    t = _clean_series(timestamps_sec)
    empty = {
        "valid": False,
        "heel_strikes_idx": [],
        "toe_offs_idx": [],
        "heel_strike_times": [],
        "toe_off_times": [],
        "stride_durations_sec": [],
        "stance_pcts": [],
        "mean_stance_pct": None,
    }
    if p.size < 10 or t.size != p.size:
        return empty

    p_min = float(np.percentile(p, 5))
    p_max = float(np.percentile(p, 95))
    span = p_max - p_min
    if span < min_pressure_span_n or p_max < 35.0:
        return empty

    on_thresh = p_min + max(12.0, 0.035 * span)
    off_thresh = p_min + max(6.0, 0.02 * span)

    heel_strikes: list[int] = []
    toe_offs: list[int] = []
    in_stance = bool(p[0] >= on_thresh)
    last_hs_time = -1e9

    for i in range(1, p.size):
        if not in_stance:
            if p[i] >= on_thresh and (t[i] - last_hs_time) >= min_stride_sec:
                in_stance = True
                last_hs_time = t[i]
                heel_strikes.append(i)
        else:
            stance_elapsed = (t[i] - t[heel_strikes[-1]]) if heel_strikes else min_stance_sec
            if p[i] <= off_thresh and stance_elapsed >= min_stance_sec:
                in_stance = False
                if heel_strikes:
                    toe_offs.append(i)

    if len(heel_strikes) < 2:
        return empty

    stride_durations: list[float] = []
    stance_pcts: list[float] = []
    for idx in range(len(heel_strikes) - 1):
        hs_start = heel_strikes[idx]
        hs_next = heel_strikes[idx + 1]
        stride_dt = float(t[hs_next] - t[hs_start])
        if stride_dt <= 0:
            continue
        stride_durations.append(stride_dt)

        matching_to = [to for to in toe_offs if hs_start < to < hs_next]
        if matching_to:
            stance_dt = float(t[matching_to[0]] - t[hs_start])
            stance_pct = 100.0 * stance_dt / stride_dt
            if 15.0 <= stance_pct <= 90.0:
                stance_pcts.append(stance_pct)

    if not stride_durations:
        return empty

    return {
        "valid": True,
        "heel_strikes_idx": heel_strikes,
        "toe_offs_idx": toe_offs,
        "heel_strike_times": [float(t[i]) for i in heel_strikes],
        "toe_off_times": [float(t[i]) for i in toe_offs],
        "stride_durations_sec": stride_durations,
        "stance_pcts": stance_pcts,
        "mean_stance_pct": float(np.mean(stance_pcts)) if stance_pcts else None,
    }


def segment_gait_cycles_knee(
    knee_angle_deg: Iterable[float] | np.ndarray,
    timestamps_sec: Iterable[float] | np.ndarray,
    *,
    fs: float = DEFAULT_SAMPLING_HZ,
    min_stride_sec: float = 0.45,
    min_rom_deg: float = 10.0,
) -> dict[str, Any]:
    """
    Fallback gait-cycle segmentation from filtered knee-angle swing flexion peaks.

    In normal walking, peak knee flexion marks mid-swing, separating successive gait cycles.
    Stance fraction within each peak-to-peak cycle is estimated as the non-swing portion
    where knee flexion stays below the swing-elevation threshold.
    """
    k = _clean_series(knee_angle_deg)
    t = _clean_series(timestamps_sec)
    empty = {
        "valid": False,
        "peak_indices": [],
        "peak_times": [],
        "stride_durations_sec": [],
        "stance_pcts": [],
        "mean_stance_pct": None,
    }
    if k.size < 15 or t.size != k.size:
        return empty

    rom = float(np.max(k) - np.min(k))
    if rom < min_rom_deg:
        return empty

    min_samples = max(2, int(round(min_stride_sec * fs)))
    peaks, _ = find_peaks(k, distance=min_samples, prominence=max(5.0, 0.25 * rom))
    if len(peaks) < 2:
        return empty

    stride_durations: list[float] = []
    stance_pcts: list[float] = []
    for idx in range(len(peaks) - 1):
        p0, p1 = int(peaks[idx]), int(peaks[idx + 1])
        stride_dt = float(t[p1] - t[p0])
        if stride_dt <= 0:
            continue
        stride_durations.append(stride_dt)

        seg = k[p0:p1]
        seg_min, seg_max = float(np.min(seg)), float(np.max(seg))
        swing_thresh = seg_min + 0.22 * (seg_max - seg_min)
        stance_frac = float(np.mean(seg < swing_thresh))
        stance_pcts.append(100.0 * stance_frac)

    if not stride_durations:
        return empty

    return {
        "valid": True,
        "peak_indices": [int(p) for p in peaks],
        "peak_times": [float(t[p]) for p in peaks],
        "stride_durations_sec": stride_durations,
        "stance_pcts": stance_pcts,
        "mean_stance_pct": float(np.mean(stance_pcts)) if stance_pcts else None,
    }


def _compute_symmetry_index(stance_l: float | None, stance_r: float | None) -> float | None:
    """Compute Robinson symmetry index (%) matching src/clinical/safety_rules.py."""
    if stance_l is None or stance_r is None:
        return None
    denom = 0.5 * (stance_l + stance_r)
    if denom <= 0:
        return None
    return float(abs(stance_l - stance_r) / denom * 100.0)


def _compute_cadence(
    durations_l: list[float],
    durations_r: list[float],
) -> float | None:
    """Compute bilateral cadence in steps/min from L and R stride durations."""
    all_strides = durations_l + durations_r
    if not all_strides:
        return None
    mean_stride_sec = float(np.mean(all_strides))
    if mean_stride_sec <= 0:
        return None
    # One stride = two steps (left + right)
    return float(120.0 / mean_stride_sec)


def _compute_fatigue_drop_pct(
    times_l: list[float],
    times_r: list[float],
    timestamps: np.ndarray,
    knee_vel_l: np.ndarray | None,
    knee_vel_r: np.ndarray | None,
) -> float:
    """
    Compute intra-session fatigue drop (%) comparing the first half vs second half.

    Uses stride-rate drop when >=2 stride intervals exist in both halves; otherwise
    falls back to peak knee angular velocity drop across session halves. Returns >= 0.0.
    """
    if timestamps.size < 4:
        return 0.0
    mid_t = 0.5 * (float(timestamps[0]) + float(timestamps[-1]))

    early_strides: list[float] = []
    late_strides: list[float] = []
    for event_times in (times_l, times_r):
        for i in range(len(event_times) - 1):
            dt = event_times[i + 1] - event_times[i]
            if dt <= 0:
                continue
            event_mid = 0.5 * (event_times[i] + event_times[i + 1])
            if event_mid <= mid_t:
                early_strides.append(dt)
            else:
                late_strides.append(dt)

    if len(early_strides) >= 2 and len(late_strides) >= 2:
        early_cadence = 120.0 / float(np.mean(early_strides))
        late_cadence = 120.0 / float(np.mean(late_strides))
        if early_cadence > 0:
            return float(max(0.0, (early_cadence - late_cadence) / early_cadence * 100.0))

    # Fallback: compare peak knee angular velocity between first and second half
    vel_signals = [v for v in (knee_vel_l, knee_vel_r) if v is not None and v.size >= 4]
    if vel_signals:
        mid_idx = timestamps.size // 2
        early_peaks = [float(np.percentile(np.abs(v[:mid_idx]), 95)) for v in vel_signals]
        late_peaks = [float(np.percentile(np.abs(v[mid_idx:]), 95)) for v in vel_signals]
        early_v = float(np.mean(early_peaks))
        late_v = float(np.mean(late_peaks))
        if early_v > 1e-6:
            return float(max(0.0, (early_v - late_v) / early_v * 100.0))

    return 0.0


def _resolve_angle_columns(
    df: pd.DataFrame,
    prefer_anatomical: bool = False,
) -> tuple[dict[str, str], str]:
    """
    Resolve joint angle columns while strictly distinguishing robot vs anatomical domains.

    Never silently relabels robot actuator angles as anatomical; returns the resolved
    column mapping plus an explicit `angle_domain` tag.
    """
    has_robot = all(c in df.columns for c in ROBOT_ANGLE_COLS)
    has_anat = all(c in df.columns for c in ANATOMICAL_ANGLE_COLS)

    if prefer_anatomical and has_anat:
        return (
            {
                "hip_l": "anatomical_hip_angle_l_deg",
                "hip_r": "anatomical_hip_angle_r_deg",
                "knee_l": "anatomical_knee_angle_l_deg",
                "knee_r": "anatomical_knee_angle_r_deg",
            },
            "anatomical",
        )
    if has_robot:
        return (
            {
                "hip_l": "robot_hip_angle_l_deg",
                "hip_r": "robot_hip_angle_r_deg",
                "knee_l": "robot_knee_angle_l_deg",
                "knee_r": "robot_knee_angle_r_deg",
            },
            "robot_actuator",
        )
    if has_anat:
        return (
            {
                "hip_l": "anatomical_hip_angle_l_deg",
                "hip_r": "anatomical_hip_angle_r_deg",
                "knee_l": "anatomical_knee_angle_l_deg",
                "knee_r": "anatomical_knee_angle_r_deg",
            },
            "anatomical",
        )
    raise ValueError(
        "Telemetry must provide either robot_* angle columns "
        f"{ROBOT_ANGLE_COLS} or anatomical_* angle columns {ANATOMICAL_ANGLE_COLS}."
    )


def analyze_session(
    telemetry: pd.DataFrame | Iterable[Mapping[str, Any]],
    *,
    fs: float | None = None,
    cutoff_hz: float = DEFAULT_LOWPASS_HZ,
    prefer_anatomical: bool = False,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """
    Run the 50 Hz DSP pipeline on a single session's telemetry records.

    Parameters
    ----------
    telemetry : DataFrame or iterable of telemetry row dicts for ONE session.
    fs : Sampling frequency in Hz (estimated from `timestamp_sec` if omitted).
    cutoff_hz : 4th-order Butterworth low-pass cutoff (default 8.0 Hz).
    prefer_anatomical : Prefer `anatomical_*` angle columns when both domains exist.
    limits_path : Path to `config/device_limits.yaml`.

    Returns
    -------
    dict with calculated gait features, explicit `robot_*` vs `anatomical_*` ROMs,
    safety threshold flags, and explicit `provenance="calculated"`.
    """
    df = telemetry.copy() if isinstance(telemetry, pd.DataFrame) else pd.DataFrame(list(telemetry))
    if df.empty:
        raise ValueError("Cannot analyze an empty telemetry session.")

    if "patient_id" in df.columns:
        unique_patients = [str(p) for p in df["patient_id"].dropna().unique()]
        if len(unique_patients) > 1:
            raise ValueError(
                f"Single-patient isolation violation: multiple patient_ids in session ({unique_patients})."
            )

    if "timestamp_sec" in df.columns:
        df = df.sort_values("timestamp_sec", kind="mergesort").reset_index(drop=True)
        timestamps = _clean_series(df["timestamp_sec"].to_numpy())
    else:
        rate = float(fs) if fs else DEFAULT_SAMPLING_HZ
        timestamps = np.arange(len(df), dtype=np.float64) / rate

    sampling_hz = float(fs) if fs is not None else _estimate_sampling_hz(timestamps)
    col_map, angle_domain = _resolve_angle_columns(df, prefer_anatomical=prefer_anatomical)

    # Filter joint angles (4th-order zero-phase Butterworth @ 8 Hz)
    hip_l_filt = butter_lowpass_filter(df[col_map["hip_l"]].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)
    hip_r_filt = butter_lowpass_filter(df[col_map["hip_r"]].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)
    knee_l_filt = butter_lowpass_filter(df[col_map["knee_l"]].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)
    knee_r_filt = butter_lowpass_filter(df[col_map["knee_r"]].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)

    hip_rom_l = float(np.max(hip_l_filt) - np.min(hip_l_filt))
    hip_rom_r = float(np.max(hip_r_filt) - np.min(hip_r_filt))
    knee_rom_l = float(np.max(knee_l_filt) - np.min(knee_l_filt))
    knee_rom_r = float(np.max(knee_r_filt) - np.min(knee_r_filt))
    hip_rom_deg = round(0.5 * (hip_rom_l + hip_rom_r), 2)
    knee_rom_deg = round(0.5 * (knee_rom_l + knee_rom_r), 2)

    vel_knee_l = compute_angular_velocity(knee_l_filt, timestamps)
    vel_knee_r = compute_angular_velocity(knee_r_filt, timestamps)
    peak_knee_ang_vel = round(float(max(np.max(np.abs(vel_knee_l)), np.max(np.abs(vel_knee_r)))), 2)

    # Primary gait segmentation: foot pressure; fallback: knee angle swing peaks
    seg_method = "insufficient_data"
    seg_l: dict[str, Any] = {"valid": False}
    seg_r: dict[str, Any] = {"valid": False}

    if "foot_pressure_l_n" in df.columns and "foot_pressure_r_n" in df.columns:
        fp_l = butter_lowpass_filter(df["foot_pressure_l_n"].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)
        fp_r = butter_lowpass_filter(df["foot_pressure_r_n"].to_numpy(), fs=sampling_hz, cutoff_hz=cutoff_hz)
        seg_l = segment_gait_cycles_pressure(fp_l, timestamps)
        seg_r = segment_gait_cycles_pressure(fp_r, timestamps)
        if seg_l["valid"] and seg_r["valid"]:
            seg_method = "foot_pressure"

    if seg_method != "foot_pressure":
        seg_l = segment_gait_cycles_knee(knee_l_filt, timestamps, fs=sampling_hz)
        seg_r = segment_gait_cycles_knee(knee_r_filt, timestamps, fs=sampling_hz)
        if seg_l["valid"] and seg_r["valid"]:
            seg_method = "knee_angle_peaks"

    durations_l = seg_l.get("stride_durations_sec", []) if seg_l.get("valid") else []
    durations_r = seg_r.get("stride_durations_sec", []) if seg_r.get("valid") else []
    cadence = _compute_cadence(durations_l, durations_r)

    stance_l = seg_l.get("mean_stance_pct") if seg_l.get("valid") else None
    stance_r = seg_r.get("mean_stance_pct") if seg_r.get("valid") else None
    sym_idx = _compute_symmetry_index(stance_l, stance_r)

    times_l = (
        seg_l.get("heel_strike_times", seg_l.get("peak_times", []))
        if seg_l.get("valid")
        else []
    )
    times_r = (
        seg_r.get("heel_strike_times", seg_r.get("peak_times", []))
        if seg_r.get("valid")
        else []
    )
    fatigue_drop = _compute_fatigue_drop_pct(times_l, times_r, timestamps, vel_knee_l, vel_knee_r)

    limits = _load_clinical_limits(limits_path)
    asym_limit = limits["gait_asymmetry_max_pct"]
    fatigue_limit = limits["session_fatigue_drop_max_pct"]

    source_prov = "unknown"
    if "provenance" in df.columns and not df["provenance"].dropna().empty:
        source_prov = str(df["provenance"].dropna().iloc[0])

    patient_id = (
        str(df["patient_id"].dropna().iloc[0])
        if "patient_id" in df.columns and not df["patient_id"].dropna().empty
        else None
    )
    session_id = (
        str(df["session_id"].dropna().iloc[0])
        if "session_id" in df.columns and not df["session_id"].dropna().empty
        else None
    )

    return {
        "patient_id": patient_id,
        "session_id": session_id,
        "sampling_hz": sampling_hz,
        "filter_order": BUTTERWORTH_ORDER,
        "filter_cutoff_hz": float(cutoff_hz),
        "segmentation_method": seg_method,
        "stride_count_l": len(durations_l),
        "stride_count_r": len(durations_r),
        "cadence_steps_min": round(cadence, 2) if cadence is not None else None,
        "stance_pct_l": round(stance_l, 2) if stance_l is not None else None,
        "stance_pct_r": round(stance_r, 2) if stance_r is not None else None,
        "symmetry_index": round(sym_idx, 2) if sym_idx is not None else None,
        "angle_domain": angle_domain,
        "hip_rom_deg": hip_rom_deg,
        "knee_rom_deg": knee_rom_deg,
        "robot_hip_rom_deg": hip_rom_deg if angle_domain == "robot_actuator" else None,
        "robot_knee_rom_deg": knee_rom_deg if angle_domain == "robot_actuator" else None,
        "anatomical_hip_rom_deg": hip_rom_deg if angle_domain == "anatomical" else None,
        "anatomical_knee_rom_deg": knee_rom_deg if angle_domain == "anatomical" else None,
        "peak_knee_ang_vel_deg_s": peak_knee_ang_vel,
        "fatigue_drop_pct": round(fatigue_drop, 2),
        "asymmetry_flag": bool(sym_idx is not None and sym_idx > asym_limit),
        "fatigue_flag": bool(fatigue_drop > fatigue_limit),
        "provenance": "calculated",
        "source_provenance": source_prov,
        "biomechanical_note": (
            "Angles derived from robot actuator encoders (distinct from anatomical joint kinematics)."
            if angle_domain == "robot_actuator"
            else "Angles derived from anatomical joint kinematics."
        ),
    }


def analyze_db_session(
    patient_id: str,
    session_id: str,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """
    Load 50 Hz telemetry for a single `(patient_id, session_id)` from SQLite and analyze it.

    Enforces strict single-patient isolation (rejects empty/wildcard `patient_id`).
    """
    if not patient_id or not isinstance(patient_id, str) or any(c in patient_id for c in "*%? "):
        raise ValueError(f"Invalid single patient_id: {patient_id!r}")
    if not session_id or not isinstance(session_id, str):
        raise ValueError(f"Invalid session_id: {session_id!r}")

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """
            SELECT * FROM exoskeleton_telemetry
            WHERE patient_id = ? AND session_id = ?
            ORDER BY timestamp_sec ASC
            """,
            (patient_id, session_id),
        ).fetchall()
    finally:
        con.close()

    if not rows:
        raise ValueError(f"No telemetry found for patient_id={patient_id!r}, session_id={session_id!r}")

    return analyze_session([dict(r) for r in rows], limits_path=limits_path)
