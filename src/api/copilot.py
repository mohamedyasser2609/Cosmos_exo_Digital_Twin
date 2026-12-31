"""Scoped session orchestration and single-transition clinical review."""
import json
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator

from src.ai.history import forecast_speed
from src.ai.personalized import unavailable
from src.api.access import Grant
from src.context.investigation import investigate, synthesize
from src.contracts.schemas import Contract, PatientID
from src.db import PatientNotFound
from src.sessions.analysis import historical
from src.sessions.store import Conflict, now


class Ask(Contract):
    patient_id: PatientID
    session_id: PatientID
    focus: Literal["auto", "assistance", "performance", "fatigue", "hardware"] = "auto"


class Review(Contract):
    report_id: PatientID
    session_id: PatientID
    decision: Literal["approved", "modified", "rejected"]
    rationale: str = Field(pattern=r"\S", max_length=1000)
    amendment: str | None = Field(None, pattern=r"\S", max_length=2000)

    @model_validator(mode="after")
    def require_edit(self):
        if bool(self.amendment) != (self.decision == "modified"):
            raise ValueError("Only a modified decision requires an amendment")
        return self


def hardware_summary(a, visit):
    w = a.windows[-1] if a.windows else {}
    session = a.session or {}
    # Historical event descriptions stay in the local chart. Do not send
    # unstructured event text to either model or treat it as a diagnosis.
    event = (visit.adverse_events or "").strip().lower() if visit else ""
    blocked = bool(event not in {"", "none", "none_reported"} or session.get("reported_event") or session.get("intake", {}).get("adverse_event")
                   or any(alert.blocks_exoskeleton for alert in a.safety_alerts))
    return dict(patient_id=a.patient_id, session_id=a.session_id, provenance=a.provenance,
                basis="shared_device_telemetry", signals=w.get("signals", {}),
                health=w.get("hardware_health"), blocked=blocked,
                alerts=[alert.model_dump(mode="json") for alert in a.safety_alerts],
                warnings=a.warnings, clearance_granted=False)


def install_copilot(app, repo, authorize, recorder):
    routes = APIRouter(prefix="/api/v1")

    def selected(grant, pid, sid):
        # The global copilot and hardware routes carry IDs outside the path.
        if pid not in grant.patients:
            raise PatientNotFound()
        if sid.startswith("LIVE_"):
            if not recorder:
                raise PatientNotFound()
            return recorder.analyze(grant, pid, sid, include_projection=False), None
        visit = next((r for r in repo.get_sessions(pid) if r.session_id == sid), None)
        if visit is None:
            raise PatientNotFound()
        return historical(repo, pid, sid), visit

    def project(grant, a, visit, focus):
        pid = a.patient_id
        if hardware_summary(a, visit)["blocked"]:
            return unavailable(pid, "mean_speed_ms" if visit else "cadence_steps_min",
                               visit.session_number if visit else 0, "review_required",
                               a.provenance, blocked=True)
        if visit:
            # Only a supported feature set can change. The LLM cannot set
            # measured values, model parameters, the patient or the cutoff.
            return forecast_speed(repo.get_patient(pid), repo.get_sessions(pid),
                                  visit.session_number, contextual=focus == "assistance")
        if a.state != "completed":
            return None
        with recorder.db() as db:
            m = recorder.load(db, grant, pid, a.session_id)
            return recorder._cadence_projection(db, m)

    @routes.get("/patients/{patient_id}/forecast")
    def session_forecast(patient_id: PatientID, session_id: PatientID, grant: Grant = Depends(authorize)):
        a, visit = selected(grant, patient_id, session_id)
        result = project(grant, a, visit, "performance")
        if result is None:
            raise Conflict("Complete the selected recording before forecasting")
        return result

    @routes.get("/hardware/status")
    def hardware_status(patient_id: PatientID, session_id: PatientID, grant: Grant = Depends(authorize)):
        a, visit = selected(grant, patient_id, session_id)
        return hardware_summary(a, visit)

    def verify(grant, pid, sid, db):
        if grant.expires <= time.time() or not grant.can_review:
            raise HTTPException(403, "Current clinician review grant required")
        if pid not in grant.patients:
            raise PatientNotFound()
        if sid.startswith("LIVE_"):
            if recorder.load(db, grant, pid, sid)["state"] != "completed":
                raise Conflict("Only completed recordings are reviewable")
        elif not any(v.session_id == sid for v in repo.get_sessions(pid)):
            raise PatientNotFound()

    @routes.post("/copilot/ask")
    def ask(request: Ask, grant: Grant = Depends(authorize)):
        pid, sid = request.patient_id, request.session_id
        a, visit = selected(grant, pid, sid)
        if a.state not in ("completed", "historical"):
            raise Conflict("Select a completed recording or historical visit")
        plan = investigate(a, visit, request.focus)
        projection = project(grant, a, visit, plan["focus"])
        draft = synthesize(plan, projection, hardware_summary(a, visit), a)
        draft["report_id"] = None
        if grant.can_review and recorder:
            # Never hold a write transaction during inference or retrieval.
            draft["report_id"] = uuid4().hex
            with recorder.db(True) as db:
                verify(grant, pid, sid, db)
                db.execute("""INSERT INTO doctor_reports
                    (report_id,org,actor,pid,sid,created_at,draft,clinician_status)
                    VALUES(?,?,?,?,?,?,?,'pending_review')""",
                    (draft["report_id"], grant.organization_id, grant.actor, pid, sid,
                     now(), json.dumps(draft, allow_nan=False)))
        return draft

    @routes.get("/patients/{patient_id}/session/{session_id}/reports/{report_id}")
    def read_report(patient_id: PatientID, session_id: PatientID, report_id: PatientID,
                    grant: Grant = Depends(authorize)):
        if not recorder:
            raise HTTPException(403, "Report storage disabled")
        with recorder.db() as db:
            verify(grant, patient_id, session_id, db)
            row = db.execute("""SELECT draft, clinician_status, reviewed_at, clinician_notes, amendment
                FROM doctor_reports WHERE report_id=? AND org=? AND actor=? AND pid=? AND sid=?""",
                (report_id, grant.organization_id, grant.actor, patient_id, session_id)).fetchone()
            if not row:
                raise PatientNotFound()
            return dict(draft=json.loads(row[0]), decision=row[1], reviewed_at=row[2],
                        rationale=row[3], amendment=row[4])

    @routes.post("/patients/{patient_id}/reports")
    def review(patient_id: PatientID, request: Review, grant: Grant = Depends(authorize)):
        if not recorder:
            raise HTTPException(403, "Report storage disabled")
        with recorder.db(True) as db:
            verify(grant, patient_id, request.session_id, db)
            scope = (request.report_id, grant.organization_id, grant.actor, patient_id, request.session_id)
            row = db.execute("""SELECT draft,clinician_status FROM doctor_reports
                WHERE report_id=? AND org=? AND actor=? AND pid=? AND sid=?""", scope).fetchone()
            if not row:
                raise PatientNotFound()
            if row[1] != "pending_review":
                raise Conflict("Decision already recorded")
            if request.decision != "rejected" and json.loads(row[0])["hardware"]["blocked"]:
                raise Conflict("Blocking alerts require rejection and reassessment")
            reviewed = now()
            db.execute("""UPDATE doctor_reports SET clinician_status=?,reviewed_at=?,
                       clinician_notes=?,amendment=? WHERE report_id=? AND clinician_status='pending_review'""",
                       (request.decision, reviewed, request.rationale, request.amendment, request.report_id))
        return dict(report_id=request.report_id, decision=request.decision, reviewed_at=reviewed)

    app.include_router(routes)
