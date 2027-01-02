"""
Pure-Python LAN-Capable Unity MQTT Live Mirror (stdlib only, 100% offline).

Mirrors `DEMO_LIVE_*` Web Cockpit SSE telemetry ticks in real time to Unity's
`MqttTelemetryClient.cs` over MQTT v3.1.1 — supporting BOTH:
  1. Built-in LAN Broker mode (`0.0.0.0:1883` default) via `LocalLoopbackBroker`
     so a single laptop (`127.0.0.1:1883`) or a second laptop on the same LAN
     (`<lan_ip>:1883`) can connect directly with zero external broker required.
  2. External / Remote Broker mode (when `UNITY_MQTT_REMOTE_HOST` is set or if
     port 1883 is already bound locally by Mosquitto), publishing QoS-0 frames
     over a persistent raw-TCP MQTT v3.1.1 connection with auto-reconnect.
"""

from __future__ import annotations

import json
import os
import socket
import struct
import threading
import time
from typing import Any, Mapping

from src.gait.mqtt_bridge import (
    LocalLoopbackBroker,
    _encode_publish_packet,
    _encode_remaining_length,
)

DEFAULT_BIND_HOST = "0.0.0.0"
DEFAULT_MQTT_PORT = 1883
DEFAULT_MQTT_TOPIC = "cosmos/exo/telemetry"


