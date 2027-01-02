"""
Unity 3D Digital Twin Bridge (AI 1 + AI 4 -> Unity C# Replay).

Runs the 50 Hz Butterworth DSP pipeline (`src.gait.telemetry_features`) and
clinical/hardware safety rule engine (`src.clinical.safety_rules`) on a single
patient session and exports a Unity-ready JSON payload with:
  - Filtered 50 Hz robot joint angle frames (`hip_l`, `hip_r`, `knee_l`, `knee_r`)
  - Hardware telemetry (`motor_temp_c`, `motor_current_a`, `error_code`)
  - Per-frame alert state (`nominal` | `warning` | `critical`) for joint color coding
  - Full `AI 1` gait summary & `AI 4` alerts with explicit provenance tags

Also supports exporting a multi-scenario bundle (`normal`, `thermal_fault`,
`overcurrent_fault`, `asymmetry_warning`) directly into a Unity project's
`Assets/StreamingAssets/` directory for 100% offline Unity playback.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np
import pandas as pd

from src.clinical.safety_rules import DEFAULT_LIMITS_PATH, check_patient, load_limits
from src.gait.telemetry_features import (
    DEFAULT_DB_PATH,
    DEFAULT_LOWPASS_HZ,
    DEFAULT_SAMPLING_HZ,
    PROJECT_ROOT,
    analyze_session,
    butter_lowpass_filter,
)
from src.maintenance.motor_health import score_joint_health

DEFAULT_SIM_CSV = PROJECT_ROOT / "data" / "simulated" / "cosmos_telemetry.csv"
DEFAULT_UNITY_STREAMING_DIR = Path(r"D:\NTI\eksoskeleton\Assets\StreamingAssets")


def _build_asymmetry_demo_df(fs: float = 50.0, duration_sec: float = 6.0) -> pd.DataFrame:
    """Create a deterministic 50 Hz asymmetric gait bout (>15% stance asymmetry) for Unity demo."""
    n = int(round(duration_sec * fs))
    t = np.arange(n, dtype=np.float64) / fs
    stride_hz = 0.75
    phase_l = np.mod(t * stride_hz, 1.0)
    phase_r = np.mod(phase_l + 0.5, 1.0)

    # Asymmetric stance & ROM: Left side 70% stance / reduced ROM vs Right side 50% stance
    hip_l = 4.0 + 11.0 * np.cos(2.0 * np.pi * phase_l)
    hip_r = 6.0 + 21.0 * np.cos(2.0 * np.pi * phase_r)
    knee_l = 4.0 + 34.0 * np.exp(-0.5 * ((phase_l - 0.80) / 0.09) ** 2)
    knee_r = 4.0 + 56.0 * np.exp(-0.5 * ((phase_r - 0.80) / 0.09) ** 2)

    fp_l = np.where(phase_l < 0.70, 610.0 * np.sin(np.pi * phase_l / 0.70), 0.0)
    fp_r = np.where(phase_r < 0.50, 610.0 * np.sin(np.pi * phase_r / 0.50), 0.0)

    return pd.DataFrame(
        {
            "patient_id": ["SIM_P016"] * n,
            "session_id": ["SIM_P016_ASYM_DEMO"] * n,
            "timestamp_sec": t,
            "robot_hip_angle_l_deg": np.round(hip_l, 2),
            "robot_hip_angle_r_deg": np.round(hip_r, 2),
            "robot_knee_angle_l_deg": np.round(knee_l, 2),
            "robot_knee_angle_r_deg": np.round(knee_r, 2),
            "foot_pressure_l_n": np.round(fp_l, 1),
            "foot_pressure_r_n": np.round(fp_r, 1),
            "motor_temp_c": np.full(n, 43.5),
            "motor_current_a": np.full(n, 5.4),
            "error_code": ["NONE"] * n,
            "provenance": ["simulated"] * n,
        }
    )


def build_unity_payload(
    telemetry: pd.DataFrame | Iterable[Mapping[str, Any]],
    *,
    scenario_id: str = "session",
    label: str | None = None,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """
    Analyze one session with AI 1 + AI 4 and return a Unity-consumable JSON dict.
    """
    df = telemetry.copy() if isinstance(telemetry, pd.DataFrame) else pd.DataFrame(list(telemetry))
    if df.empty:
        raise ValueError("Cannot build Unity payload from empty telemetry.")

    if "timestamp_sec" in df.columns:
        df = df.sort_values("timestamp_sec", kind="mergesort").reset_index(drop=True)
        t = df["timestamp_sec"].astype(float).to_numpy()
    else:
        t = np.arange(len(df), dtype=np.float64) / DEFAULT_SAMPLING_HZ

    gait_summary = analyze_session(df, limits_path=limits_path)
    fs = float(gait_summary["sampling_hz"] or DEFAULT_SAMPLING_HZ)

    # Smooth robot actuator channels with the same 4th-order 8 Hz Butterworth DSP filter
    hip_l = butter_lowpass_filter(df["robot_hip_angle_l_deg"].to_numpy(), fs=fs, cutoff_hz=DEFAULT_LOWPASS_HZ)
    hip_r = butter_lowpass_filter(df["robot_hip_angle_r_deg"].to_numpy(), fs=fs, cutoff_hz=DEFAULT_LOWPASS_HZ)
    knee_l = butter_lowpass_filter(df["robot_knee_angle_l_deg"].to_numpy(), fs=fs, cutoff_hz=DEFAULT_LOWPASS_HZ)
    knee_r = butter_lowpass_filter(df["robot_knee_angle_r_deg"].to_numpy(), fs=fs, cutoff_hz=DEFAULT_LOWPASS_HZ)

    temps = (
        df["motor_temp_c"].astype(float).to_numpy()
        if "motor_temp_c" in df.columns
        else np.full(len(df), 42.0)
    )
    currents = (
        df["motor_current_a"].astype(float).to_numpy()
        if "motor_current_a" in df.columns
        else np.full(len(df), 5.0)
    )
    err_codes = (
        df["error_code"].fillna("NONE").astype(str).tolist()
        if "error_code" in df.columns
        else ["NONE"] * len(df)
    )

    alerts = check_patient(
        gait_metrics=gait_summary,
        telemetry=df.to_dict(orient="records"),
        limits_path=limits_path,
    )

    joint_health_payload: dict[str, Any] | None = None
    try:
        jh = score_joint_health(df, limits_path=limits_path)
        joint_health_payload = {
            "basis": jh["hip_l"]["basis"],
            "hip_l": {"score": jh["hip_l"]["score"], "status": jh["hip_l"]["status"], "basis": jh["hip_l"]["basis"]},
            "hip_r": {"score": jh["hip_r"]["score"], "status": jh["hip_r"]["status"], "basis": jh["hip_r"]["basis"]},
            "knee_l": {"score": jh["knee_l"]["score"], "status": jh["knee_l"]["status"], "basis": jh["knee_l"]["basis"]},
            "knee_r": {"score": jh["knee_r"]["score"], "status": jh["knee_r"]["status"], "basis": jh["knee_r"]["basis"]},
        }
    except Exception:
        joint_health_payload = None

    limits = load_limits(limits_path)
    hw_cfg = limits.get("hardware_limits", {})
    temp_max = float(hw_cfg.get("motor_temp_max_c", 65.0))
    curr_max = float(hw_cfg.get("motor_current_peak_a", 12.0))
    safe_codes = {str(c).upper() for c in hw_cfg.get("safe_error_codes", ["NONE", ""])}

    asym_flag = bool(gait_summary.get("asymmetry_flag"))
    fatigue_flag = bool(gait_summary.get("fatigue_flag"))

    frames: list[dict[str, Any]] = []
    for i in range(len(df)):
        temp_c = float(temps[i])
        curr_a = float(currents[i])
        err = err_codes[i].strip() or "NONE"
        hw_crit = (temp_c > temp_max) or (curr_a > curr_max) or (err.upper() not in safe_codes)

        if hw_crit:
            alert_level = "critical"
        elif asym_flag or fatigue_flag:
            alert_level = "warning"
        else:
            alert_level = "nominal"

        frames.append(
            {
                "t": round(float(t[i] - t[0]), 3),
                "hip_l": round(float(hip_l[i]), 2),
                "hip_r": round(float(hip_r[i]), 2),
                "knee_l": round(float(knee_l[i]), 2),
                "knee_r": round(float(knee_r[i]), 2),
                "motor_temp_c": round(temp_c, 2),
                "motor_current_a": round(curr_a, 2),
                "error_code": err,
                "asym_flag": asym_flag,
                "thermal_flag": bool(temp_c > temp_max),
                "alert_level": alert_level,
            }
        )

    return {
        "scenario_id": scenario_id,
        "label": label or str(gait_summary.get("session_id") or scenario_id),
        "patient_id": gait_summary.get("patient_id") or "UNKNOWN",
        "session_id": gait_summary.get("session_id") or scenario_id,
        "sampling_hz": fs,
        "provenance": gait_summary.get("source_provenance", "simulated"),
        "angle_domain": gait_summary.get("angle_domain", "robot_actuator"),
        "requires_clinician_signoff": True,
        "thresholds": {
            "motor_temp_max_c": temp_max,
            "motor_current_peak_a": curr_max,
            "gait_asymmetry_max_pct": float(limits.get("clinical_thresholds", {}).get("gait_asymmetry_max_pct", 15.0)),
            "threshold_provenance": limits.get("metadata", {}).get("hardware_threshold_provenance", "simulated_demo_threshold"),
        },
        "gait_summary": {
            "cadence_steps_min": gait_summary.get("cadence_steps_min") or 0.0,
            "stance_pct_l": gait_summary.get("stance_pct_l") or 0.0,
            "stance_pct_r": gait_summary.get("stance_pct_r") or 0.0,
            "symmetry_index": gait_summary.get("symmetry_index") or 0.0,
            "hip_rom_deg": gait_summary.get("hip_rom_deg") or 0.0,
            "knee_rom_deg": gait_summary.get("knee_rom_deg") or 0.0,
            "peak_knee_ang_vel_deg_s": gait_summary.get("peak_knee_ang_vel_deg_s") or 0.0,
            "fatigue_drop_pct": gait_summary.get("fatigue_drop_pct") or 0.0,
            "segmentation_method": gait_summary.get("segmentation_method") or "unknown",
        },
        "joint_health": joint_health_payload,
        "alerts": [
            {
                "id": a["id"],
                "severity": a["severity"],
                "title": a["title"],
                "reason": a["reason"],
                "recommendation": a["recommendation"],
            }
            for a in alerts
        ],
        "frames": frames,
    }


def _load_session_df_from_db(patient_id: str, session_id: str, db_path: Path = DEFAULT_DB_PATH) -> pd.DataFrame:
    if not patient_id or any(c in patient_id for c in "*%? "):
        raise ValueError(f"Invalid single patient_id: {patient_id!r}")
    con = sqlite3.connect(db_path)
    try:
        df = pd.read_sql_query(
            """
            SELECT * FROM exoskeleton_telemetry
            WHERE patient_id = ? AND session_id = ?
            ORDER BY timestamp_sec ASC
            """,
            con,
            params=(patient_id, session_id),
        )
    finally:
        con.close()
    if df.empty:
        raise ValueError(f"No telemetry found in DB for patient_id={patient_id!r}, session_id={session_id!r}")
    return df


def build_demo_bundle(
    *,
    sim_csv_path: Path = DEFAULT_SIM_CSV,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """Build a 4-scenario Unity replay bundle (Normal, Thermal Fault, Overcurrent, Asymmetry)."""
    df = pd.read_csv(sim_csv_path)
    scenarios = [
        build_unity_payload(
            df[df["session_id"] == "SIM_P001_S01"],
            scenario_id="normal",
            label="1. Normal 50Hz Gait (SIM_P001_S01)",
            limits_path=limits_path,
        ),
        build_unity_payload(
            df[df["session_id"] == "SIM_P001_S05"],
            scenario_id="thermal_fault",
            label="2. Thermal Spike >65C (SIM_P001_S05)",
            limits_path=limits_path,
        ),
        build_unity_payload(
            df[df["session_id"] == "SIM_P001_S10"],
            scenario_id="overcurrent_fault",
            label="3. Overcurrent >12A (SIM_P001_S10)",
            limits_path=limits_path,
        ),
        build_unity_payload(
            _build_asymmetry_demo_df(),
            scenario_id="asymmetry_warning",
            label="4. Asymmetry >15% (SIM_P016 Demo)",
            limits_path=limits_path,
        ),
    ]
    return {
        "schema_version": "cosmos_unity_replay_v1",
        "provenance": "simulated",
        "requires_clinician_signoff": True,
        "scenarios": scenarios,
    }


def export_unity_bundle(
    out_dir: Path = DEFAULT_UNITY_STREAMING_DIR,
    *,
    sim_csv_path: Path = DEFAULT_SIM_CSV,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> tuple[Path, Path]:
    """Write `exo_replay_bundle.json` and default `exo_replay.json` to Unity StreamingAssets."""
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = build_demo_bundle(sim_csv_path=sim_csv_path, limits_path=limits_path)
    bundle_path = out_dir / "exo_replay_bundle.json"
    single_path = out_dir / "exo_replay.json"

    bundle_path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
    single_path.write_text(json.dumps(bundle["scenarios"][0], indent=2), encoding="utf-8")
    return bundle_path, single_path


def serve_unity_bundle(host: str = "127.0.0.1", port: int = 8765) -> None:
    """Serve the Unity AI 1 + AI 4 replay JSON locally for live Unity HTTP polling."""
    bundle = build_demo_bundle()
    payload_bytes = json.dumps(bundle).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload_bytes)))
            self.end_headers()
            self.wfile.write(payload_bytes)

        def log_message(self, fmt: str, *args: Any) -> None:
            return

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"Serving Cosmos AI 1+4 Unity replay at http://{host}:{port}/ (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Export or serve AI 1 + AI 4 telemetry for Unity.")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_UNITY_STREAMING_DIR)
    parser.add_argument("--patient-id", type=str, default=None)
    parser.add_argument("--session-id", type=str, default=None)
    parser.add_argument("--serve", action="store_true", help="Serve bundle over local HTTP")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.serve:
        serve_unity_bundle(port=args.port)
        return

    if args.patient_id and args.session_id:
        df = _load_session_df_from_db(args.patient_id, args.session_id)
        payload = build_unity_payload(df, scenario_id=args.session_id)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out_path = args.out_dir / "exo_replay.json"
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Wrote {out_path} ({len(payload['frames'])} frames)")
    else:
        bundle_path, single_path = export_unity_bundle(args.out_dir)
        print(f"Exported Unity AI bundle -> {bundle_path}")
        print(f"Exported default session -> {single_path}")


if __name__ == "__main__":
    main()
