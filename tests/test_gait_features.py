"""
M3-1 · Unit & Integration Tests for 50 Hz Gait DSP & Feature Extraction (AI 1).

Verifies:
  - 4th-order zero-phase Butterworth 8 Hz low-pass filtering
  - Cadence within +/-5% of ground truth (both foot-pressure and knee-peak fallback)
  - Physiological 60-65% stance phase detection and PhysioNet gaitndd alignment
  - >15% gait asymmetry & >15% intra-session fatigue drop triggering AI 4 flags
  - Explicit robot_* vs anatomical_* angle domain separation & provenance="calculated"
  - Execution on cosmos_telemetry.csv and SQLite DB with single-patient isolation
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from src.clinical.safety_rules import check_patient
from src.gait.telemetry_features import (
    DEFAULT_DB_PATH,
    PROJECT_ROOT,
    analyze_db_session,
    analyze_session,
    butter_lowpass_filter,
)


def _make_synthetic_gait_df(
    *,
    duration_sec: float = 12.0,
    fs: float = 50.0,
    stride_freq_hz: float = 0.75,  # 0.75 strides/s -> 90 steps/min
    stance_frac_l: float = 0.62,
    stance_frac_r: float = 0.62,
    fatigue_slowdown: float = 0.0,  # e.g. 0.25 slows cadence by ~25% in 2nd half
    include_pressure: bool = True,
    anatomical: bool = False,
) -> pd.DataFrame:
    """Generate a deterministic synthetic 50 Hz gait telemetry DataFrame."""
    rng = np.random.default_rng(123)
    n = int(round(duration_sec * fs))
    t = np.arange(n, dtype=np.float64) / fs

    # Instantaneous stride frequency (drops linearly or step-wise in 2nd half if fatigued)
    freq = np.full_like(t, stride_freq_hz)
    if fatigue_slowdown > 0:
        half = n // 2
        freq[half:] = stride_freq_hz * (1.0 - fatigue_slowdown)

    phase_l = np.cumsum(freq) / fs
    phase_l = np.mod(phase_l, 1.0)
    phase_r = np.mod(phase_l + 0.5, 1.0)

    # Hip: smooth ~[-12, +24] deg (ROM ~36 deg)
    hip_l = 6.0 + 18.0 * np.cos(2.0 * np.pi * phase_l)
    hip_r = 6.0 + 18.0 * np.cos(2.0 * np.pi * phase_r)

    # Knee: swing flexion pulse centered around phase ~0.80 (ROM ~55 deg)
    knee_l = 4.0 + 54.0 * np.exp(-0.5 * ((phase_l - 0.80) / 0.09) ** 2)
    knee_r = 4.0 + 54.0 * np.exp(-0.5 * ((phase_r - 0.80) / 0.09) ** 2)

    # Add realistic measurement noise (plus 18 Hz jitter for filter test)
    jitter = 0.8 * np.sin(2.0 * np.pi * 18.0 * t)
    hip_l += jitter + rng.normal(0, 0.2, size=n)
    hip_r += jitter + rng.normal(0, 0.2, size=n)
    knee_l += jitter + rng.normal(0, 0.2, size=n)
    knee_r += jitter + rng.normal(0, 0.2, size=n)

    data: dict[str, object] = {
        "patient_id": ["TEST_SCI_01"] * n,
        "session_id": ["TEST_SCI_01_S01"] * n,
        "timestamp_sec": t,
        "provenance": ["simulated"] * n,
    }
    prefix = "anatomical" if anatomical else "robot"
    data[f"{prefix}_hip_angle_l_deg"] = hip_l
    data[f"{prefix}_hip_angle_r_deg"] = hip_r
    data[f"{prefix}_knee_angle_l_deg"] = knee_l
    data[f"{prefix}_knee_angle_r_deg"] = knee_r

    if include_pressure:
        # Smooth stance pressure lobe during [0, stance_frac)
        fp_l = np.where(
            phase_l < stance_frac_l,
            620.0 * np.sin(np.pi * phase_l / stance_frac_l),
            0.0,
        ) + rng.normal(0, 4.0, size=n)
        fp_r = np.where(
            phase_r < stance_frac_r,
            620.0 * np.sin(np.pi * phase_r / stance_frac_r),
            0.0,
        ) + rng.normal(0, 4.0, size=n)
        data["foot_pressure_l_n"] = np.clip(fp_l, 0.0, None)
        data["foot_pressure_r_n"] = np.clip(fp_r, 0.0, None)

    return pd.DataFrame(data)


def test_butterworth_filter_attenuates_high_freq_noise() -> None:
    fs = 50.0
    t = np.arange(0, 6.0, 1.0 / fs)
    clean = 20.0 * np.sin(2.0 * np.pi * 1.0 * t)
    noisy = clean + 8.0 * np.sin(2.0 * np.pi * 18.0 * t)
    filtered = butter_lowpass_filter(noisy, fs=fs, cutoff_hz=8.0, order=4)

    # Interior RMS error against clean 1 Hz wave must be drastically reduced
    raw_err = np.sqrt(np.mean((noisy[25:-25] - clean[25:-25]) ** 2))
    filt_err = np.sqrt(np.mean((filtered[25:-25] - clean[25:-25]) ** 2))
    assert filt_err < 0.1 * raw_err


def test_normal_50hz_gait_cadence_and_stance_accuracy() -> None:
    # 0.75 strides/s = 90 steps/min; 62% stance phase on both sides
    df = _make_synthetic_gait_df(stride_freq_hz=0.75, stance_frac_l=0.62, stance_frac_r=0.62)
    res = analyze_session(df)

    assert res["segmentation_method"] == "foot_pressure"
    assert res["sampling_hz"] == pytest.approx(50.0, abs=0.5)
    assert res["cadence_steps_min"] == pytest.approx(90.0, rel=0.05)  # within +/-5%
    assert 60.0 <= res["stance_pct_l"] <= 65.0
    assert 60.0 <= res["stance_pct_r"] <= 65.0
    assert res["symmetry_index"] < 5.0
    assert res["asymmetry_flag"] is False
    assert res["fatigue_flag"] is False
    assert res["hip_rom_deg"] == pytest.approx(36.0, abs=3.0)
    assert res["knee_rom_deg"] == pytest.approx(54.0, abs=4.0)
    assert res["peak_knee_ang_vel_deg_s"] > 150.0
    assert res["provenance"] == "calculated"
    assert res["source_provenance"] == "simulated"


def test_knee_peak_fallback_when_foot_pressure_absent() -> None:
    df = _make_synthetic_gait_df(stride_freq_hz=0.80, include_pressure=False)  # 96 steps/min
    res = analyze_session(df)

    assert res["segmentation_method"] == "knee_angle_peaks"
    assert res["cadence_steps_min"] == pytest.approx(96.0, rel=0.05)
    assert 55.0 <= res["stance_pct_l"] <= 70.0
    assert res["symmetry_index"] < 5.0


def test_asymmetry_over_15_pct_triggers_ai4_flag() -> None:
    # Left stance 70% vs Right stance 52% -> SI ~ 29.5% (> 15%)
    df = _make_synthetic_gait_df(stance_frac_l=0.70, stance_frac_r=0.52)
    res = analyze_session(df)

    assert res["symmetry_index"] > 15.0
    assert res["asymmetry_flag"] is True

    alerts = check_patient(gait_metrics=res)
    assert "FLAG_ASYMMETRY" in [a["id"] for a in alerts]


def test_fatigue_drop_over_15_pct_triggers_ai4_flag() -> None:
    # 28% cadence slowdown in second half of session
    df = _make_synthetic_gait_df(duration_sec=16.0, stride_freq_hz=0.85, fatigue_slowdown=0.28)
    res = analyze_session(df)

    assert res["fatigue_drop_pct"] > 15.0
    assert res["fatigue_flag"] is True

    alerts = check_patient(gait_metrics=res)
    assert "FLAG_FATIGUE" in [a["id"] for a in alerts]


def test_robot_vs_anatomical_angle_domain_explicitly_separated() -> None:
    df_robot = _make_synthetic_gait_df(anatomical=False)
    res_robot = analyze_session(df_robot)
    assert res_robot["angle_domain"] == "robot_actuator"
    assert res_robot["robot_hip_rom_deg"] is not None
    assert res_robot["anatomical_hip_rom_deg"] is None

    df_anat = _make_synthetic_gait_df(anatomical=True)
    res_anat = analyze_session(df_anat)
    assert res_anat["angle_domain"] == "anatomical"
    assert res_anat["anatomical_hip_rom_deg"] is not None
    assert res_anat["robot_hip_rom_deg"] is None


def test_cosmos_telemetry_csv_and_db_session_analysis() -> None:
    csv_path = PROJECT_ROOT / "data" / "simulated" / "cosmos_telemetry.csv"
    if not csv_path.is_file():
        pytest.skip("cosmos_telemetry.csv not present")

    df = pd.read_csv(csv_path)
    s01 = df[df["session_id"] == "SIM_P001_S01"]
    res_csv = analyze_session(s01)
    assert res_csv["segmentation_method"] == "foot_pressure"
    assert res_csv["angle_domain"] == "robot_actuator"
    assert 70.0 <= res_csv["cadence_steps_min"] <= 120.0
    assert res_csv["provenance"] == "calculated"

    if DEFAULT_DB_PATH.is_file():
        res_db = analyze_db_session("SIM_P001", "SIM_P001_S01")
        assert res_db["cadence_steps_min"] == pytest.approx(res_csv["cadence_steps_min"], abs=0.1)


def test_physionet_gaitndd_healthy_stance_benchmark() -> None:
    gaitndd_dir = (
        PROJECT_ROOT
        / "data"
        / "raw"
        / "biomech_georgia_tech"
        / "physionet_gaitndd"
    )
    control_files = sorted(gaitndd_dir.glob("control*.ts"))
    if not control_files:
        pytest.skip("PhysioNet gaitndd control*.ts files not present")

    # Columns 9 and 10 (0-based) are Left Stance % and Right Stance %
    means = [np.loadtxt(f)[:, 9:11].mean(axis=0) for f in control_files]
    overall_l, overall_r = np.mean(means, axis=0)
    assert 60.0 <= float(overall_l) <= 65.0
    assert 60.0 <= float(overall_r) <= 65.0
    sym = abs(float(overall_l) - float(overall_r)) / (0.5 * (float(overall_l) + float(overall_r))) * 100.0
    assert sym < 5.0


def test_single_patient_isolation_enforced() -> None:
    df1 = _make_synthetic_gait_df()
    df2 = _make_synthetic_gait_df()
    df2["patient_id"] = "OTHER_PATIENT"
    mixed = pd.concat([df1, df2], ignore_index=True)

    with pytest.raises(ValueError, match="Single-patient isolation"):
        analyze_session(mixed)

    with pytest.raises(ValueError, match="Invalid single patient_id"):
        analyze_db_session("SIM_%", "SIM_P001_S01")
