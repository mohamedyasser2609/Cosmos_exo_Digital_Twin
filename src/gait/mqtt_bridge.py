"""
Live 50 Hz MQTT Telemetry Bridge & Replay Publisher (AI 1 + AI 4 -> Unity MQTTnet).

Supports two modes:
  1. `replay`: Streams `cosmos_telemetry.csv` scenarios (`normal`, `thermal_fault`,
     `overcurrent_fault`, `asymmetry_warning`) at 50 Hz over MQTT using the
     `unity_bridge.py` JSON schema.
  2. `bridge`: Subscribes to raw 50 Hz exoskeleton MQTT telemetry, filters joint
     channels through AI 1 (`butter_lowpass_filter` + `analyze_session`) and
     AI 4 (`check_patient` with `config/device_limits.yaml`), and republishes
     Unity-ready frames (`requires_clinician_signoff = True`).

Includes an optional lightweight pure-Python MQTT 3.1.1 loopback broker
(`--local-broker`) so local `Python -> MQTT -> Unity` testing on `127.0.0.1:1883`
works immediately even when Mosquitto is not installed.
"""

from __future__ import annotations

import argparse
import asyncio
from collections import deque
import json
from pathlib import Path
import struct
import threading
import time
from typing import Any, Callable, Mapping

import numpy as np
import pandas as pd
import paho.mqtt.client as mqtt

from src.clinical.safety_rules import DEFAULT_LIMITS_PATH, check_patient, load_limits
from src.gait.telemetry_features import (
    DEFAULT_LOWPASS_HZ,
    DEFAULT_SAMPLING_HZ,
    analyze_session,
    butter_lowpass_filter,
)
from src.gait.unity_bridge import DEFAULT_SIM_CSV, build_demo_bundle
from src.maintenance.motor_health import load_motor_model, score_joint_health


def _create_paho_client(client_id: str) -> mqtt.Client:
    """Create a paho-mqtt Client compatible with both v1.x and v2.x APIs."""
    callback_api = getattr(mqtt, "CallbackAPIVersion", None)
    if callback_api is not None:
        return mqtt.Client(callback_api_version=callback_api.VERSION2, client_id=client_id)
    return mqtt.Client(client_id=client_id)


def _topic_matches(topic: str, sub_filter: str) -> bool:
    """Match an MQTT topic against a subscription filter supporting '+' and '#'."""
    if sub_filter == "#" or topic == sub_filter:
        return True
    t_parts = topic.split("/")
    f_parts = sub_filter.split("/")
    for idx, f_seg in enumerate(f_parts):
        if f_seg == "#":
            return True
        if idx >= len(t_parts):
            return False
        if f_seg != "+" and f_seg != t_parts[idx]:
            return False
    return len(t_parts) == len(f_parts)


def _encode_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        byte = length % 128
        length //= 128
        if length > 0:
            byte |= 0x80
        out.append(byte)
        if length == 0:
            break
    return bytes(out)


def _encode_publish_packet(topic: str, payload: bytes) -> bytes:
    t_bytes = topic.encode("utf-8")
    body = struct.pack("!H", len(t_bytes)) + t_bytes + payload
    return b"\x30" + _encode_remaining_length(len(body)) + body


