"""Tests for the 50 Hz MQTT telemetry bridge, local loopback broker, and AI 1+4 stream."""

from __future__ import annotations

import json
import threading
import time

import pytest

from src.gait.mqtt_bridge import (
    LiveTelemetryBridgeProcessor,
    LocalLoopbackBroker,
    _create_paho_client,
    stream_replay_over_mqtt,
)


def test_live_processor_applies_ai1_ai4_guardrails_and_thresholds() -> None:
    proc = LiveTelemetryBridgeProcessor(
        patient_id="SIM_P016",
        provenance="measured",
        angle_domain="robot_actuator",
    )

    nominal = proc.process_sample(
        {
            "hip_l": 12.0,
            "hip_r": -5.0,
            "knee_l": 20.0,
            "knee_r": 4.0,
            "motor_temp_c": 41.2,
            "motor_current_a": 5.1,
            "error_code": "NONE",
        }
    )
    assert nominal["alert_level"] == "nominal"
    assert nominal["provenance"] == "measured"
    assert nominal["angle_domain"] == "robot_actuator"
    assert nominal["requires_clinician_signoff"] is True

    thermal_spike = proc.process_sample(
        {
            "hip_l": 14.0,
            "hip_r": -6.0,
            "knee_l": 24.0,
            "knee_r": 5.0,
            "motor_temp_c": 67.5,
            "motor_current_a": 5.4,
            "error_code": "NONE",
        }
    )
    assert thermal_spike["alert_level"] == "critical"
    assert thermal_spike["thermal_flag"] is True
    assert thermal_spike["joint_health"] is not None
    assert thermal_spike["joint_health"]["hip_l"]["status"] == "Critical"
    assert any(a["id"] == "FLAG_ACTUATOR_THERMAL_CURRENT" for a in thermal_spike["alerts"])


def test_live_processor_enforces_single_patient_isolation() -> None:
    proc = LiveTelemetryBridgeProcessor(patient_id="SIM_P016")
    with pytest.raises(ValueError, match="Single-patient isolation"):
        proc.process_sample({"patient_id": "EXOSTIM_S01", "hip_l": 10.0})


def test_mqtt_loopback_replay_delivers_unity_frames() -> None:
    broker = LocalLoopbackBroker(host="127.0.0.1", port=0)
    port = broker.start()
    received: list[dict] = []
    done = threading.Event()

    sub = _create_paho_client("test_unity_sub")

    def _on_connect(c, _ud, _flags, _rc, _props=None) -> None:
        c.subscribe("cosmos/exo/telemetry", qos=0)

    def _on_msg(_c, _ud, msg) -> None:
        received.append(json.loads(msg.payload.decode("utf-8")))
        if len(received) >= 200:
            done.set()

    sub.on_connect = _on_connect
    sub.on_message = _on_msg
    sub.connect("127.0.0.1", port, keepalive=30)
    sub.loop_start()
    time.sleep(0.15)

    try:
        published = stream_replay_over_mqtt(
            broker_host="127.0.0.1",
            broker_port=port,
            topic="cosmos/exo/telemetry",
            scenario_id="thermal_fault",
            hz=500.0,  # fast in test
            loop=False,
        )
        assert published == 200
        assert done.wait(timeout=5.0)
        assert len(received) == 200
        assert received[0]["angle_domain"] == "robot_actuator"
        assert received[0]["requires_clinician_signoff"] is True
        assert any(f["alert_level"] == "critical" and f["thermal_flag"] for f in received)
    finally:
        sub.loop_stop()
        sub.disconnect()
        broker.stop()
