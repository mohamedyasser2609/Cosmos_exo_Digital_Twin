"""Run with python -m src.api from the repository root."""

import secrets
import sqlite3
import time
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.api.access import Grant, digest, load_grants
from src.api.routes_patients import install
from src.api.guard import LocalGuard, Window
from src.contracts.measurements import (
    FEATURES, Feature, Measurement, NormalizedMeasurement, normalize_measurement,
)
from src.contracts.schemas import (
    AssessmentStage, ClinicalAssessment, PatientID, PatientOverview, PatientSummary,
    RehabilitationSession,
)
from src.db import (
    DEFAULT_DB_PATH, CheckpointUnavailable, PatientIsolatedRepository,
    PatientNotFound, ReadLimit, validate_single_patient_id,
)


def create_app(db_path: Path | str = DEFAULT_DB_PATH, *, grants: tuple[Grant, ...] | None = None,
               requests_per_minute: int = 120, concurrency: int = 24,
               recording_path=None, device_config=None) -> FastAPI:
    grants = load_grants() if grants is None else grants
    windows = {g.actor: Window(requests_per_minute) for g in grants}
    bearer = HTTPBearer(auto_error=False)
    app = FastAPI(title="Cosmos SCI patient data", version="1.4.0",
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.router.redirect_slashes = False
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"],
                       www_redirect=False)
    app.add_middleware(LocalGuard, concurrency=concurrency)
    repo = PatientIsolatedRepository(db_path, row_limit=5000)

    async def authorize(request: Request, auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
        if not grants:
            raise HTTPException(503, "Access configuration unavailable")
        token = digest(auth.credentials) if auth else ""
        grant = next((g for g in grants if secrets.compare_digest(g.digest, token)), None)
        if (grant is None or grant.expires <= time.time()
                or len(request.headers.getlist("authorization")) != 1):
            raise HTTPException(401, "Valid credential required", headers={"WWW-Authenticate": "Bearer"})
        request.state.actor = grant.actor
        retry = windows[grant.actor].retry_after()
        if retry:
            raise HTTPException(429, "Request limit reached", headers={"Retry-After": str(retry)})
        # Only versioned collection routes accept pagination. Reject duplicate keys.
        params = request.query_params
        if params:
            pageable = (request.url.path.startswith("/api/v1/")
                        and request.scope["route"].name in {"list_patients", "sessions", "assessments", "journal"})
            allowed = {"limit", "offset"} if pageable else {
                "session_forecast": {"session_id"},
                "hardware_status": {"patient_id", "session_id"},
            }.get(request.scope["route"].name, set())
            if set(params) - allowed or len(params.multi_items()) != len(params):
                raise HTTPException(422, "Unsupported or duplicate query parameter")
        pid = request.path_params.get("patient_id")
        if pid is not None:
            # Validate syntax before checking membership. Hide which other IDs exist.
            try:
                validate_single_patient_id(pid)
            except ValueError:
                raise HTTPException(422, "Invalid patient identifier") from None
            if pid not in grant.patients:
                raise PatientNotFound()
        return grant

    routes = APIRouter(dependencies=[Depends(authorize)])

    @app.get("/health/live")
    def live():
        return {"status": "alive"}

    @app.get("/health/ready")
    def ready():
        if not any(g.expires > time.time() for g in grants):
            raise HTTPException(503, "Service unavailable")
        repo.check_ready()
        return {"status": "ready"}

    @app.get("/openapi.json", dependencies=[Depends(authorize)], include_in_schema=False)
    def schema():
        return app.openapi()

    @app.exception_handler(ReadLimit)
    async def oversized(request: Request, exc: ReadLimit):
        return JSONResponse(status_code=409, content={"detail": "Result too large. Use focused reads."})

    @app.exception_handler(sqlite3.Error)
    async def unavailable(request: Request, exc: sqlite3.Error):
        return JSONResponse(status_code=503, content={"detail": "Clinical database unavailable"})

    @app.exception_handler(ValidationError)
    async def invalid_record(request: Request, exc: ValidationError):
        # Avoid including patient records in the error response.
        return JSONResponse(status_code=500, content={"detail": "Invalid clinical record"})

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        # Return actionable errors without echoing submitted values or exception context.
        errors = []
        for err in exc.errors()[:10]:
            loc = err["loc"]
            if err["type"] == "extra_forbidden" and loc[-1] not in {"patient_id", "session_id"}:
                loc = ("body", "unknown_field")
            errors.append({"loc": loc, "type": err["type"], "msg": err["msg"]})
        return JSONResponse(status_code=422, content={"detail": errors})

    @app.exception_handler(PatientNotFound)
    @app.exception_handler(CheckpointUnavailable)
    async def missing_record(request: Request, exc: PatientNotFound | CheckpointUnavailable):
        return JSONResponse(status_code=404, content={"detail": "Record unavailable"})

    @routes.get("/measurements/features")
    def features() -> list[Feature]:
        return list(FEATURES.values())

    @routes.post("/measurements/normalize")
    def normalize(record: Measurement) -> NormalizedMeasurement:
        """Validate and convert one observation without reading or writing patient records."""
        return normalize_measurement(record)

    def page(request: Request, limit: int = Query(100, ge=1, le=100),
             offset: int = Query(0, ge=0, le=1000000)) -> dict[str, int]:
        # Legacy calls expect complete collections. Never truncate silently.
        return {"limit": limit, "offset": offset} if request.url.path.startswith("/api/v1/") else {}

    @routes.get("/patients")
    def list_patients(grant: Grant = Depends(authorize), paging: dict = Depends(page)) -> list[PatientSummary]:
        return repo.list_patients(grant.patients, **paging)

    @routes.get("/patients/{patient_id}/overview")
    def overview(patient_id: PatientID) -> PatientOverview:
        return repo.get_overview(patient_id)

    @routes.get("/patients/{patient_id}/assessments")
    def assessments(patient_id: PatientID, paging: dict = Depends(page)) -> list[ClinicalAssessment]:
        return repo.get_assessments(patient_id, **paging)

    @routes.get("/patients/{patient_id}/sessions")
    def sessions(patient_id: PatientID, paging: dict = Depends(page)) -> list[RehabilitationSession]:
        return repo.get_sessions(patient_id, **paging)

    @routes.get("/patients/{patient_id}/history/{stage}")
    def history(patient_id: PatientID, stage: AssessmentStage) -> PatientOverview:
        """Return history through the recorded checkpoint, excluding retrospective reports."""
        return repo.get_history_through(patient_id, stage)

    app.include_router(routes, prefix="/api/v1")
    app.include_router(routes, include_in_schema=False)
    install(app, repo, authorize, recording_path, device_config)
    return app


app = create_app()
