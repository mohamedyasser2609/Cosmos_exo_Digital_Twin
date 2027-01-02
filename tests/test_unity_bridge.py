"""Tests for the AI 1 + AI 4 -> Unity 50 Hz replay bridge."""

from __future__ import annotations

import json
from pathlib import Path

from src.gait.unity_bridge import build_demo_bundle, export_unity_bundle


def test_demo_bundle_contains_all_four_clinical_hardware_scenarios() -> None:
    bundle = build_demo_bundle()
    assert bundle["schema_version"] == "cosmos_unity_replay_v1"
    assert bundle["requires_clinician_signoff"] is True

    by_id = {s["scenario_id"]: s for s in bundle["scenarios"]}
    assert set(by_id.keys()) == {"normal", "thermal_fault", "overcurrent_fault", "asymmetry_warning"}

    normal = by_id["normal"]
    assert normal["sampling_hz"] == 50.0
    assert normal["angle_domain"] == "robot_actuator"
    assert normal["alerts"] == []
    assert normal["joint_health"] is not None
    assert normal["joint_health"]["basis"] == "shared_device_telemetry"
    assert set(normal["joint_health"].keys()) >= {"basis", "hip_l", "hip_r", "knee_l", "knee_r"}
    assert all(f["alert_level"] == "nominal" for f in normal["frames"])

    thermal = by_id["thermal_fault"]
    assert "FLAG_ACTUATOR_THERMAL_CURRENT" in [a["id"] for a in thermal["alerts"]]
    assert any(f["alert_level"] == "critical" and f["thermal_flag"] for f in thermal["frames"])

    overcurr = by_id["overcurrent_fault"]
    assert "FLAG_ACTUATOR_THERMAL_CURRENT" in [a["id"] for a in overcurr["alerts"]]
    assert any(f["alert_level"] == "critical" for f in overcurr["frames"])

    asym = by_id["asymmetry_warning"]
    assert asym["gait_summary"]["symmetry_index"] > 15.0
    assert "FLAG_ASYMMETRY" in [a["id"] for a in asym["alerts"]]
    assert all(f["alert_level"] == "warning" and f["asym_flag"] for f in asym["frames"])


def test_export_unity_bundle_writes_valid_json_files(tmp_path: Path) -> None:
    bundle_path, single_path = export_unity_bundle(tmp_path)
    assert bundle_path.is_file()
    assert single_path.is_file()

    bundle_data = json.loads(bundle_path.read_text(encoding="utf-8"))
    single_data = json.loads(single_path.read_text(encoding="utf-8"))
    assert len(bundle_data["scenarios"]) == 4
    assert single_data["scenario_id"] == "normal"
    assert len(single_data["frames"]) == 200
