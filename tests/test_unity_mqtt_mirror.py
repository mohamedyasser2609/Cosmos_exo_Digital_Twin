"""Tests for pure-Python LAN-capable Unity MQTT Live Mirror (stdlib only, zero paho-mqtt required)."""

from __future__ import annotations

import json
import socket
import struct
import time

from fastapi.testclient import TestClient

from src.gait.mqtt_bridge import _encode_remaining_length
from src.gait.unity_mqtt_mirror import UnityMqttMirror, _encode_connect_packet
from src.web.app import create_app


def _encode_subscribe_packet(topic_filter: str, packet_id: int = 1) -> bytes:
    tf_bytes = topic_filter.encode("utf-8")
    body = struct.pack("!H", packet_id) + struct.pack("!H", len(tf_bytes)) + tf_bytes + b"\x00"
    return b"\x82" + _encode_remaining_length(len(body)) + body


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("Socket closed before expected bytes arrived")
        buf.extend(chunk)
    return bytes(buf)


def _read_mqtt_publish_payload(sock: socket.socket) -> tuple[str, dict]:
    first = _recv_exact(sock, 1)[0]
    pkt_type = (first >> 4) & 0x0F
    assert pkt_type == 3, f"Expected MQTT PUBLISH (3), got {pkt_type}"
    # Decode variable-length Remaining Length
    mult = 1
    rem_len = 0
    for _ in range(4):
        b = _recv_exact(sock, 1)[0]
        rem_len += (b & 0x7F) * mult
        if (b & 0x80) == 0:
            break
        mult *= 128
    body = _recv_exact(sock, rem_len)
    t_len = struct.unpack("!H", body[:2])[0]
    topic = body[2 : 2 + t_len].decode("utf-8")
    payload = json.loads(body[2 + t_len :].decode("utf-8"))
    return topic, payload


def test_unity_mqtt_mirror_streams_demo_live_thermal_to_raw_tcp_subscriber() -> None:
    mirror = UnityMqttMirror(bind_host="127.0.0.1", port=0, topic="cosmos/exo/telemetry", remote_host=None)
    assert mirror.ensure_started() is True
    port = mirror.status()["broker_port"]
    assert port > 0

    sub = socket.create_connection(("127.0.0.1", port), timeout=3.0)
    sub.settimeout(3.0)
    try:
        # Raw TCP MQTT v3.1.1 CONNECT + SUBSCRIBE
        sub.sendall(_encode_connect_packet("unity-test-sub"))
        connack = _recv_exact(sub, 4)
        assert connack == b"\x20\x02\x00\x00"

        sub.sendall(_encode_subscribe_packet("cosmos/exo/telemetry", packet_id=7))
        suback = _recv_exact(sub, 5)
        assert suback[:2] == b"\x90\x03"

        # Wait briefly for broker client map to register subscription
        time.sleep(0.05)

        app = create_app(unity_mirror=mirror)
        client = TestClient(app)

        st_resp = client.get("/api/unity/mirror-status")
        assert st_resp.status_code == 200
        st = st_resp.json()
        assert st["mode"] == "lan_broker"
        assert st["lan_ip"]
        assert st["connect_hint"].endswith(f":{port}")
        assert st["connected_clients"] >= 1
        assert st["topic"] == "cosmos/exo/telemetry"
        assert st["running"] is True

        # Stream 20 ticks of DEMO_LIVE_THERMAL (covers both cool healthy ticks 0..11 and thermal hold ticks 15..19)
        r_live = client.get(
            "/api/telemetry/live-stream?patient_id=DEMO_LIVE_THERMAL&max_ticks=20&interval_ms=0&mirror_unity=true"
        )
        assert r_live.status_code == 200

        received: list[dict] = []
        for _ in range(20):
            topic, msg = _read_mqtt_publish_payload(sub)
            assert topic == "cosmos/exo/telemetry"
            received.append(msg)

        assert len(received) == 20
        required_keys = {
            "t",
            "patient_id",
            "session_id",
            "hip_l",
            "hip_r",
            "knee_l",
            "knee_r",
            "motor_temp_c",
            "motor_current_a",
            "error_code",
            "asym_flag",
            "symmetry_index",
            "fatigue_flag",
            "fatigue_drop_pct",
            "provenance",
            "angle_domain",
            "alert_level",
            "alerts",
            "joint_health",
            "requires_clinician_signoff",
        }
        for msg in received:
            assert required_keys.issubset(msg.keys())
            assert msg["patient_id"] == "DEMO_LIVE_THERMAL"
            assert msg["provenance"] == "simulated"
            assert msg["angle_domain"] == "robot_actuator"
            assert msg["requires_clinician_signoff"] is True
            jh = msg["joint_health"]
            assert "basis" in jh
            for j in ("hip_l", "hip_r", "knee_l", "knee_r"):
                assert {"score", "status", "basis"}.issubset(jh[j].keys())

        # First tick is nominal & cool; later thermal-hold ticks are critical with FLAG_ACTUATOR_THERMAL_CURRENT
        assert received[0]["alert_level"] == "nominal"
        critical_msgs = [m for m in received if m["alert_level"] == "critical"]
        assert critical_msgs, "Expected critical thermal-hold frames mirrored to Unity"
        assert any(
            any(a["id"] == "FLAG_ACTUATOR_THERMAL_CURRENT" for a in m["alerts"])
            for m in critical_msgs
        )
        assert mirror.status()["frames_published"] == 20
    finally:
        try:
            sub.close()
        except Exception:
            pass
        mirror.stop()


def test_real_patients_rejected_and_publish_zero_unity_frames() -> None:
    mirror = UnityMqttMirror(bind_host="127.0.0.1", port=0, topic="cosmos/exo/telemetry", remote_host=None)
    try:
        app = create_app(unity_mirror=mirror)
        client = TestClient(app)

        for blocked_pid in ("EXOSTIM_S01", "SIM_P016"):
            r = client.get(f"/api/telemetry/live-stream?patient_id={blocked_pid}&max_ticks=2&interval_ms=0&mirror_unity=true")
            assert r.status_code == 400

        st = client.get("/api/unity/mirror-status").json()
        assert st["frames_published"] == 0
        assert st["lan_ip"]
        assert st["connect_hint"]
        assert st["topic"] == "cosmos/exo/telemetry"
        assert st["mode"] == "lan_broker"
    finally:
        mirror.stop()