def detect_lan_ip() -> str:
    """Auto-detect primary LAN IPv4 via non-transmitting UDP socket; fallback to 127.0.0.1 offline."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("0."):
            return str(ip)
    except OSError:
        pass
    finally:
        try:
            sock.close()
        except OSError:
            pass
    return "127.0.0.1"


def _encode_connect_packet(client_id: str = "cosmos-web-mirror", keepalive: int = 60) -> bytes:
    """Encode a minimal MQTT v3.1.1 CONNECT packet (Clean Session = 1)."""
    proto_name = b"\x00\x04MQTT"
    proto_level = b"\x04"
    connect_flags = b"\x02"  # clean session
    ka_bytes = struct.pack("!H", keepalive)
    cid_bytes = client_id.encode("utf-8")
    payload = struct.pack("!H", len(cid_bytes)) + cid_bytes
    body = proto_name + proto_level + connect_flags + ka_bytes + payload
    return b"\x10" + _encode_remaining_length(len(body)) + body


class _RawMqttTcpPublisher:
    """Persistent raw-TCP MQTT v3.1.1 QoS-0 publisher with non-crashing auto-reconnect."""

    def __init__(self, host: str, port: int, client_id: str = "cosmos-web-mirror") -> None:
        self.host = host
        self.port = int(port)
        self.client_id = client_id
        self._sock: socket.socket | None = None
        self._lock = threading.Lock()
        self._last_attempt = 0.0
        self.last_error: str | None = None

    @property
    def is_connected(self) -> bool:
        return self._sock is not None

    def connect(self, timeout: float = 1.5) -> bool:
        with self._lock:
            return self._connect_locked(timeout=timeout)

    def _connect_locked(self, timeout: float = 1.5) -> bool:
        self._close_locked()
        self._last_attempt = time.monotonic()
        try:
            sock = socket.create_connection((self.host, self.port), timeout=timeout)
            sock.settimeout(timeout)
            sock.sendall(_encode_connect_packet(self.client_id))
            connack = sock.recv(4)
            if len(connack) < 4 or connack[0] != 0x20 or connack[3] != 0x00:
                raise ConnectionError(f"Unexpected MQTT CONNACK from {self.host}:{self.port}: {connack!r}")
            sock.settimeout(0.8)
            self._sock = sock
            self.last_error = None
            return True
        except Exception as exc:
            self.last_error = f"{type(exc).__name__}: {exc}"
            self._close_locked()
            return False

    def publish(self, topic: str, payload: bytes) -> bool:
        packet = _encode_publish_packet(topic, payload)
        with self._lock:
            if self._sock is None:
                # Throttle reconnect attempts to avoid stalling SSE loop when remote broker is down
                if time.monotonic() - self._last_attempt < 1.5:
                    return False
                if not self._connect_locked(timeout=0.8):
                    return False
            try:
                assert self._sock is not None
                self._sock.sendall(packet)
                self.last_error = None
                return True
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                self._close_locked()
                # Immediate single reconnect attempt on broken pipe
                if self._connect_locked(timeout=0.8):
                    try:
                        assert self._sock is not None
                        self._sock.sendall(packet)
                        return True
                    except Exception as exc2:
                        self.last_error = f"{type(exc2).__name__}: {exc2}"
                        self._close_locked()
                return False

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.sendall(b"\xE0\x00")  # MQTT DISCONNECT
            except Exception:
                pass
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None


def format_unity_live_frame(
    *,
    frame: Mapping[str, Any],
    patient_id: str,
    session_id: str,
    gait_summary: Mapping[str, Any],
    joint_health: Mapping[str, Any],
    live_alerts: list[Mapping[str, Any]],
) -> dict[str, Any]:
    """Format a live-stream SSE tick to match Unity's `MqttTelemetryClient.cs` schema."""
    alert_ids = {str(a.get("id") or "") for a in live_alerts}
    if any(bool(a.get("blocks_exoskeleton")) or str(a.get("severity") or "").lower() == "critical" for a in live_alerts):
        alert_level = "critical"
    elif live_alerts:
        alert_level = "warning"
    else:
        alert_level = "nominal"

    sym = gait_summary.get("symmetry_index")
    fat = gait_summary.get("fatigue_drop_pct")
    asym_flag = bool(
        gait_summary.get("asymmetry_flag")
        or "FLAG_ASYMMETRY" in alert_ids
        or (isinstance(sym, (int, float)) and float(sym) > 15.0)
    )
    fatigue_flag = bool(
        gait_summary.get("fatigue_flag")
        or "FLAG_FATIGUE" in alert_ids
        or (isinstance(fat, (int, float)) and float(fat) >= 15.0)
    )

    basis = "shared_device_telemetry"
    formatted_jh: dict[str, Any] = {"basis": basis}
    for jkey in ("hip_l", "hip_r", "knee_l", "knee_r"):
        raw_j = joint_health.get(jkey) if isinstance(joint_health, Mapping) else None
        if isinstance(raw_j, Mapping):
            j_basis = str(raw_j.get("basis") or basis)
            formatted_jh["basis"] = j_basis
            formatted_jh[jkey] = {
                "score": round(float(raw_j.get("score", 0.0)), 2),
                "status": str(raw_j.get("status") or "Unknown"),
                "basis": j_basis,
            }
        else:
            formatted_jh[jkey] = {"score": 0.0, "status": "Unknown", "basis": basis}

    return {
        "t": round(float(frame.get("t", frame.get("ts", 0.0))), 3),
        "patient_id": patient_id,
        "session_id": session_id,
        "hip_l": round(float(frame.get("hip_l", 0.0)), 2),
        "hip_r": round(float(frame.get("hip_r", 0.0)), 2),
        "knee_l": round(float(frame.get("knee_l", 0.0)), 2),
        "knee_r": round(float(frame.get("knee_r", 0.0)), 2),
        "motor_temp_c": round(float(frame.get("motor_temp_c", 0.0)), 2),
        "motor_current_a": round(float(frame.get("motor_current_a", 0.0)), 2),
        "error_code": str(frame.get("error_code") or "NONE"),
        "asym_flag": asym_flag,
        "symmetry_index": round(float(sym), 2) if isinstance(sym, (int, float)) else 0.0,
        "fatigue_flag": fatigue_flag,
        "fatigue_drop_pct": round(float(fat), 2) if isinstance(fat, (int, float)) else 0.0,
        "provenance": "simulated",
        "angle_domain": "robot_actuator",
        "alert_level": alert_level,
        "alerts": [
            {
                "id": str(a.get("id") or ""),
                "severity": str(a.get("severity") or "warning"),
                "reason": str(a.get("reason") or a.get("title") or ""),
            }
            for a in live_alerts
        ],
        "joint_health": formatted_jh,
        "requires_clinician_signoff": True,
    }


