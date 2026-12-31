"""Bench-only producer. Both adapters use the same authenticated, versioned HTTP API."""
import argparse
import json
import os
import time

import httpx

from src.ui.data_access import local_request
from .contracts import Batch


def validate_message(topic, payload, session):
    if len(payload) > 16384 or topic != f"cosmos/bench/{session.device_id}/{session.session_id}":
        raise ValueError("Unexpected MQTT envelope")
    batch = Batch.model_validate_json(payload)
    if (batch.session_id, batch.device_id) != (session.session_id, session.device_id):
        raise ValueError("Unexpected MQTT identity")
    return batch


def subscribe(path, session, call, port):
    # The local broker must be trusted. No wildcard topics or retained replays.
    import paho.mqtt.client as mqtt
    topic = f"cosmos/bench/{session.device_id}/{session.session_id}"
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=session.session_id,
                         clean_session=False, manual_ack=True)

    def connected(c, userdata, flags, reason, props):
        if reason == 0:
            c.subscribe(topic, qos=1)

    def receive(c, userdata, msg):
        try:
            if msg.retain or msg.qos != 1:
                raise ValueError("Expected non-retained QoS 1")
            batch = validate_message(msg.topic, msg.payload, session)
        except ValueError:
            print("Rejected invalid bench message", flush=True)
        else:
            # Acknowledge only after persistence. Reconnect with the same session ID
            # after transport failure. Exact sequence retries are idempotent.
            call(path + "/batches", batch.model_dump(mode="json", exclude_none=True))
        if msg.qos:
            c.ack(msg.mid, msg.qos)

    client.on_connect, client.on_message = connected, receive
    client.connect("127.0.0.1", port)
    try:
        client.loop_forever()
    finally:
        client.disconnect()


def run():
    from src.contracts.context import SessionContext
    from src.db import validate_single_patient_id
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("patient")
    parser.add_argument("session")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()
    pid, sid = map(validate_single_patient_id, (args.patient, args.session))
    path = f"/patients/{pid}/session/{sid}"

    def call(endpoint, payload=None):
        return json.loads(local_request(os.environ["COSMOS_API_URL"], endpoint, payload))

    m = call(path + "/analysis")["session"]
    if not m or m["state"] != "active":
        raise SystemExit("Start a simulated session first.")
    if m["device"]["transport"] == "mqtt":
        scope = SessionContext(**{k:m[k] for k in SessionContext.model_fields})
        subscribe(path, scope, call, args.port)
        return
    # Send two seconds per request so the dashboard can poll within the local quota.
    deadline = time.monotonic()
    while m["state"] == "active":
        deadline += 2
        time.sleep(max(0, deadline-time.monotonic()))
        try:
            m = call(path + "/simulate", {"seconds":2, "expected_seq":m["next_seq"]})
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 409:
                break
            raise


if __name__ == "__main__":
    run()
