"""Exercise session integration with synthetic grants, devices and temporary storage."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import httpx
import pytest

from src.api.access import Grant, digest
from src.api.main import create_app
from src.contracts.context import SessionContext
from src.db import PatientIsolatedRepository, PatientNotFound
from src.sessions.analysis import historical
from src.sessions.contracts import Batch, Create, Event, profiles, synthetic
from src.sessions.publisher import validate_message
from src.sessions.store import Conflict, Recorder

PID = "SIM_P016"
DEVICE = "DEMO_BILATERAL"
GRANT = Grant(actor="therapist", digest=digest("test"), expires=4102444800,
              patients=frozenset({PID,"EXOSTIM_S01"}), devices=frozenset(profiles()))


def spec(device=DEVICE, exercise="walking"):
    return Create(device_id=device, exercise=exercise, requested_pct=50, intake={"pain":0})


@pytest.fixture
def recorder(tmp_path):
    return Recorder(tmp_path/"sessions.sqlite", profiles(), PatientIsolatedRepository())


def start(r, device=DEVICE, exercise="walking"):
    sid = r.create(GRANT,PID,spec(device,exercise))["session_id"]
    for action in ("prepare","start"):
        r.event(GRANT,PID,sid,Event(action=action))
    return sid


def test_protected_endpoints(tmp_path):
    async def run():
        app = create_app(grants=(GRANT,), recording_path=tmp_path/"sessions.db")
        prefix = "/api/v1/patients/"
        root = prefix+PID
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
            assert (await c.get(root+"/recordings")).status_code == 401
            c.headers["Authorization"] = "Bearer test"
            assert (await c.get(prefix+"SIM_P017/recordings")).status_code == 404
            h = (await c.get(prefix+"EXOSTIM_S01/session/EXOSTIM_S01_POST/analysis")).json()
            assert h["frames"] == 0 and h["analysis_status"] == "partial"
            assert next(x["delta"] for x in h["mcid_deltas"] if x["metric_key"]=="lems") == 6
            assert (await c.get(root+"/session/EXOSTIM_S01_POST/analysis")).status_code == 404
            assert (await c.post(prefix+"EXOSTIM_S01/recordings", json=spec().model_dump())).status_code == 409
            response = await c.post(root+"/recordings",json=spec().model_dump())
            assert response.status_code == 201
            path = root+"/session/"+response.json()["session_id"]
            assert (await c.post(path+"/events",json={"action":"start"})).status_code == 409
            for action in ("prepare","start"):
                assert (await c.post(path+"/events",json={"action":action})).status_code == 200
            for code in (200,409):
                res = await c.post(path+"/simulate",json={"seconds":10,"expected_seq":0})
                assert res.status_code == code
            a = (await c.get(path+"/analysis")).json()
            assert a["frames"] == 500 and a["gait_summary"]["patient_id"] == PID
            assert a["preliminary"]["associations"] and a["preliminary"]["pain_0_10"] == 0
            assert a["preliminary"]["delivered_assistance_pct"] == 47
            assert len((await c.get(path+"/journal/batches?limit=2&offset=100")).json()) == 2
            assert (await c.get(path+"/journal/batches?limit=1000")).status_code == 422
            assert (await c.get(path.replace(PID,"EXOSTIM_S01")+"/analysis")).status_code == 404
    asyncio.run(run())


def test_segments_and_restart(recorder):
    r = recorder
    sid = start(r)
    r.record(GRANT,PID,sid,seconds=4)
    r.event(GRANT,PID,sid,Event(action="pause"))
    with pytest.raises(Conflict):
        r.record(GRANT,PID,sid)
    r = Recorder(r.path,profiles(),r.repo)
    r.event(GRANT,PID,sid,Event(action="change",selection={"exercise":"ankle_mobility","requested_pct":0}))
    r.event(GRANT,PID,sid,Event(action="resume"))
    r.record(GRANT,PID,sid,seconds=5)
    r.event(GRANT,PID,sid,Event(action="observe",observation={"adverse_event":"test"}))
    r.event(GRANT,PID,sid,Event(action="abort"))
    a = r.analyze(GRANT,PID,sid)
    assert a.frames == 450 and a.state == "aborted" and a.analysis_status == "partial"
    assert a.windows[0]["gait"] and not a.windows[1]["gait"]
    assert a.windows[1]["actuator_span_deg"]["ankle_l"] > 0
    assert a.preliminary.delivered_assistance_pct == 0
    assert r.page(GRANT,PID,sid,"events",5,1)[0]["observation"]["adverse_event"] == "test"
    with pytest.raises(Conflict):
        r.record(GRANT,PID,sid)
    assert start(r) != sid


def test_right_only(recorder):
    sid = start(recorder,"DEMO_RIGHT","knee_flexion_extension")
    recorder.record(GRANT,PID,sid)
    a = recorder.analyze(GRANT,PID,sid)
    assert a.gait_summary is None and "knee_l" not in a.windows[0]["actuator_span_deg"]
    with pytest.raises(Conflict):
        recorder.event(GRANT,PID,sid,Event(action="change",selection={"exercise":"hip_flexion"}))


def test_mqtt_gap_duplicate_and_fault(recorder):
    r = recorder
    sid = start(r,"MQTT_BENCH")
    scope = SessionContext(organization_id="local",clinician_id=GRANT.actor,patient_id=PID,
                           session_id=sid, device_id="MQTT_BENCH", provenance="simulated")
    d = profiles()["MQTT_BENCH"]
    batch = synthetic(d,sid,0,0,"walking",50).model_copy(update={"error_code":"TEST_FAULT"})
    data = batch.model_dump_json().encode()
    topic = f"cosmos/bench/MQTT_BENCH/{sid}"
    assert validate_message(topic,data,scope) == batch
    with pytest.raises(ValueError):
        validate_message(topic+"extra",data,scope)
    for _ in range(2):
        assert r.record(GRANT,PID,sid,batch)["frames"] == 50
    with pytest.raises(Conflict):
        r.record(GRANT,PID,sid,batch.model_copy(update={"error_code":"OTHER"}))
    r.record(GRANT,PID,sid,synthetic(d,sid,100,2000,"walking",None))
    r.event(GRANT,PID,sid,Event(action="complete"))
    a = r.analyze(GRANT,PID,sid)
    assert a.frames == 100 and a.missing_frames == 50 and len(a.windows)==2
    assert a.preliminary.delivered_assistance_pct is None
    assert any(x.id=="FLAG_ACTUATOR_THERMAL_CURRENT" for x in a.safety_alerts)


@pytest.mark.parametrize("override", [{"actor":"other"},{"organization_id":"other"},{"devices":frozenset()},
                                       {"patients":frozenset({"EXOSTIM_S01"})}])
def test_scope(recorder,override):
    sid = start(recorder)
    with pytest.raises(PatientNotFound):
        recorder.analyze(GRANT.model_copy(update=override),PID,sid)


def test_racing_assignments(recorder):
    def attempt(_):
        try:
            return recorder.create(GRANT,PID,spec())["session_id"]
        except Conflict:
            return None
    with ThreadPoolExecutor(4) as pool:
        assert sum(bool(s) for s in pool.map(attempt, range(4))) == 1


def test_no_lookahead(recorder):
    assert not historical(recorder.repo,PID,PID+"_S07").mcid_deltas
    assert historical(recorder.repo,PID,PID+"_S08").mcid_deltas


def test_packets():
    b = synthetic(profiles()[DEVICE],"sid",0,0,"walking",50).model_dump()
    for change in ({"angles":{}},{"current_a":[4]},{"provenance":"measured"},{"first":-1}):
        with pytest.raises(ValueError):
            Batch.model_validate({**b,**change})


def test_multi_device_and_exclusive_assignment(recorder):
    r = recorder
    grant = GRANT.model_copy(update={"patients":frozenset({PID, "SIM_P017"})})
    first = r.create(grant, PID, spec())
    with pytest.raises(Conflict):
        r.create(grant, "SIM_P017", spec())
    second = r.create(grant, "SIM_P017", spec("DEMO_RIGHT"))
    assert r.sessions(grant,PID)==[first["session_id"]]
    assert r.sessions(grant,"SIM_P017")==[second["session_id"]]


def test_assistance_change_splits_windows(recorder):
    r = recorder
    sid = start(r)
    r.record(GRANT,PID,sid,seconds=5)
    r.event(GRANT,PID,sid,Event(action="change",selection={"exercise":"walking","requested_pct":30}))
    r.record(GRANT,PID,sid,seconds=5)
    r.event(GRANT,PID,sid,Event(action="complete"))
    a = r.analyze(GRANT,PID,sid)
    assert a.session["exercise_summary"]["walking"]["conditions_changed"]
    assert [w["requested_pct"] for w in a.windows] == [50,30]
    assert a.analysis_status == "partial"
    assert len(a.telemetry) == 100 and a.frames==500


def test_disabled_writes_and_no_device_grants(recorder):
    with pytest.raises(PatientNotFound):
        recorder.create(GRANT.model_copy(update={"devices":frozenset()}),PID,spec())

    async def run():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(grants=(GRANT,))),
                                     base_url="http://localhost") as c:
            res = await c.post("/api/v1/patients/"+PID+"/recordings",json=spec().model_dump(),
                               headers={"Authorization":"Bearer test"})
            assert res.status_code == 403
    import os
    from unittest.mock import patch
    with patch.dict(os.environ, {"COSMOS_RECORDINGS":""}):
        asyncio.run(run())


def test_closed_session_and_clock(recorder):
    r = recorder
    sid = start(r,"MQTT_BENCH")
    device = profiles()["MQTT_BENCH"]
    r.record(GRANT,PID,sid,synthetic(device,sid,0,0,"walking",0))
    with pytest.raises(Conflict):
        r.record(GRANT,PID,sid,synthetic(device,sid,50,500,"walking",0))
    r.event(GRANT,PID,sid,Event(action="complete"))
    with pytest.raises(Conflict):
        r.event(GRANT,PID,sid,Event(action="resume"))