class LocalLoopbackBroker:
    """
    Minimal pure-Python MQTT 3.1.1 QoS-0/1 loopback broker for local testing.
    Runs in a daemon background thread and supports CONNECT, SUBSCRIBE (+/#),
    PUBLISH, PINGREQ, and DISCONNECT.
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 1883) -> None:
        self.host = host
        self.requested_port = port
        self.port = port
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._error: BaseException | None = None
        self._clients: dict[asyncio.StreamWriter, set[str]] = {}
        self._server: asyncio.base_events.Server | None = None

    def start(self, timeout_sec: float = 5.0) -> int:
        if self._thread is not None and self._thread.is_alive():
            return self.port
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(target=self._run_loop, name="CosmosLocalMqttBroker", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=timeout_sec):
            raise TimeoutError("Timed out starting LocalLoopbackBroker.")
        if self._error is not None:
            raise RuntimeError(f"LocalLoopbackBroker failed to bind {self.host}:{self.requested_port}: {self._error}")
        return self.port

    def stop(self) -> None:
        if self._loop is None:
            return

        async def _shutdown() -> None:
            for writer in list(self._clients.keys()):
                try:
                    writer.close()
                except Exception:
                    pass
            self._clients.clear()
            if self._server is not None:
                self._server.close()
                await self._server.wait_closed()

        try:
            fut = asyncio.run_coroutine_threadsafe(_shutdown(), self._loop)
            fut.result(timeout=2.0)
        except Exception:
            pass
        finally:
            try:
                self._loop.call_soon_threadsafe(self._loop.stop)
            except Exception:
                pass
            if self._thread is not None:
                self._thread.join(timeout=2.0)
            self._loop = None
            self._thread = None

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            self._server = loop.run_until_complete(asyncio.start_server(self._handle_client, self.host, self.requested_port))
            socks = self._server.sockets or []
            if socks:
                self.port = int(socks[0].getsockname()[1])
            self._ready.set()
            loop.run_forever()
        except BaseException as exc:
            self._error = exc
            self._ready.set()
        finally:
            loop.close()

    @staticmethod
    async def _read_remaining_length(reader: asyncio.StreamReader) -> int:
        multiplier = 1
        value = 0
        for _ in range(4):
            b = (await reader.readexactly(1))[0]
            value += (b & 0x7F) * multiplier
            if (b & 0x80) == 0:
                return value
            multiplier *= 128
        raise ValueError("Malformed MQTT remaining length")

    async def _handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._clients[writer] = set()
        try:
            while True:
                header = await reader.readexactly(1)
                first_byte = header[0]
                pkt_type = (first_byte >> 4) & 0x0F
                flags = first_byte & 0x0F
                rem_len = await self._read_remaining_length(reader)
                body = await reader.readexactly(rem_len) if rem_len > 0 else b""

                if pkt_type == 1:  # CONNECT
                    writer.write(b"\x20\x02\x00\x00")
                    await writer.drain()
                elif pkt_type == 3:  # PUBLISH
                    qos = (flags >> 1) & 0x03
                    t_len = struct.unpack("!H", body[:2])[0]
                    topic = body[2 : 2 + t_len].decode("utf-8", errors="replace")
                    pos = 2 + t_len
                    if qos > 0:
                        pkt_id = body[pos : pos + 2]
                        pos += 2
                        if qos == 1:
                            writer.write(b"\x40\x02" + pkt_id)
                            await writer.drain()
                    payload = body[pos:]
                    packet = _encode_publish_packet(topic, payload)
                    for sub_writer, filters in list(self._clients.items()):
                        if any(_topic_matches(topic, flt) for flt in filters):
                            try:
                                sub_writer.write(packet)
                                await sub_writer.drain()
                            except Exception:
                                pass
                elif pkt_type == 8:  # SUBSCRIBE
                    pkt_id = body[:2]
                    pos = 2
                    granted = bytearray()
                    while pos < len(body):
                        f_len = struct.unpack("!H", body[pos : pos + 2])[0]
                        pos += 2
                        flt = body[pos : pos + f_len].decode("utf-8", errors="replace")
                        pos += f_len + 1  # skip requested QoS byte
                        self._clients[writer].add(flt)
                        granted.append(0x00)
                    suback = b"\x90" + _encode_remaining_length(2 + len(granted)) + pkt_id + bytes(granted)
                    writer.write(suback)
                    await writer.drain()
                elif pkt_type == 10:  # UNSUBSCRIBE
                    pkt_id = body[:2]
                    pos = 2
                    while pos < len(body):
                        f_len = struct.unpack("!H", body[pos : pos + 2])[0]
                        pos += 2
                        flt = body[pos : pos + f_len].decode("utf-8", errors="replace")
                        pos += f_len
                        self._clients[writer].discard(flt)
                    writer.write(b"\xB0\x02" + pkt_id)
                    await writer.drain()
                elif pkt_type == 12:  # PINGREQ
                    writer.write(b"\xD0\x00")
                    await writer.drain()
                elif pkt_type == 14:  # DISCONNECT
                    break
        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError):
            pass
        finally:
            self._clients.pop(writer, None)
            try:
                writer.close()
            except Exception:
                pass


class LiveTelemetryBridgeProcessor:
    """
    Stateful single-patient AI 1 + AI 4 processor for raw 50 Hz MQTT samples.

    Buffers a rolling window per single `patient_id`, applies 4th-order zero-phase
    Butterworth filtering (8 Hz cutoff), computes `analyze_session()` gait flags once
    >= `min_analysis_samples` accumulate, checks `config/device_limits.yaml` via
    `check_patient()`, and emits Unity-ready frames with explicit provenance.
    """

    def __init__(
        self,
        *,
        patient_id: str = "LIVE_P001",
        session_id: str = "LIVE_MQTT_S01",
        fs: float = DEFAULT_SAMPLING_HZ,
        window_samples: int = 150,
        min_analysis_samples: int = 50,
        provenance: str = "measured",
        angle_domain: str = "robot_actuator",
        limits_path: Path = DEFAULT_LIMITS_PATH,
    ) -> None:
        if not patient_id or any(c in patient_id for c in "*%? "):
            raise ValueError(f"Invalid single patient_id: {patient_id!r}")
        if angle_domain not in ("robot_actuator", "anatomical"):
            raise ValueError(f"Invalid angle_domain: {angle_domain!r}")

        self.patient_id = patient_id
        self.session_id = session_id
        self.fs = float(fs)
        self.window_samples = max(20, int(window_samples))
        self.min_analysis_samples = max(20, int(min_analysis_samples))
        self.provenance = provenance
        self.angle_domain = angle_domain
        self.limits_path = limits_path
        self.limits = load_limits(limits_path)

        self._buffer: deque[dict[str, Any]] = deque(maxlen=self.window_samples)
        self._sample_count = 0
        try:
            self._motor_bundle: dict[str, Any] | None = load_motor_model()
        except Exception:
            self._motor_bundle = None

    def _extract_value(self, raw: Mapping[str, Any], candidates: tuple[str, ...], default: Any = None) -> Any:
        for key in candidates:
            if key in raw and raw[key] is not None:
                return raw[key]
        return default

    def process_sample(self, raw_payload: Mapping[str, Any]) -> dict[str, Any]:
        """Ingest one raw MQTT JSON dict and return one Unity-ready AI 1 + AI 4 frame."""
        incoming_pid = raw_payload.get("patient_id")
        if incoming_pid is not None and str(incoming_pid).strip() and str(incoming_pid).strip() != self.patient_id:
            raise ValueError(
                f"Single-patient isolation violation: bridge bound to {self.patient_id!r}, got {incoming_pid!r}."
            )

        t_sec = self._extract_value(raw_payload, ("timestamp_sec", "t", "time"), None)
        if t_sec is None:
            t_sec = round(self._sample_count / self.fs, 4)
        else:
            t_sec = float(t_sec)
            if self._buffer and t_sec <= float(self._buffer[-1]["timestamp_sec"]):
                t_sec = round(float(self._buffer[-1]["timestamp_sec"]) + (1.0 / self.fs), 4)

        if self.angle_domain == "anatomical":
            hip_l_col, hip_r_col = "anatomical_hip_angle_l_deg", "anatomical_hip_angle_r_deg"
            knee_l_col, knee_r_col = "anatomical_knee_angle_l_deg", "anatomical_knee_angle_r_deg"
            hip_l = float(self._extract_value(raw_payload, ("anatomical_hip_angle_l_deg", "hip_l"), 0.0))
            hip_r = float(self._extract_value(raw_payload, ("anatomical_hip_angle_r_deg", "hip_r"), 0.0))
            knee_l = float(self._extract_value(raw_payload, ("anatomical_knee_angle_l_deg", "knee_l"), 0.0))
            knee_r = float(self._extract_value(raw_payload, ("anatomical_knee_angle_r_deg", "knee_r"), 0.0))
        else:
            hip_l_col, hip_r_col = "robot_hip_angle_l_deg", "robot_hip_angle_r_deg"
            knee_l_col, knee_r_col = "robot_knee_angle_l_deg", "robot_knee_angle_r_deg"
            hip_l = float(self._extract_value(raw_payload, ("robot_hip_angle_l_deg", "hip_l"), 0.0))
            hip_r = float(self._extract_value(raw_payload, ("robot_hip_angle_r_deg", "hip_r"), 0.0))
            knee_l = float(self._extract_value(raw_payload, ("robot_knee_angle_l_deg", "knee_l"), 0.0))
            knee_r = float(self._extract_value(raw_payload, ("robot_knee_angle_r_deg", "knee_r"), 0.0))

        temp_c = float(self._extract_value(raw_payload, ("motor_temp_c", "temp_c", "temperature"), 38.0))
        curr_a = float(self._extract_value(raw_payload, ("motor_current_a", "current_a", "current"), 4.5))
        err_code = str(self._extract_value(raw_payload, ("error_code", "fault_code", "error"), "NONE") or "NONE").strip()
        fp_l = self._extract_value(raw_payload, ("foot_pressure_l_n", "fp_l"), None)
        fp_r = self._extract_value(raw_payload, ("foot_pressure_r_n", "fp_r"), None)

        row: dict[str, Any] = {
            "patient_id": self.patient_id,
            "session_id": self.session_id,
            "timestamp_sec": t_sec,
            hip_l_col: hip_l,
            hip_r_col: hip_r,
            knee_l_col: knee_l,
            knee_r_col: knee_r,
            "motor_temp_c": temp_c,
            "motor_current_a": curr_a,
            "error_code": err_code or "NONE",
            "provenance": str(raw_payload.get("provenance") or self.provenance),
        }
        if fp_l is not None and fp_r is not None:
            row["foot_pressure_l_n"] = float(fp_l)
            row["foot_pressure_r_n"] = float(fp_r)

        self._buffer.append(row)
        self._sample_count += 1

        df = pd.DataFrame(list(self._buffer))
        hip_l_f = float(butter_lowpass_filter(df[hip_l_col].to_numpy(), fs=self.fs, cutoff_hz=DEFAULT_LOWPASS_HZ)[-1])
        hip_r_f = float(butter_lowpass_filter(df[hip_r_col].to_numpy(), fs=self.fs, cutoff_hz=DEFAULT_LOWPASS_HZ)[-1])
        knee_l_f = float(butter_lowpass_filter(df[knee_l_col].to_numpy(), fs=self.fs, cutoff_hz=DEFAULT_LOWPASS_HZ)[-1])
        knee_r_f = float(butter_lowpass_filter(df[knee_r_col].to_numpy(), fs=self.fs, cutoff_hz=DEFAULT_LOWPASS_HZ)[-1])

        gait_summary: dict[str, Any] = {}
        asym_flag = bool(raw_payload.get("asym_flag", False))
        fatigue_flag = bool(raw_payload.get("fatigue_flag", False))
        if len(df) >= self.min_analysis_samples:
            gait_summary = analyze_session(
                df,
                fs=self.fs,
                prefer_anatomical=(self.angle_domain == "anatomical"),
                limits_path=self.limits_path,
            )
            asym_flag = asym_flag or bool(gait_summary.get("asymmetry_flag", False))
            fatigue_flag = fatigue_flag or bool(gait_summary.get("fatigue_flag", False))

        alerts = check_patient(
            gait_metrics=gait_summary or None,
            telemetry=[row],
            limits_path=self.limits_path,
        )

        hw_cfg = self.limits.get("hardware_limits", {})
        temp_max = float(hw_cfg.get("motor_temp_max_c", 65.0))
        curr_max = float(hw_cfg.get("motor_current_peak_a", 12.0))
        safe_codes = {str(c).upper() for c in hw_cfg.get("safe_error_codes", ["NONE", ""])}

        hw_crit = (temp_c > temp_max) or (curr_a > curr_max) or (err_code.upper() not in safe_codes)
        if hw_crit:
            alert_level = "critical"
        elif asym_flag or fatigue_flag:
            alert_level = "warning"
        else:
            alert_level = "nominal"

        joint_health_payload: dict[str, Any] | None = None
        if self._motor_bundle is not None:
            try:
                jh = score_joint_health(df.tail(1), model_bundle=self._motor_bundle, limits_path=self.limits_path)
                joint_health_payload = {
                    "basis": jh["hip_l"]["basis"],
                    "hip_l": {"score": jh["hip_l"]["score"], "status": jh["hip_l"]["status"], "basis": jh["hip_l"]["basis"]},
                    "hip_r": {"score": jh["hip_r"]["score"], "status": jh["hip_r"]["status"], "basis": jh["hip_r"]["basis"]},
                    "knee_l": {"score": jh["knee_l"]["score"], "status": jh["knee_l"]["status"], "basis": jh["knee_l"]["basis"]},
                    "knee_r": {"score": jh["knee_r"]["score"], "status": jh["knee_r"]["status"], "basis": jh["knee_r"]["basis"]},
                }
            except Exception:
                joint_health_payload = None

        return {
            "t": round(t_sec, 3),
            "patient_id": self.patient_id,
            "session_id": self.session_id,
            "hip_l": round(hip_l_f, 2),
            "hip_r": round(hip_r_f, 2),
            "knee_l": round(knee_l_f, 2),
            "knee_r": round(knee_r_f, 2),
            "motor_temp_c": round(temp_c, 2),
            "motor_current_a": round(curr_a, 2),
            "error_code": err_code or "NONE",
            "asym_flag": asym_flag,
            "fatigue_flag": fatigue_flag,
            "thermal_flag": bool(temp_c > temp_max),
            "alert_level": alert_level,
            "symmetry_index": gait_summary.get("symmetry_index"),
            "fatigue_drop_pct": gait_summary.get("fatigue_drop_pct"),
            "provenance": row["provenance"],
            "angle_domain": self.angle_domain,
            "requires_clinician_signoff": True,
            "joint_health": joint_health_payload,
            "alerts": [
                {"id": a["id"], "severity": a["severity"], "reason": a["reason"]}
                for a in alerts
            ],
        }


def _publish_scenario_frames(
    client: mqtt.Client,
    sc: Mapping[str, Any],
    *,
    topic: str,
    dt: float,
    fatigue_limit: float,
    on_frame: Callable[[dict[str, Any]], None] | None = None,
    stop_event: threading.Event | None = None,
) -> int:
    gait = sc.get("gait_summary") or {}
    fatigue_flag = float(gait.get("fatigue_drop_pct", 0.0) or 0.0) > fatigue_limit
    published = 0
    for frame in sc["frames"]:
        if stop_event is not None and stop_event.is_set():
            break
        next_tick = time.perf_counter() + dt
        msg = {
            **frame,
            "patient_id": sc["patient_id"],
            "session_id": sc["session_id"],
            "scenario_id": sc["scenario_id"],
            "fatigue_flag": fatigue_flag,
            "symmetry_index": gait.get("symmetry_index", 0.0),
            "fatigue_drop_pct": gait.get("fatigue_drop_pct", 0.0),
            "provenance": sc["provenance"],
            "angle_domain": sc["angle_domain"],
            "requires_clinician_signoff": True,
            "joint_health": sc.get("joint_health"),
            "alerts": sc.get("alerts", []),
        }
        info = client.publish(topic, json.dumps(msg), qos=0)
        info.wait_for_publish(timeout=1.0)
        published += 1
        if on_frame is not None:
            on_frame(msg)
        sleep_s = next_tick - time.perf_counter()
        if sleep_s > 0:
            time.sleep(sleep_s)
    return published


def stream_payload_over_mqtt(
    payload: Mapping[str, Any],
    *,
    broker_host: str = "127.0.0.1",
    broker_port: int = 1883,
    topic: str = "cosmos/exo/telemetry",
    hz: float = DEFAULT_SAMPLING_HZ,
    loop: bool = False,
    limits_path: Path = DEFAULT_LIMITS_PATH,
    stop_event: threading.Event | None = None,
) -> int:
    """Publish one `build_unity_payload()` dict at 50 Hz over MQTT."""
    client = _create_paho_client("cosmos_dashboard_pub")
    client.connect(broker_host, broker_port, keepalive=30)
    client.loop_start()
    published = 0
    dt = 1.0 / max(1.0, float(hz))
    fatigue_limit = float(
        load_limits(limits_path).get("clinical_thresholds", {}).get("session_fatigue_drop_max_pct", 15.0)
    )
    try:
        while True:
            published += _publish_scenario_frames(
                client,
                payload,
                topic=topic,
                dt=dt,
                fatigue_limit=fatigue_limit,
                stop_event=stop_event,
            )
            if not loop or (stop_event is not None and stop_event.is_set()):
                break
    finally:
        client.loop_stop()
        client.disconnect()
    return published


def stream_replay_over_mqtt(
    *,
    broker_host: str = "127.0.0.1",
    broker_port: int = 1883,
    topic: str = "cosmos/exo/telemetry",
    scenario_id: str = "normal",
    hz: float = DEFAULT_SAMPLING_HZ,
    loop: bool = False,
    username: str = "",
    password: str = "",
    sim_csv_path: Path = DEFAULT_SIM_CSV,
    limits_path: Path = DEFAULT_LIMITS_PATH,
    on_frame: Callable[[dict[str, Any]], None] | None = None,
) -> int:
    """Publish 50 Hz AI 1 + AI 4 scenario frames over MQTT and return published frame count."""
    bundle = build_demo_bundle(sim_csv_path=sim_csv_path, limits_path=limits_path)
    scenarios = bundle["scenarios"]
    if scenario_id != "all":
        scenarios = [s for s in scenarios if s["scenario_id"] == scenario_id]
        if not scenarios:
            raise ValueError(f"Unknown scenario_id: {scenario_id!r}")

    client = _create_paho_client("cosmos_replay_pub")
    if username:
        client.username_pw_set(username, password)
    client.connect(broker_host, broker_port, keepalive=30)
    client.loop_start()

    published = 0
    dt = 1.0 / max(1.0, float(hz))
    fatigue_limit = float(
        load_limits(limits_path).get("clinical_thresholds", {}).get("session_fatigue_drop_max_pct", 15.0)
    )
    try:
        while True:
            for sc in scenarios:
                published += _publish_scenario_frames(
                    client,
                    sc,
                    topic=topic,
                    dt=dt,
                    fatigue_limit=fatigue_limit,
                    on_frame=on_frame,
                )
            if not loop:
                break
    finally:
        client.loop_stop()
        client.disconnect()
    return published


def run_live_mqtt_bridge(
    *,
    broker_host: str = "127.0.0.1",
    broker_port: int = 1883,
    raw_topic: str = "cosmos/exo/raw",
    out_topic: str = "cosmos/exo/telemetry",
    patient_id: str = "LIVE_P001",
    provenance: str = "measured",
    angle_domain: str = "robot_actuator",
    username: str = "",
    password: str = "",
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> None:
    """Subscribe to raw MQTT samples, filter via AI 1 + AI 4, and publish Unity-ready frames."""
    processor = LiveTelemetryBridgeProcessor(
        patient_id=patient_id,
        provenance=provenance,
        angle_domain=angle_domain,
        limits_path=limits_path,
    )
    client = _create_paho_client("cosmos_ai1_ai4_bridge")
    if username:
        client.username_pw_set(username, password)

    def _on_connect(c: mqtt.Client, _ud: Any, _flags: Any, reason_code: Any, _props: Any = None) -> None:
        print(f"[AI 1+4 Bridge] Connected ({reason_code}) -> subscribing '{raw_topic}', publishing '{out_topic}'")
        c.subscribe(raw_topic, qos=0)

    def _on_message(_c: mqtt.Client, _ud: Any, msg: mqtt.MQTTMessage) -> None:
        try:
            raw_obj = json.loads(msg.payload.decode("utf-8"))
            out_frame = processor.process_sample(raw_obj)
            client.publish(out_topic, json.dumps(out_frame), qos=0)
        except Exception as exc:
            print(f"[AI 1+4 Bridge] Skipped malformed sample: {exc}")

    client.on_connect = _on_connect
    client.on_message = _on_message
    client.connect(broker_host, broker_port, keepalive=30)
    try:
        client.loop_forever()
    except KeyboardInterrupt:
        print("[AI 1+4 Bridge] Stopped.")
    finally:
        client.disconnect()


def main() -> None:
    parser = argparse.ArgumentParser(description="Cosmos Bionics 50 Hz MQTT Bridge & Test Publisher")
    parser.add_argument("--mode", choices=("replay", "bridge"), default="replay")
    parser.add_argument("--broker-host", type=str, default="127.0.0.1")
    parser.add_argument("--broker-port", type=int, default=1883)
    parser.add_argument("--topic", type=str, default="cosmos/exo/telemetry")
    parser.add_argument("--raw-topic", type=str, default="cosmos/exo/raw")
    parser.add_argument("--scenario", choices=("normal", "thermal_fault", "overcurrent_fault", "asymmetry_warning", "all"), default="normal")
    parser.add_argument("--hz", type=float, default=DEFAULT_SAMPLING_HZ)
    parser.add_argument("--loop", action="store_true", help="Continuously loop replay scenarios")
    parser.add_argument("--local-broker", action="store_true", help="Start built-in loopback MQTT 3.1.1 broker on broker-host:broker-port")
    parser.add_argument("--patient-id", type=str, default="LIVE_P001")
    parser.add_argument("--provenance", type=str, default="measured")
    parser.add_argument("--angle-domain", choices=("robot_actuator", "anatomical"), default="robot_actuator")
    parser.add_argument("--username", type=str, default="")
    parser.add_argument("--password", type=str, default="")
    args = parser.parse_args()

    broker: LocalLoopbackBroker | None = None
    if args.local_broker:
        broker = LocalLoopbackBroker(host=args.broker_host, port=args.broker_port)
        bound_port = broker.start()
        print(f"[Local MQTT Broker] Listening on {args.broker_host}:{bound_port}")

    try:
        if args.mode == "replay":
            print(f"[MQTT Replay] Publishing scenario='{args.scenario}' at {args.hz} Hz -> {args.broker_host}:{args.broker_port} topic='{args.topic}'")
            count = stream_replay_over_mqtt(
                broker_host=args.broker_host,
                broker_port=args.broker_port,
                topic=args.topic,
                scenario_id=args.scenario,
                hz=args.hz,
                loop=args.loop,
                username=args.username,
                password=args.password,
            )
            print(f"[MQTT Replay] Published {count} frames.")
        else:
            run_live_mqtt_bridge(
                broker_host=args.broker_host,
                broker_port=args.broker_port,
                raw_topic=args.raw_topic,
                out_topic=args.topic,
                patient_id=args.patient_id,
                provenance=args.provenance,
                angle_domain=args.angle_domain,
                username=args.username,
                password=args.password,
            )
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        if broker is not None:
            broker.stop()


if __name__ == "__main__":
    main()
