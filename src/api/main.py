"""Run with uvicorn src.api.main:app from the repository root."""

import sqlite3
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from src.contracts.schemas import PatientID, PatientOverview, PatientSummary
from src.db import DEFAULT_DB_PATH, PatientIsolatedRepository, PatientNotFound


def _reject_query_parameters(request: Request) -> None:
    # These two routes have no filters. Do not silently ignore extra patient IDs.
    if request.query_params:
        raise HTTPException(status_code=422, detail="Query parameters are not supported")


def create_app(db_path: Path | str = DEFAULT_DB_PATH) -> FastAPI:
    app = FastAPI(title="Cosmos SCI patient data", version="1.0.0")
    repo = PatientIsolatedRepository(db_path)

    @app.middleware("http")
    async def prevent_patient_caching(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request: Request, exc: sqlite3.Error):
        return JSONResponse(status_code=503, content={"detail": "Clinical database unavailable"})

    @app.exception_handler(ValidationError)
    async def invalid_record(request: Request, exc: ValidationError):
        # Avoid including patient records in the error response.
        return JSONResponse(status_code=500, content={"detail": "Invalid clinical record"})

    @app.get("/patients", dependencies=[Depends(_reject_query_parameters)])
    def list_patients() -> list[PatientSummary]:
        return repo.list_patients()

    @app.get("/patients/{patient_id}/overview", dependencies=[Depends(_reject_query_parameters)])
    def overview(patient_id: PatientID) -> PatientOverview:
        try:
            return repo.get_overview(patient_id)
        except PatientNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    return app


app = create_app()