class UnityMqttMirror:
    """
    Web-side MQTT live mirror for Unity (`MqttTelemetryClient.cs`).
    Supports built-in LAN broker mode (`0.0.0.0:1883`) and external/remote broker mode.
    """

    def __init__(
        self,
        *,
        bind_host: str | None = None,
        port: int | None = None,
        topic: str | None = None,
        remote_host: str | None = None,
    ) -> None:
        self.bind_host = bind_host if bind_host is not None else os.environ.get("UNITY_MQTT_BIND_HOST", DEFAULT_BIND_HOST)
        env_port = os.environ.get("UNITY_MQTT_PORT")
        self.port = int(port) if port is not None else int(env_port) if env_port else DEFAULT_MQTT_PORT
        self.topic = topic if topic is not None else os.environ.get("UNITY_MQTT_TOPIC", DEFAULT_MQTT_TOPIC)
        env_remote = os.environ.get("UNITY_MQTT_REMOTE_HOST", "").strip()
        self.remote_host: str | None = (
            remote_host.strip() if isinstance(remote_host, str) and remote_host.strip()
            else (env_remote or None)
        )
        self.mode: str = "remote_broker" if self.remote_host else "lan_broker"
        self._broker: LocalLoopbackBroker | None = None
        self._remote_pub: _RawMqttTcpPublisher | None = None
        self._lock = threading.Lock()
        self.frames_published: int = 0
        self.last_error: str | None = None

    def ensure_started(self) -> bool:
        """Start built-in LAN broker or connect remote TCP publisher safely without crashing the app."""
        with self._lock:
            if self.mode == "remote_broker":
                target = self.remote_host or "127.0.0.1"
                if self._remote_pub is None or self._remote_pub.host != target or self._remote_pub.port != self.port:
                    self._remote_pub = _RawMqttTcpPublisher(target, self.port)
                if self._remote_pub.is_connected:
                    return True
                ok = self._remote_pub.connect(timeout=1.0)
                self.last_error = self._remote_pub.last_error
                return ok

            # Built-in LAN Broker mode
            if self._broker is not None and self._broker.is_running:
                return True
            broker = LocalLoopbackBroker(host=self.bind_host, port=self.port)
            try:
                actual_port = broker.start(timeout_sec=3.0)
                self._broker = broker
                self.port = actual_port
                self.last_error = None
                return True
            except Exception as exc:
                self.last_error = f"{type(exc).__name__}: {exc}"
                # If port is already bound locally (e.g. Mosquitto on 1883), fall back to remote TCP publish to 127.0.0.1
                if self.port != 0 and ("Address already in use" in str(exc) or "Errno 98" in str(exc) or "10048" in str(exc)):
                    self.mode = "remote_broker"
                    self.remote_host = "127.0.0.1"
                    self._remote_pub = _RawMqttTcpPublisher("127.0.0.1", self.port)
                    ok = self._remote_pub.connect(timeout=1.0)
                    self.last_error = self._remote_pub.last_error
                    return ok
                return False

    def publish_frame(self, payload_dict: Mapping[str, Any], topic: str | None = None) -> bool:
        """Publish one Unity-formatted JSON frame over the active broker/remote TCP client."""
        target_topic = topic or self.topic
        try:
            payload_bytes = json.dumps(payload_dict, separators=(",", ":")).encode("utf-8")
        except Exception as exc:
            self.last_error = f"JSON encode error: {exc}"
            return False

        if self.mode == "lan_broker":
            broker = self._broker
            if broker is None or not broker.is_running:
                if not self.ensure_started():
                    return False
                broker = self._broker
            if self.mode == "lan_broker" and broker is not None:
                ok = broker.broadcast_publish(target_topic, payload_bytes)
                if ok:
                    self.frames_published += 1
                return ok

        # Remote broker mode
        pub = self._remote_pub
        if pub is None:
            self.ensure_started()
            pub = self._remote_pub
        if pub is None:
            return False
        ok = pub.publish(target_topic, payload_bytes)
        self.last_error = pub.last_error
        if ok:
            self.frames_published += 1
        return ok

    def configure(
        self,
        remote_host: str | None = None,
        port: int = DEFAULT_MQTT_PORT,
        topic: str = DEFAULT_MQTT_TOPIC,
    ) -> dict[str, Any]:
        """Switch target broker configuration at runtime."""
        self.stop()
        with self._lock:
            self.remote_host = remote_host.strip() if isinstance(remote_host, str) and remote_host.strip() else None
            self.port = int(port)
            self.topic = topic.strip() or DEFAULT_MQTT_TOPIC
            self.mode = "remote_broker" if self.remote_host else "lan_broker"
            self.last_error = None
        return self.status()

    def status(self) -> dict[str, Any]:
        lan_ip = detect_lan_ip()
        active_port = self._broker.port if (self._broker is not None and self._broker.is_running) else self.port
        if self.mode == "remote_broker":
            connect_host = self.remote_host or "127.0.0.1"
            running = bool(self._remote_pub is not None and self._remote_pub.is_connected)
            connected_clients = 1 if running else 0
        else:
            connect_host = "127.0.0.1" if self.bind_host == "127.0.0.1" else lan_ip
            running = bool(self._broker is not None and self._broker.is_running)
            connected_clients = self._broker.connected_clients if running and self._broker is not None else 0

        return {
            "mode": self.mode,
            "bind_host": self.bind_host,
            "lan_ip": lan_ip,
            "connect_hint": f"{connect_host}:{active_port}",
            "broker_port": active_port,
            "topic": self.topic,
            "running": running,
            "connected_clients": connected_clients,
            "frames_published": self.frames_published,
            "last_error": self.last_error,
        }

    def stop(self) -> None:
        with self._lock:
            if self._broker is not None:
                try:
                    self._broker.stop()
                except Exception:
                    pass
                self._broker = None
            if self._remote_pub is not None:
                try:
                    self._remote_pub.close()
                except Exception:
                    pass
                self._remote_pub = None
