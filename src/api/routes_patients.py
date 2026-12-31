"""Versioned session routes. The server derives all scope from the authenticated grant."""
import os
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import Field, StrictInt

from src.api.access import Grant
from src.contracts.schemas import Contract, PatientID
from src.sessions.analysis import historical
from src.sessions.contracts import Analysis, Batch, Create, Event, profiles
from src.sessions.store import Conflict, Recorder


class Replay(Contract):
    expected_seq: StrictInt = Field(ge=0)
    seconds: StrictInt = Field(default=1, ge=1, le=10)


def install(app, repo, authorize, recording_path=None, device_config=None):
    devices = profiles(device_config or os.getenv("COSMOS_DEVICES"))
    location = recording_path or os.getenv("COSMOS_RECORDINGS")
    recorder = Recorder(Path(location), devices, repo) if location else None
    routes = APIRouter(prefix="/api/v1/patients/{patient_id}")
    base = "/session/{sid}"

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse(status_code=409, content={"detail":str(exc)})

    def enabled():
        if not recorder:
            raise HTTPException(403, "Bench recording is disabled")
        return recorder

    @routes.get("/recordings")
    def recordings(patient_id: PatientID, grant: Grant = Depends(authorize)):
        patient = repo.get_patient(patient_id)
        allowed = [d for d in devices.values() if d.device_id in grant.devices
                   and patient.provenance == "simulated" and recorder]
        return {"devices":[dict(**d.model_dump(), exercises=d.exercises()) for d in allowed],
                "sessions":recorder.sessions(grant,patient_id) if allowed else []}

    @routes.post("/recordings", status_code=201)
    def create(patient_id: PatientID, spec: Create, grant: Grant = Depends(authorize)):
        return enabled().create(grant,patient_id,spec)

    @routes.post(base+"/events")
    def events(patient_id: PatientID, sid: PatientID, event: Event, grant: Grant = Depends(authorize)):
        return enabled().event(grant,patient_id,sid,event)

    @routes.post(base+"/batches")
    def batches(patient_id: PatientID, sid: PatientID, batch: Batch, grant: Grant = Depends(authorize)):
        return enabled().record(grant,patient_id,sid,batch)

    @routes.post(base+"/simulate")
    def simulate(patient_id: PatientID, sid: PatientID, replay: Replay, grant: Grant = Depends(authorize)):
        return enabled().record(grant,patient_id,sid,seconds=replay.seconds, expected_seq=replay.expected_seq)

    @routes.get(base+"/journal/{kind}")
    def journal(patient_id: PatientID, sid: PatientID, kind: Literal["events","windows","batches"],
                offset: int = Query(0, ge=0, le=100000000), limit: int = Query(10, ge=1, le=25),
                grant: Grant = Depends(authorize)):
        return enabled().page(grant,patient_id,sid,kind,offset,limit)

    @routes.get(base+"/analysis")
    def analysis(patient_id: PatientID, sid: PatientID, grant: Grant = Depends(authorize)) -> Analysis:
        if sid.startswith("LIVE_"):
            return enabled().analyze(grant,patient_id,sid)
        return historical(repo,patient_id,sid)

    app.include_router(routes)
    from src.api.copilot import install_copilot
    install_copilot(app, repo, authorize, recorder)
