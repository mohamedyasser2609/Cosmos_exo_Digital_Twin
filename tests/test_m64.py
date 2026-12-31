"""End-to-end M6-4 scope, evidence, model boundary and review checks."""
import asyncio
import json

import httpx
import pytest

from src.api.access import Grant, digest
from src.api.main import create_app
from src.context import investigation
from src.db import PatientIsolatedRepository
from src.sessions.contracts import Create, Event, profiles
from src.sessions.store import Recorder

PID = "SIM_P016"
SID = PID + "_S08"
ASK = dict(patient_id=PID, session_id=SID)
BASE = f"patients/{PID}"
GRANT = Grant(actor="pt", digest=digest("pt"), expires=4102444800, can_review=True,
              patients=frozenset({PID, "EXOSTIM_S01"}), devices=frozenset(profiles()))


def run(tmp_path, scenario):
    grants = (GRANT, GRANT.model_copy(update={"actor": "other", "digest": digest("other")}),
              GRANT.model_copy(update={"actor": "viewer", "digest": digest("viewer"), "can_review": False}))
    app = create_app(grants=grants, recording_path=tmp_path/"recordings.db")

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://localhost/api/v1/",
                                     headers={"Authorization": "Bearer pt"}) as c:
            await scenario(c)
    asyncio.run(go())


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.delenv("COSMOS_LOCAL_MODEL", raising=False)


def test_session_scope_and_review(tmp_path):
    async def scenario(c):
        for pid, sid in [("SIM_P017", SID), (PID, "SIM_P017_S08")]:
            q = dict(patient_id=pid, session_id=sid)
            assert (await c.post("copilot/ask", json=q)).status_code == 404
            assert (await c.get("hardware/status", params=q)).status_code == 404
        assert (await c.get(BASE+"/forecast?session_id=a&session_id=b")).status_code == 422
        prediction = (await c.get(BASE+"/forecast", params={"session_id": SID})).json()
        assert prediction["origin"] == 8 and len(prediction["used_sessions"]) == 8
        measured = await c.get("patients/EXOSTIM_S01/forecast?session_id=EXOSTIM_S01_POST")
        assert measured.json()["forecast"]["predicted_mean"] is None
        assert (await c.get("hardware/status", params=ASK)).json()["clearance_granted"] is False
        draft = (await c.post("copilot/ask", json=ASK)).json()
        assert draft["projection"] == prediction
        assert draft["investigation_mode"] == draft["synthesis_mode"] == "rules"
        assert draft["evidence"]["passages"]
        assert all(p["doi"] and "sci" in p["condition_tags"] for p in draft["evidence"]["passages"])
        rid = draft["report_id"]
        path = BASE+"/reports"
        read = f"{BASE}/session/{SID}/reports/{rid}"
        review = dict(report_id=rid, session_id=SID, decision="modified", rationale="Check dose")
        assert (await c.post(path, json=review)).status_code == 422
        review["amendment"] = "Verify actual delivery"
        for actor, code in [("other", 404), ("viewer", 403)]:
            headers = {"Authorization": "Bearer "+actor}
            assert (await c.post(path, json=review, headers=headers)).status_code == code
            assert (await c.get(read, headers=headers)).status_code == code
        assert (await c.post(path, json=review)).status_code == 200
        assert (await c.post(path, json=review)).status_code == 409
        record = (await c.get(read)).json()
        assert record["draft"] == draft and record["amendment"] == review["amendment"]
    run(tmp_path, scenario)


def test_unavailable_retrieval(tmp_path, monkeypatch):
    def missing(query):
        raise FileNotFoundError
    monkeypatch.setattr(investigation, "retrieve", missing)

    async def scenario(c):
        response = await c.post("copilot/ask", json=ASK, headers={"Authorization": "Bearer viewer"})
        draft = response.json()
        assert draft["evidence_status"] == "unavailable" and not draft["evidence"]["passages"]
        assert draft["synthesis_mode"] == "rules" and draft["report_id"] is None
    run(tmp_path, scenario)


def test_local_roles_and_invalid_output(tmp_path, monkeypatch):
    prompts = []
    monkeypatch.setenv("COSMOS_LOCAL_MODEL", "fixture")

    def reply(self, url, **kwargs):
        assert url == "http://127.0.0.1:11434/api/generate"
        prompt = kwargs["json"]["prompt"]
        prompts.append(prompt)
        # A valid question choice followed by an attempted numerical override.
        answer = {"choice": 1} if len(prompts) == 1 else {"choice": 0, "predicted_mean": 999}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"response": json.dumps(answer)})
    monkeypatch.setattr(httpx.Client, "post", reply)

    async def scenario(c):
        draft = (await c.post("copilot/ask", json=ASK)).json()
        assert draft["focus"] == "assistance" and draft["investigation_mode"] == "local_model"
        assert draft["synthesis_mode"] == "rules_model_unavailable_or_invalid"
        assert draft["projection"]["forecast"]["predicted_mean"] != 999
        assert len(prompts) == 2 and all(PID not in p for p in prompts)
        assert "background" in prompts[0] and "research" in prompts[1]
    run(tmp_path, scenario)


def test_live_block(tmp_path):
    recorder = Recorder(tmp_path/"recordings.db", profiles(), PatientIsolatedRepository())
    sid = recorder.create(GRANT, PID, Create(device_id="DEMO_BILATERAL", exercise="walking",
                          requested_pct=50, intake={"fatigue": 3, "heart_rate_bpm": 90}))["session_id"]
    for action in ("prepare", "start"):
        recorder.event(GRANT, PID, sid, Event(action=action))
    recorder.record(GRANT, PID, sid, seconds=5)
    recorder.event(GRANT, PID, sid, Event(action="observe", observation={"adverse_event": "private"}))
    recorder.event(GRANT, PID, sid, Event(action="complete"))

    async def scenario(c):
        draft = (await c.post("copilot/ask", json=dict(ASK, session_id=sid))).json()
        assert draft["observations"]["heart_rate_bpm"] == 90
        assert draft["projection"]["forecast"]["status"] == "blocked"
        assert draft["hardware"]["blocked"]
        review = dict(report_id=draft["report_id"], session_id=sid, rationale="Inspect", decision="approved")
        assert (await c.post(BASE+"/reports", json=review)).status_code == 409
        review["decision"] = "rejected"
        assert (await c.post(BASE+"/reports", json=review)).status_code == 200
    run(tmp_path, scenario)
