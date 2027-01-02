"""
Option B · Custom FastAPI Clinical Web Cockpit Backend (100% Offline, N=1 Isolated).

Serves a dedicated web application (zero Streamlit look, zero external CDN links)
unifying:
  - Single-patient SQLite records (`v_sci_*` views via `data_access.py`) + isolated screening demo fixtures
  - `AI 1` 50 Hz Gait DSP & Unity/3D Replay (`unity_bridge.py` + `telemetry_features.py`)
  - `AI 2` Prototype N=1 Forecasts (`a2_service.py`) + Stage 1 Clinical-Context Layer (`a2_context.py`)
  - `AI 3` Motor Health & CWRU Bearing Benchmark (`motor_health.py`, `cwru_metrics.json`)
  - `AI 4` Fail-Closed Safety Rules, Clinical Diagnosis Mapper & Offline BM25 Search
  - `AI 5` Zero-Input Automated Clinical Report & Optional Q&A (`copilot.py`)
  - Clinician Sign-Off persistence (`doctor_reports` table)
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import math
import random
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.ai.a2_context import analyze_patient_context
from src.ai.a2_data import A2DataLoader
from src.ai.a2_service import A2Service
from src.ai.history import forecast_speed
from src.clinical.diagnosis_support import analyze_clinical_patterns, diagnose_patient_from_db
from src.clinical.safety_rules import (
    SCREENING_ITEMS,
    check_patient,
    evaluate_clearance,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
)
from src.db import PatientIsolatedRepository, PatientNotFound
from src.gait.telemetry_features import analyze_session
from src.gait.unity_bridge import build_demo_bundle, build_unity_payload
from src.gait.unity_mqtt_mirror import UnityMqttMirror, format_unity_live_frame
from src.maintenance.motor_health import score_joint_health
from src.rag.copilot import (
    DEFAULT_ANSWER_CACHE_PATH,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    _run_synthesis,
    ask_clinical_copilot,
    generate_clinical_report,
)
from src.rag.retriever import search as rag_search
from src.ui.data_access import (
    DEFAULT_DB_PATH,
    DEFAULT_LIMITS_PATH,
    SHOWCASE_PATIENT_LABELS,
    WEEK1_SAMPLE_FITT_PLANS,
    compute_mcid_deltas,
    list_active_sci_patients,
    list_screening_demo_patients,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
    load_single_sci_patient_bundle,
    validate_single_patient_id,
)
from src.web import clinic_store

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
SCENARIOS_DIR = PROJECT_ROOT / "data" / "simulated" / "scenarios"
CWRU_METRICS_PATH = PROJECT_ROOT / "models" / "cwru_metrics.json"

LIVE_DEMO_NOTICE = "Simulated Live Demo — synthetic stream fixture, not a real patient"

_CLEARED_SCREENING: dict[str, str] = {item: "cleared" for item in SCREENING_ITEMS}

LIVE_DEMO_FIXTURES: dict[str, dict[str, Any]] = {
    "DEMO_LIVE_NORMAL": {
        "scenario": "normal",
        "label": "Simulated Live Demo · Steady Normal Gait",
        "profile": {
            "patient_id": "DEMO_LIVE_NORMAL",
            "condition": "sci",
            "age": 42,
            "sex": "M",
            "injury_level": "T10",
            "ais_grade": "D",
            "time_since_onset_days": 90,
            "source_dataset": "simulated_live_demo",
            "provenance": "simulated",
            "screening": dict(_CLEARED_SCREENING),
        },
        "assessments": [
            {
                "assessment_id": "DEMO_LIVE_NORMAL_A1",
                "patient_id": "DEMO_LIVE_NORMAL",
                "session_number": 1,
                "assessment_stage": "baseline",
                "lems": 30.0,
                "walk_10m_speed_ms": 0.45,
                "walk_6m_dist_m": 145.0,
                "wisci_ii": 13,
                "scim_iii": 74,
                "mas_score": 1.0,
                "tug_sec": 24.0,
                "provenance": "simulated",
            },
            {
                "assessment_id": "DEMO_LIVE_NORMAL_A2",
                "patient_id": "DEMO_LIVE_NORMAL",
                "session_number": 12,
                "assessment_stage": "live_demo",
                "lems": 36.0,
                "walk_10m_speed_ms": 0.62,
                "walk_6m_dist_m": 195.0,
                "wisci_ii": 16,
                "scim_iii": 82,
                "mas_score": 1.0,
                "tug_sec": 18.5,
                "provenance": "simulated",
            },
        ],
    },
    "DEMO_LIVE_THERMAL": {
        "scenario": "thermal",
        "label": "Simulated Live Demo · Right-Knee Thermal / Overcurrent Fault",
        "profile": {
            "patient_id": "DEMO_LIVE_THERMAL",
            "condition": "sci",
            "age": 48,
            "sex": "F",
            "injury_level": "T8",
            "ais_grade": "C",
            "time_since_onset_days": 110,
            "source_dataset": "simulated_live_demo",
            "provenance": "simulated",
            "screening": dict(_CLEARED_SCREENING),
        },
        "assessments": [
            {
                "assessment_id": "DEMO_LIVE_THERMAL_A1",
                "patient_id": "DEMO_LIVE_THERMAL",
                "session_number": 1,
                "assessment_stage": "baseline",
                "lems": 25.0,
                "walk_10m_speed_ms": 0.32,
                "walk_6m_dist_m": 95.0,
                "wisci_ii": 10,
                "scim_iii": 64,
                "mas_score": 1.5,
                "tug_sec": 34.0,
                "provenance": "simulated",
            },
            {
                "assessment_id": "DEMO_LIVE_THERMAL_A2",
                "patient_id": "DEMO_LIVE_THERMAL",
                "session_number": 10,
                "assessment_stage": "live_demo",
                "lems": 30.0,
                "walk_10m_speed_ms": 0.44,
                "walk_6m_dist_m": 130.0,
                "wisci_ii": 13,
                "scim_iii": 70,
                "mas_score": 1.5,
                "tug_sec": 28.0,
                "provenance": "simulated",
            },
        ],
    },
    "DEMO_LIVE_ASYMMETRY": {
        "scenario": "asymmetry",
        "label": "Simulated Live Demo · Persistent Gait Asymmetry + Spasticity",
        "profile": {
            "patient_id": "DEMO_LIVE_ASYMMETRY",
            "condition": "sci",
            "age": 51,
            "sex": "M",
            "injury_level": "T11",
            "ais_grade": "D",
            "time_since_onset_days": 140,
            "source_dataset": "simulated_live_demo",
            "provenance": "simulated",
            "screening": dict(_CLEARED_SCREENING),
        },
        "assessments": [
            {
                "assessment_id": "DEMO_LIVE_ASYMMETRY_A1",
                "patient_id": "DEMO_LIVE_ASYMMETRY",
                "session_number": 1,
                "assessment_stage": "baseline",
                "lems": 26.0,
                "walk_10m_speed_ms": 0.31,
                "walk_6m_dist_m": 88.0,
                "wisci_ii": 11,
                "scim_iii": 65,
                "mas_score": 3.0,
                "tug_sec": 35.0,
                "provenance": "simulated",
            },
            {
                "assessment_id": "DEMO_LIVE_ASYMMETRY_A2",
                "patient_id": "DEMO_LIVE_ASYMMETRY",
                "session_number": 8,
                "assessment_stage": "live_demo",
                "lems": 28.0,
                "walk_10m_speed_ms": 0.38,
                "walk_6m_dist_m": 105.0,
                "wisci_ii": 12,
                "scim_iii": 68,
                "mas_score": 3.0,
                "tug_sec": 32.0,
                "provenance": "simulated",
            },
        ],
    },
    "DEMO_LIVE_FATIGUE": {
        "scenario": "fatigue",
        "label": "Simulated Live Demo · Progressive Fatigue Drop (Motion Proxy)",
        "profile": {
            "patient_id": "DEMO_LIVE_FATIGUE",
            "condition": "sci",
            "age": 45,
            "sex": "F",
            "injury_level": "T9",
            "ais_grade": "C",
            "time_since_onset_days": 75,
            "source_dataset": "simulated_live_demo",
            "provenance": "simulated",
            "screening": dict(_CLEARED_SCREENING),
        },
        "assessments": [
            {
                "assessment_id": "DEMO_LIVE_FATIGUE_A1",
                "patient_id": "DEMO_LIVE_FATIGUE",
                "session_number": 1,
                "assessment_stage": "baseline",
                "lems": 27.0,
                "walk_10m_speed_ms": 0.39,
                "walk_6m_dist_m": 112.0,
                "wisci_ii": 12,
                "scim_iii": 69,
                "mas_score": 1.5,
                "tug_sec": 29.5,
                "provenance": "simulated",
            },
            {
                "assessment_id": "DEMO_LIVE_FATIGUE_A2",
                "patient_id": "DEMO_LIVE_FATIGUE",
                "session_number": 9,
                "assessment_stage": "live_demo",
                "lems": 31.0,
                "walk_10m_speed_ms": 0.48,
                "walk_6m_dist_m": 140.0,
                "wisci_ii": 14,
                "scim_iii": 74,
                "mas_score": 1.5,
                "tug_sec": 25.0,
                "provenance": "simulated",
            },
        ],
    },
}

LIVE_STREAM_ALLOWED_IDS: frozenset[str] = frozenset((*LIVE_DEMO_FIXTURES.keys(), "DEMO_LIVE_SIM"))


def _list_live_demo_patients() -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for pid, entry in LIVE_DEMO_FIXTURES.items():
        prof = entry["profile"]
        out.append(
            {
                "patient_id": pid,
                "condition": prof["condition"],
                "age": prof["age"],
                "sex": prof["sex"],
                "injury_level": prof["injury_level"],
                "ais_grade": prof["ais_grade"],
                "source_dataset": prof["source_dataset"],
                "provenance": "simulated",
                "is_demo": True,
                "supports_live_stream": True,
                "demo_category": "live_sim",
                "demo_notice": LIVE_DEMO_NOTICE,
                "showcase_label": entry["label"],
            }
        )
    return out


def _build_live_demo_bundle(pid: str) -> dict[str, Any] | None:
    entry = LIVE_DEMO_FIXTURES.get(pid)
    if entry is None:
        return None
    prof = {**entry["profile"], "screening": dict(entry["profile"]["screening"])}
    assessments = [dict(a) for a in entry["assessments"]]
    latest_assessment = assessments[-1] if assessments else {}
    clearance_info = evaluate_clearance(
        profile=prof,
        latest_assessment=latest_assessment,
        gait_metrics=None,
        telemetry=None,
        limits_path=DEFAULT_LIMITS_PATH,
    )
    alerts = clearance_info["alerts"]
    return {
        "patient_id": pid,
        "profile": prof,
        "assessments": assessments,
        "sessions": [],
        "gait_measurements": [],
        "patient_telemetry": [],
        "doctor_reports": [],
        "t6_vigil": is_lesion_at_or_above_t6(prof.get("injury_level")),
        "clearance": clearance_info["clearance"],
        "gait_status": clearance_info["gait_status"],
        "telemetry_status": clearance_info["telemetry_status"],
        "alerts": alerts,
        "plan_gate": filter_safe_plans(WEEK1_SAMPLE_FITT_PLANS, alerts),
        "is_demo": True,
        "supports_live_stream": True,
        "demo_category": "live_sim",
        "demo_notice": LIVE_DEMO_NOTICE,
    }


class ReportRequest(BaseModel):
    assessment_stage: str | None = None
    use_cache: bool = True
    lang: str = Field(default="en", max_length=8)


class CopilotQuestionRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=800)
    assessment_stage: str | None = None
    use_cache: bool = True
    lang: str = Field(default="en", max_length=8)


class SignOffRequest(BaseModel):
    clinician_status: Literal["approved", "modified", "rejected", "pending_review"]
    recommended_plan: str = Field(..., min_length=1, max_length=300)
    clinician_notes: str = Field(default="", max_length=2000)
    summary_text: str = Field(default="", max_length=6000)
    session_id: str | None = None


class CreateClinicPatientRequest(BaseModel):
    age: int = Field(..., ge=14, le=105)
    sex: str = Field(..., min_length=1, max_length=16)
    injury_level: str = Field(..., min_length=1, max_length=12)
    ais_grade: str = Field(..., min_length=1, max_length=4)
    days_post_injury: int | None = Field(default=None, ge=0, le=30000)
    notes: str = Field(default="", max_length=500)
    baseline_assessment: dict[str, Any] | None = None
    screening: dict[str, Any] | None = None


class AddClinicAssessmentRequest(BaseModel):
    assessment_stage: str | None = None
    lems: float | None = Field(default=None, ge=0.0, le=50.0)
    walk_10m_speed_ms: float | None = Field(default=None, ge=0.0, le=4.0)
    walk_6m_dist_m: float | None = Field(default=None, ge=0.0, le=1000.0)
    tug_sec: float | None = Field(default=None, ge=0.0, le=300.0)
    wisci_ii: float | None = Field(default=None, ge=0.0, le=20.0)
    scim_iii: float | None = Field(default=None, ge=0.0, le=100.0)
    mas_score: float | None = Field(default=None, ge=0.0, le=4.0)
    assistance_level: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class UpdateClinicScreeningRequest(BaseModel):
    screening: dict[str, Any]


def create_app(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    unity_mirror: UnityMqttMirror | None = None,
    clinic_store_path: Path | None = None,
) -> FastAPI:
    """Create the FastAPI application wired to an explicit SQLite DB path (for safe test isolation)."""
    mirror = unity_mirror if unity_mirror is not None else UnityMqttMirror()

    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        try:
            yield
        finally:
            mirror.stop()

    app = FastAPI(
        title="Cosmos Bionics Digital Twin · Clinical Cockpit API",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
        lifespan=_lifespan,
    )
    app.state.db_path = Path(db_path)
    app.state.unity_mirror = mirror
    app.state.clinic_store_path = Path(clinic_store_path) if clinic_store_path is not None else None

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.middleware("http")
    async def _no_store_frontend_cache(request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def _db() -> Path:
        return Path(app.state.db_path)

    def _cstore() -> Path:
        return app.state.clinic_store_path if app.state.clinic_store_path is not None else clinic_store.DEFAULT_CLINIC_STORE_PATH

    def _require_pid(raw_pid: str) -> str:
        try:
            return validate_single_patient_id(raw_pid)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        index_path = STATIC_DIR / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=404, detail="Dashboard frontend not built.")
        return FileResponse(str(index_path))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        db_file = _db()
        return {
            "status": "ok",
            "mode": "offline_phase1_sci",
            "db_exists": db_file.is_file(),
            "zero_cross_patient_learning": True,
            "requires_clinician_signoff": True,
        }

    @app.get("/api/patients")
    def get_patients() -> dict[str, Any]:
        rows = list_active_sci_patients(db_path=_db())
        enriched: list[dict[str, Any]] = []
        for r in rows:
            pid = r["patient_id"]
            enriched.append(
                {
                    **r,
                    "is_showcase": pid in SHOWCASE_PATIENT_LABELS,
                    "showcase_label": SHOWCASE_PATIENT_LABELS.get(pid),
                    "is_clinic_patient": False,
                }
            )
        clinic_rows = clinic_store.list_clinic_patients(store_path=_cstore())
        all_patients = [*clinic_rows, *enriched]
        screening_demos = [
            {**d, "supports_live_stream": False, "demo_category": "screening"}
            for d in list_screening_demo_patients()
        ]
        return {
            "count": len(all_patients),
            "patients": all_patients,
            "clinic_patients": clinic_rows,
            "demo_patients": [*screening_demos, *_list_live_demo_patients()],
        }

    @app.post("/api/patients")
    def post_create_clinic_patient(body: CreateClinicPatientRequest) -> dict[str, Any]:
        try:
            pid = clinic_store.create_clinic_patient(
                profile_data=body.model_dump(exclude={"baseline_assessment", "screening"}),
                baseline_assessment=body.baseline_assessment,
                screening=body.screening,
                store_path=_cstore(),
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return get_patient_overview(pid)

    @app.post("/api/patients/{patient_id}/assessments")
    def post_clinic_assessment(patient_id: str, body: AddClinicAssessmentRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            clinic_store.add_clinic_assessment(
                pid,
                body.model_dump(exclude_none=True),
                store_path=_cstore(),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return get_patient_overview(pid)

    @app.post("/api/patients/{patient_id}/screening")
    def post_clinic_screening(patient_id: str, body: UpdateClinicScreeningRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            clinic_store.update_clinic_screening(
                pid,
                body.screening,
                store_path=_cstore(),
            )
        except PermissionError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        overview = get_patient_overview(pid)
        return {
            "patient_id": pid,
            "clearance": overview["clearance"],
            "is_safe_for_exoskeleton": overview["is_safe_for_exoskeleton"],
            "alerts": overview["alerts"],
            "plan_gate": overview["plan_gate"],
            "screening_catalog": overview.get("screening_catalog", []),
            "overview": overview,
        }

    @app.get("/api/patients/{patient_id}/overview")
    def get_patient_overview(patient_id: str) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        live_bundle = _build_live_demo_bundle(pid)
        if live_bundle is not None:
            bundle = live_bundle
        elif clinic_store.is_clinic_patient_id(pid):
            try:
                bundle = clinic_store.get_clinic_patient_bundle(
                    pid,
                    store_path=_cstore(),
                    limits_path=DEFAULT_LIMITS_PATH,
                )
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        else:
            try:
                bundle = load_single_sci_patient_bundle(pid, db_path=_db())
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

        mcid = _sanitize_mcid_rows(compute_mcid_deltas(bundle["assessments"]), bundle["assessments"])
        patient_device_data = _build_patient_device_payload(bundle)

        ai2_forecast: dict[str, Any] = {}
        if not bundle.get("is_demo") and not bundle.get("is_clinic_patient"):
            try:
                ai2_forecast = A2Service(A2DataLoader(_db())).prototype_prediction_outputs(pid)
            except Exception:
                ai2_forecast = {}

        a2_context: dict[str, Any] = bundle.get("a2_context") or {}
        if not a2_context:
            try:
                a2_context = analyze_patient_context(
                    bundle["profile"],
                    bundle["assessments"],
                    forecast_summary=ai2_forecast or None,
                )
            except Exception:
                a2_context = {}

        # Overall traffic-light clearance derived strictly from safety_rules.py
        clearance = bundle.get("clearance")
        alerts = bundle["alerts"]
        is_safe = not any(bool(a.get("blocks_exoskeleton")) for a in alerts)
        if not clearance:
            if any(a.get("blocks_exoskeleton") and a.get("id") != "SCREENING_INCOMPLETE" for a in alerts):
                clearance = {"level": "hold", "label": "CLINICAL HOLD · EXO BLOCKED"}
            elif any(a.get("id") == "SCREENING_INCOMPLETE" for a in alerts):
                clearance = {"level": "screening_incomplete", "label": "Screening incomplete, exo not cleared"}
            elif alerts or bundle["t6_vigil"]:
                clearance = {"level": "caution", "label": "PROCEED WITH PRECAUTIONS"}
            else:
                clearance = {"level": "clear", "label": "CLEAR FOR EXOSKELETON"}

        return {
            **bundle,
            "clearance": clearance,
            "is_safe_for_exoskeleton": is_safe,
            "mcid_deltas": mcid,
            "ai2_forecast": ai2_forecast,
            "a2_context": a2_context,
            "patient_device_data": patient_device_data,
            "requires_clinician_signoff": True,
        }

    @app.get("/api/patients/{patient_id}/personalized-forecast")
    def get_personalized_forecast(
        patient_id: str,
        visit_cutoff: int | None = Query(default=None, ge=1),
    ) -> dict[str, Any]:
        """
        Deterministic, Qwen-independent patient-local speed forecast (Track 6 core).
        Returns explicit unavailable contract (`no_validated_measured_model`) for measured EXOSTIM_*
        and clinician-entered CLINIC_* patients, and an experimental simulated-only local trend
        projection (`contextual=False`) for SIM_* patients with >= 6 eligible longitudinal visits.
        """
        pid = _require_pid(patient_id)
        if clinic_store.is_clinic_patient_id(pid):
            try:
                clinic_store.get_clinic_patient_bundle(pid, store_path=_cstore())
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            return {
                "patient_id": pid,
                "policy": "deterministic_local_trend_only",
                "contextual": False,
                "llm_driven": False,
                "clinically_validated": False,
                "simulated_only": False,
                "status": "unavailable",
                "reason_code": "no_validated_measured_model",
                "forecast": {
                    "patient_id": pid,
                    "target_metric": "mean_speed_ms",
                    "unit": "m/s",
                    "horizon_visits": 1,
                    "status": "unavailable",
                    "reason_code": "no_validated_measured_model",
                    "predicted_mean": None,
                    "ci_lower_80": None,
                    "ci_upper_80": None,
                    "input_provenance": "clinician_entered",
                    "provenance": "calculated",
                },
                "requires_clinician_signoff": True,
            }
        repo = PatientIsolatedRepository(db_path=_db())
        try:
            profile = repo.get_patient(pid)
            sessions = repo.get_sessions(pid)
        except PatientNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        cutoff = visit_cutoff if visit_cutoff is not None else max((s.session_number for s in sessions), default=1)
        try:
            projection = forecast_speed(
                profile,
                sessions,
                cutoff,
                horizon=1,
                contextual=False,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        payload = projection.model_dump(mode="json")
        return {
            **payload,
            "patient_id": pid,
            "policy": "deterministic_local_trend_only",
            "contextual": False,
            "llm_driven": False,
            "clinically_validated": False,
            "simulated_only": profile.provenance == "simulated",
            "status": projection.forecast.status,
            "reason_code": projection.forecast.reason_code,
        }

    def _get_demo_bundle(pid: str) -> dict[str, Any] | None:
        live_bundle = _build_live_demo_bundle(pid)
        if live_bundle is not None:
            return live_bundle
        if clinic_store.is_clinic_patient_id(pid):
            try:
                return clinic_store.get_clinic_patient_bundle(pid, store_path=_cstore(), limits_path=DEFAULT_LIMITS_PATH)
            except (KeyError, ValueError):
                return None
        try:
            bundle = load_single_sci_patient_bundle(pid, db_path=_db())
        except (KeyError, ValueError):
            return None
        return bundle if bundle.get("is_demo") else None

    def _pick_demo_inputs(
        bundle: dict[str, Any],
        stage: str | None,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        assessments = bundle.get("assessments") or []
        assess: dict[str, Any] | None = None
        if stage:
            want = stage.strip().lower()
            for a in reversed(assessments):
                if str(a.get("assessment_stage") or "").strip().lower() == want:
                    assess = a
                    break
        if assess is None and assessments:
            assess = assessments[-1]
        gait_rows = bundle.get("gait_measurements") or []
        gait = gait_rows[-1] if gait_rows else None
        return assess, gait

    @app.get("/api/patients/{patient_id}/diagnosis")
    def get_patient_diagnosis(
        patient_id: str,
        stage: str | None = Query(default=None),
        k: int = Query(default=2, ge=1, le=5),
    ) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        demo_bundle = _get_demo_bundle(pid)
        if demo_bundle is not None:
            assess, gait = _pick_demo_inputs(demo_bundle, stage)
            return analyze_clinical_patterns(
                demo_bundle["profile"],
                assessment=assess,
                gait_metrics=gait,
                session_metrics=None,
                telemetry_summary=None,
                k_papers=k,
            )
        try:
            return diagnose_patient_from_db(
                pid,
                db_path=_db(),
                assessment_stage=stage,
                k_papers=k,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/patients/{patient_id}/report")
    @app.post("/api/patients/{patient_id}/clinical-report")
    def post_patient_report(
        patient_id: str,
        body: ReportRequest | None = None,
        lang: str | None = Query(default=None),
        use_cache: bool | None = Query(default=None),
        assessment_stage: str | None = Query(default=None),
    ) -> dict[str, Any]:
        req = body or ReportRequest()
        eff_lang = lang if lang is not None else req.lang
        eff_cache = use_cache if use_cache is not None else req.use_cache
        eff_stage = assessment_stage if assessment_stage is not None else req.assessment_stage
        pid = _require_pid(patient_id)
        demo_bundle = _get_demo_bundle(pid)
        if demo_bundle is not None:
            assess, gait = _pick_demo_inputs(demo_bundle, eff_stage)
            return _run_synthesis(
                mode="auto_report",
                question=None,
                patient_id=None,
                assessment_stage=eff_stage,
                profile=demo_bundle["profile"],
                assessment=assess,
                gait_metrics=gait,
                session_metrics=None,
                forecast_summary=None,
                ranked_plans=None,
                hardware_summary=None,
                condition="sci",
                k=5,
                model=DEFAULT_MODEL,
                ollama_url=DEFAULT_OLLAMA_URL,
                timeout_sec=120.0,
                use_cache=eff_cache,
                cache_path=DEFAULT_ANSWER_CACHE_PATH,
                allow_extractive_fallback=True,
                db_path=_db(),
                use_two_pass=True,
                lang=eff_lang,
            )
        try:
            return generate_clinical_report(
                pid,
                assessment_stage=eff_stage,
                use_cache=eff_cache,
                db_path=_db(),
                lang=eff_lang,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/patients/{patient_id}/clinical-report")
    def get_patient_clinical_report(
        patient_id: str,
        assessment_stage: str | None = Query(default=None),
        use_cache: bool = Query(default=True),
        lang: str = Query(default="en"),
    ) -> dict[str, Any]:
        return post_patient_report(
            patient_id,
            ReportRequest(assessment_stage=assessment_stage, use_cache=use_cache, lang=lang),
        )

    @app.post("/api/patients/{patient_id}/copilot")
    @app.post("/api/patients/{patient_id}/ask")
    def post_patient_copilot(
        patient_id: str,
        body: CopilotQuestionRequest,
        lang: str | None = Query(default=None),
    ) -> dict[str, Any]:
        eff_lang = lang if lang is not None else body.lang
        pid = _require_pid(patient_id)
        demo_bundle = _get_demo_bundle(pid)
        if demo_bundle is not None:
            assess, gait = _pick_demo_inputs(demo_bundle, body.assessment_stage)
            return ask_clinical_copilot(
                body.question,
                patient_id=None,
                assessment_stage=body.assessment_stage,
                profile=demo_bundle["profile"],
                assessment=assess,
                gait_metrics=gait,
                use_cache=body.use_cache,
                db_path=_db(),
                lang=eff_lang,
            )
        try:
            return ask_clinical_copilot(
                body.question,
                patient_id=pid,
                assessment_stage=body.assessment_stage,
                use_cache=body.use_cache,
                db_path=_db(),
                lang=eff_lang,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/patients/{patient_id}/signoff")
    def post_patient_signoff(patient_id: str, body: SignOffRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        if clinic_store.is_clinic_patient_id(pid):
            report_id = f"REP_{pid}_{uuid.uuid4().hex[:8].upper()}"
            created_at = datetime.now(timezone.utc).isoformat()
            row = {
                "report_id": report_id,
                "patient_id": pid,
                "session_id": body.session_id,
                "created_at": created_at,
                "summary_text": body.summary_text,
                "recommended_plan": body.recommended_plan,
                "clinician_status": body.clinician_status,
                "clinician_notes": body.clinician_notes,
            }
            try:
                clinic_store.add_clinic_signoff(pid, row, store_path=_cstore())
            except KeyError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            return {
                "report_id": report_id,
                "patient_id": pid,
                "created_at": created_at,
                "recommended_plan": body.recommended_plan,
                "clinician_status": body.clinician_status,
                "clinician_notes": body.clinician_notes,
            }
        db_file = _db()
        con = sqlite3.connect(db_file)
        try:
            con.execute("PRAGMA foreign_keys = ON;")
            exists = con.execute(
                "SELECT 1 FROM patient_profiles WHERE patient_id = ?",
                (pid,),
            ).fetchone()
            if exists is None:
                raise HTTPException(status_code=404, detail=f"Patient {pid!r} not found.")

            report_id = f"REP_{pid}_{uuid.uuid4().hex[:8].upper()}"
            created_at = datetime.now(timezone.utc).isoformat()
            con.execute(
                """
                INSERT INTO doctor_reports (
                    report_id, patient_id, session_id, created_at,
                    summary_text, recommended_plan, clinician_status, clinician_notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    pid,
                    body.session_id,
                    created_at,
                    body.summary_text,
                    body.recommended_plan,
                    body.clinician_status,
                    body.clinician_notes,
                ),
            )
            con.commit()
        finally:
            con.close()

        return {
            "report_id": report_id,
            "patient_id": pid,
            "created_at": created_at,
            "recommended_plan": body.recommended_plan,
            "clinician_status": body.clinician_status,
            "clinician_notes": body.clinician_notes,
        }

    @app.get("/api/telemetry/replay/{scenario_key}")
    def get_telemetry_replay(scenario_key: str) -> dict[str, Any]:
        key = scenario_key.strip().lower()
        limits = load_device_limits(DEFAULT_LIMITS_PATH)

        # 1. Check Farha's 4 M5-1 scenario CSVs first
        csv_path = SCENARIOS_DIR / f"{key}.csv"
        if csv_path.is_file():
            df = pd.read_csv(csv_path)
            payload = build_unity_payload(df, scenario_id=key, label=f"Scenario · {key.title()}")
            health = _safe_score_joints(df)
            return {**payload, "joint_health": health, "source_tag": "m5_1_scenario_simulated"}

        # 2. Check Omar's unity_bridge demo bundle ('normal', 'thermal_fault', 'overcurrent_fault', 'asymmetry_warning')
        bundle = build_demo_bundle()
        for scen in bundle["scenarios"]:
            if scen["scenario_id"].lower() == key:
                frames_df = pd.DataFrame(scen["frames"])
                frames_df["robot_hip_angle_l_deg"] = frames_df["hip_l"]
                frames_df["robot_hip_angle_r_deg"] = frames_df["hip_r"]
                frames_df["robot_knee_angle_l_deg"] = frames_df["knee_l"]
                frames_df["robot_knee_angle_r_deg"] = frames_df["knee_r"]
                health = _safe_score_joints(frames_df)
                return {**scen, "joint_health": health, "source_tag": "simulated_prototype_bench"}

        # 3. Check raw DB session ID (e.g. SIM_P001_S01..S12)
        con = sqlite3.connect(_db())
        try:
            df = pd.read_sql_query(
                "SELECT * FROM exoskeleton_telemetry WHERE session_id = ? ORDER BY timestamp_sec ASC",
                con,
                params=(scenario_key,),
            )
        finally:
            con.close()

        if df.empty:
            raise HTTPException(
                status_code=404,
                detail=f"Telemetry scenario or session {scenario_key!r} not found (limits: {limits['metadata']['hardware_threshold_provenance']}).",
            )

        payload = build_unity_payload(df, scenario_id=scenario_key)
        health = _safe_score_joints(df)
        return {**payload, "joint_health": health, "source_tag": "simulated_prototype_bench"}

    @app.get("/api/unity/mirror-status")
    def get_unity_mirror_status() -> dict[str, Any]:
        return mirror.status()

    @app.get("/api/telemetry/live-stream")
    async def get_live_telemetry_stream(
        patient_id: str = Query(default="DEMO_LIVE_SIM"),
        max_ticks: int = Query(default=0, ge=0, le=200),
        interval_ms: int = Query(default=140, ge=0, le=1000),
        mirror_unity: bool = Query(default=True),
    ) -> StreamingResponse:
        """
        Stream synthetic 50 Hz exoskeleton demo telemetry over SSE for the 4 DEMO_LIVE_* demo patients
        (plus legacy alias DEMO_LIVE_SIM -> DEMO_LIVE_NORMAL).
        Rejects any real study ID (EXOSTIM_*), SIM_P016, or screening-only demo ID with HTTP 400.
        """
        pid = _require_pid(patient_id)
        if pid not in LIVE_STREAM_ALLOWED_IDS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Simulated live streams are only allowed for DEMO_LIVE_* demo patients ({pid!r} rejected). "
                    "Select DEMO_LIVE_NORMAL, DEMO_LIVE_THERMAL, DEMO_LIVE_ASYMMETRY, or DEMO_LIVE_FATIGUE."
                ),
            )

        canonical_pid = "DEMO_LIVE_NORMAL" if pid == "DEMO_LIVE_SIM" else pid
        fixture = LIVE_DEMO_FIXTURES[canonical_pid]
        scenario = fixture["scenario"]
        profile: dict[str, Any] = {
            **fixture["profile"],
            "patient_id": pid,
            "screening": dict(fixture["profile"]["screening"]),
        }
        assess_for_safety: dict[str, Any] = dict(fixture["assessments"][-1])
        if mirror_unity:
            mirror.ensure_started()

        async def _event_generator() -> AsyncIterator[str]:
            fs = 50.0
            window_len = 250  # 5.0 seconds @ 50 Hz rolling DSP window
            chunk_n = 7       # 7 samples @ 50 Hz = 0.140s exact 1:1 real-time match with interval_ms=140
            sample_idx = 0
            phase_l = 0.0     # Incremental phase integration prevents t * f'(t) frequency explosion
            rng = random.Random(hash(canonical_pid) & 0xFFFFFFFF)

            buf: list[dict[str, Any]] = []
            baseline_cadences: list[float] = []
            baseline_cadence: float | None = None

            def _thermal_envelope(tick: int) -> float:
                if scenario != "thermal":
                    return 0.0
                pos = tick % 60
                # Ticks 0..11: cool and healthy (~39 C)
                if pos < 12:
                    return 0.0
                # Ticks 12..14: ramp into thermal fault
                if pos < 15:
                    return (pos - 11) / 3.0
                # Ticks 15..34: active thermal/overcurrent hold (>70 C, >12.5 A)
                if pos <= 34:
                    return 1.0
                # Ticks 35..38: rapid cooldown below 45 C
                if pos <= 38:
                    return max(0.0, (38 - pos) / 4.0) * 0.25
                return 0.0

            def _is_thermal_hold_tick(tick: int) -> bool:
                return scenario == "thermal" and 15 <= (tick % 60) <= 34

            def _fatigue_factor(tick: int) -> float:
                if scenario != "fatigue":
                    return 0.0
                # Strong onset (~95 steps/min) for ticks 0..5, then progressive drop crossing >=15% by tick 35-45
                pos = tick % 80
                if pos < 6:
                    return 0.0
                if pos <= 60:
                    return min(0.50, ((pos - 5) / 55.0) * 0.50)
                return max(0.0, 0.50 - ((pos - 60) / 20.0) * 0.50)

            def _make_sample(idx: int, tick: int) -> dict[str, Any]:
                nonlocal phase_l
                t = idx / fs
                fat = _fatigue_factor(tick)
                thermal_hold = _is_thermal_hold_tick(tick)

                if scenario == "asymmetry":
                    stride_hz = 0.72 + 0.015 * math.sin(tick * 0.12)
                    stance_l = 0.695
                    stance_r = 0.515
                    hip_amp_l, hip_amp_r = 18.0, 14.0
                    knee_amp_l, knee_amp_r = 52.0, 31.0
                    base_temp, base_curr = 40.5, 4.4
                elif scenario == "thermal":
                    stride_hz = 0.78 + 0.012 * math.sin(tick * 0.12)
                    stance_l, stance_r = 0.60, 0.60
                    hip_amp_l = hip_amp_r = 17.5
                    knee_amp_l = knee_amp_r = 49.0
                    base_temp, base_curr = 39.0, 3.8
                elif scenario == "fatigue":
                    # Starts strong (~95 steps/min = 0.792 Hz) then progressively drops cadence and ROM
                    stride_hz = max(0.52, 0.792 * (1.0 - 0.56 * fat))
                    stance_l = stance_r = min(0.68, 0.60 + 0.12 * fat)
                    hip_amp_l = hip_amp_r = 18.5 * (1.0 - 0.55 * fat)
                    knee_amp_l = knee_amp_r = 52.0 * (1.0 - 0.58 * fat)
                    base_temp, base_curr = 40.2 + 3.5 * fat, 3.9 + 1.2 * fat
                else:
                    # Steady balanced normal gait (~98 steps/min = 0.817 Hz), <3% asymmetry, 38-40 C
                    stride_hz = 0.817 + 0.012 * math.sin(tick * 0.12)
                    stance_l, stance_r = 0.605, 0.598
                    hip_amp_l = hip_amp_r = 18.0
                    knee_amp_l = knee_amp_r = 51.0
                    base_temp, base_curr = 38.8, 3.6

                if thermal_hold:
                    # Protective thermal hold: smoothly hold neutral rest posture (stepping paused)
                    hip_l = 2.0 + rng.uniform(-0.15, 0.15)
                    hip_r = 2.0 + rng.uniform(-0.15, 0.15)
                    knee_l = 4.0 + rng.uniform(-0.15, 0.15)
                    knee_r = 4.0 + rng.uniform(-0.15, 0.15)
                    fp_l = 305.0 + rng.uniform(-3.0, 3.0)
                    fp_r = 305.0 + rng.uniform(-3.0, 3.0)
                    ph_l = phase_l
                else:
                    phase_l = (phase_l + (stride_hz / fs)) % 1.0
                    ph_l = phase_l
                    ph_r = (ph_l + 0.5) % 1.0

                    hip_l = 6.0 + hip_amp_l * math.cos(2.0 * math.pi * ph_l) + rng.uniform(-0.35, 0.35)
                    hip_r = 6.0 + hip_amp_r * math.cos(2.0 * math.pi * ph_r) + rng.uniform(-0.35, 0.35)
                    knee_l = 4.0 + knee_amp_l * math.exp(-0.5 * ((ph_l - 0.80) / 0.09) ** 2) + rng.uniform(-0.4, 0.4)
                    knee_r = 4.0 + knee_amp_r * math.exp(-0.5 * ((ph_r - 0.80) / 0.09) ** 2) + rng.uniform(-0.4, 0.4)

                    fp_l = 610.0 * math.sin(math.pi * ph_l / stance_l) if ph_l < stance_l else 0.0
                    fp_r = 610.0 * math.sin(math.pi * ph_r / stance_r) if ph_r < stance_r else 0.0

                env = _thermal_envelope(tick)
                temp = base_temp + 0.5 * math.sin(tick * 0.10) + (33.0 * env) + rng.uniform(-0.15, 0.15)
                curr = base_curr + (0.0 if thermal_hold else 0.8 * abs(math.sin(2.0 * math.pi * ph_l))) + (9.6 * env) + rng.uniform(-0.08, 0.08)
                err = "WARN_THERMAL_DRIFT" if temp > 65.0 else ("WARN_OVERCURRENT" if curr > 12.0 else "NONE")

                return {
                    "patient_id": pid,
                    "session_id": pid,
                    "timestamp_sec": round(t, 3),
                    "robot_hip_angle_l_deg": round(hip_l, 2),
                    "robot_hip_angle_r_deg": round(hip_r, 2),
                    "robot_knee_angle_l_deg": round(knee_l, 2),
                    "robot_knee_angle_r_deg": round(knee_r, 2),
                    "foot_pressure_l_n": round(fp_l, 1),
                    "foot_pressure_r_n": round(fp_r, 1),
                    "motor_temp_c": round(temp, 2),
                    "motor_current_a": round(curr, 2),
                    "error_code": err,
                    "sample_idx": idx,
                    "provenance": "simulated",
                }

            for _ in range(window_len):
                buf.append(_make_sample(sample_idx, 0))
                sample_idx += 1

            tick = 0
            while True:
                if tick > 0:
                    for _ in range(chunk_n):
                        buf.append(_make_sample(sample_idx, tick))
                        sample_idx += 1
                    if len(buf) > window_len:
                        buf = buf[-window_len:]

                df = pd.DataFrame(buf)
                payload = build_unity_payload(df, scenario_id=pid, label=fixture["label"])
                k_col = df["sample_idx"].tolist()
                ts_col = df["timestamp_sec"].tolist()
                for i_f, frame in enumerate(payload["frames"]):
                    frame["k"] = int(k_col[i_f])
                    frame["ts"] = float(ts_col[i_f])

                # Check recent cooled window for thermal recovery so hold clears once cooled (<55 C & <10 A)
                recent_window = buf[-(chunk_n * 3):]
                latest_temp = max(r["motor_temp_c"] for r in recent_window)
                latest_curr = max(r["motor_current_a"] for r in recent_window)
                thermal_hold_active = _is_thermal_hold_tick(tick) or latest_temp > 65.0 or latest_curr > 12.0
                if scenario == "thermal" and not thermal_hold_active and latest_temp < 55.0 and latest_curr < 10.0:
                    eval_telemetry = recent_window
                    health = _safe_score_joints(pd.DataFrame(recent_window))
                else:
                    eval_telemetry = buf if thermal_hold_active else recent_window
                    health = _safe_score_joints(pd.DataFrame(eval_telemetry))

                gait_summary = dict(payload["gait_summary"])
                if thermal_hold_active:
                    gait_summary["cadence_steps_min"] = 0.0
                    gait_summary["pattern"] = "Paused — Thermal Hold"
                    gait_summary["stepping_paused"] = True
                else:
                    gait_summary["stepping_paused"] = False

                # Session-relative fatigue tracking for DEMO_LIVE_FATIGUE
                cur_cad = gait_summary.get("cadence_steps_min")
                if scenario == "fatigue" and isinstance(cur_cad, (int, float)) and cur_cad > 0:
                    if tick < 3:
                        baseline_cadences.append(float(cur_cad))
                        baseline_cadence = sum(baseline_cadences) / len(baseline_cadences)
                    elif baseline_cadence and baseline_cadence > 0:
                        session_drop = max(0.0, round(((baseline_cadence - float(cur_cad)) / baseline_cadence) * 100.0, 2))
                        prev_drop = float(gait_summary.get("fatigue_drop_pct") or 0.0)
                        gait_summary["fatigue_drop_pct"] = max(prev_drop, session_drop)
                        gait_summary["baseline_cadence_steps_min"] = round(baseline_cadence, 1)

                payload["gait_summary"] = gait_summary
                # After a thermal protective pause, ignore transient half-paused DSP flags while stepping refills
                gait_for_safety = (
                    None
                    if (scenario == "thermal" and not thermal_hold_active and (tick % 60) >= 35)
                    else gait_summary
                )
                live_alerts = check_patient(
                    profile=profile,
                    latest_assessment=assess_for_safety,
                    gait_metrics=gait_for_safety,
                    telemetry=eval_telemetry,
                    limits_path=DEFAULT_LIMITS_PATH,
                )
                if scenario == "fatigue":
                    for a in live_alerts:
                        if a.get("id") == "FLAG_FATIGUE":
                            a["title"] = "Motion-based fatigue proxy (cadence drop >= 15%)"
                live_plan_gate = filter_safe_plans(WEEK1_SAMPLE_FITT_PLANS, live_alerts)
                if any(a.get("blocks_exoskeleton") for a in live_alerts):
                    live_clearance = {"level": "hold", "label": "CLINICAL HOLD · EXO BLOCKED"}
                elif live_alerts:
                    live_clearance = {"level": "caution", "label": "PROCEED WITH PRECAUTIONS"}
                else:
                    live_clearance = {"level": "clear", "label": "CLEAR FOR EXOSKELETON"}

                packet = {
                    "tick": tick,
                    "patient_id": pid,
                    "scenario": scenario,
                    "linked_to_patient": False,
                    "provenance": "simulated",
                    "gait_provenance": "simulated",
                    "sampling_hz": payload["sampling_hz"],
                    "gait_summary": gait_summary,
                    "frames": payload["frames"],
                    "joint_health": health,
                    "live_alerts": live_alerts,
                    "live_clearance": live_clearance,
                    "live_plan_gate": live_plan_gate,
                    "shared_bus_note": "Shared actuator bus reading — protective hold pauses all joints",
                    "source_tag": "live_stream_simulated_bench",
                }
                if mirror_unity and payload["frames"]:
                    unity_frame = format_unity_live_frame(
                        frame=payload["frames"][-1],
                        patient_id=pid,
                        session_id=pid,
                        gait_summary=gait_summary,
                        joint_health=health,
                        live_alerts=live_alerts,
                    )
                    mirror.publish_frame(unity_frame)
                yield f"data: {json.dumps(packet)}\n\n"
                tick += 1
                if max_ticks and tick >= max_ticks:
                    break
                if interval_ms > 0:
                    await asyncio.sleep(interval_ms / 1000.0)

        return StreamingResponse(
            _event_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/hardware/overview")
    def get_hardware_overview() -> dict[str, Any]:
        limits = load_device_limits(DEFAULT_LIMITS_PATH)
        proto = load_prototype_telemetry_sessions(db_path=_db())
        maint = load_maintenance_events(db_path=_db())[:25]
        cwru_metrics: dict[str, Any] = {}
        if CWRU_METRICS_PATH.is_file():
            try:
                cwru_metrics = json.loads(CWRU_METRICS_PATH.read_text(encoding="utf-8"))
            except Exception:
                cwru_metrics = {}
        return {
            "limits": limits,
            "sessions_meta": proto.get("sessions_meta", []),
            "maintenance_events": maint,
            "cwru_metrics": cwru_metrics,
            "available_scenarios": [
                {"id": "normal", "label": "Normal Walking (50 Hz)"},
                {"id": "asymmetry", "label": "Gait Asymmetry > 15%"},
                {"id": "fatigue", "label": "Late-Session Fatigue Drop"},
                {"id": "thermal", "label": "Motor Thermal Spike > 65 °C"},
                {"id": "overcurrent_fault", "label": "Actuator Overcurrent > 12 A"},
            ],
        }

    @app.get("/api/rag/search")
    def get_rag_search(
        q: str = Query(..., min_length=2),
        k: int = Query(default=5, ge=1, le=10),
    ) -> dict[str, Any]:
        hits = rag_search(q.strip(), k=k, condition="sci", require_doi=True, max_per_paper=1)
        return {"query": q.strip(), "count": len(hits), "hits": hits}

    return app


GAIT_SUMMARY_NUMERIC_KEYS = (
    "cadence_steps_min",
    "stance_pct_l",
    "stance_pct_r",
    "symmetry_index",
    "hip_rom_deg",
    "knee_rom_deg",
    "peak_knee_ang_vel_deg_s",
    "fatigue_drop_pct",
)


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and not val.strip():
        return True
    try:
        return bool(pd.isna(val))
    except Exception:
        return False


def _normalize_web_gait_summary(raw_summary: dict[str, Any]) -> dict[str, Any]:
    """Keep numeric values intact and mark missing gait summary fields as 'not available'."""
    out = dict(raw_summary)
    for key in GAIT_SUMMARY_NUMERIC_KEYS:
        val = out.get(key)
        out[key] = "not available" if _is_missing(val) else val
    return out


def _build_patient_device_payload(bundle: dict[str, Any]) -> dict[str, Any] | None:
    """Return recorded device/gait payload for this patient only, or None if no telemetry is recorded."""
    rows = bundle.get("patient_telemetry") or []
    if not rows:
        return None

    gait_rows = bundle.get("gait_measurements") or []
    telem_provs = [str(r.get("provenance") or "").strip().lower() for r in rows]
    is_simulated = any("simulated" in p for p in telem_provs)
    first_telem_prov = str(rows[0].get("provenance") or "").strip()
    if is_simulated:
        provenance = "simulated"
    elif first_telem_prov and all(telem_provs):
        provenance = first_telem_prov
    else:
        provenance = "unknown"

    if gait_rows:
        gait_provs = [str(g.get("provenance") or "").strip().lower() for g in gait_rows]
        gait_is_simulated = any("simulated" in p for p in gait_provs)
        last_gait_prov = str(gait_rows[-1].get("provenance") or "").strip()
        if gait_is_simulated:
            gait_provenance = "simulated"
        elif last_gait_prov and all(gait_provs):
            gait_provenance = last_gait_prov
        else:
            gait_provenance = "unknown"
    else:
        gait_provenance = provenance

    if is_simulated:
        source_tag = "patient_telemetry_simulated"
    elif provenance == "measured":
        source_tag = "patient_telemetry_measured"
    else:
        source_tag = "patient_telemetry_unknown"

    df = pd.DataFrame(rows)
    session_id = str(rows[-1].get("session_id") or bundle["patient_id"])

    if len(rows) < 20:
        return {
            "scenario_id": session_id,
            "insufficient_data": True,
            "sample_count": len(rows),
            "gait_summary": {},
            "frames": [],
            "joint_health": {},
            "provenance": provenance,
            "gait_provenance": gait_provenance,
            "source_tag": source_tag,
        }

    angle_cols = (
        ("robot_hip_angle_l_deg", "hip_l"),
        ("robot_hip_angle_r_deg", "hip_r"),
        ("robot_knee_angle_l_deg", "knee_l"),
        ("robot_knee_angle_r_deg", "knee_r"),
    )
    if all(col in df.columns for col, _ in angle_cols):
        rows_sorted = (
            sorted(rows, key=lambda r: float(r["timestamp_sec"]))
            if "timestamp_sec" in df.columns
            else rows
        )
        raw_gait = analyze_session(df, limits_path=DEFAULT_LIMITS_PATH)
        payload = build_unity_payload(df, scenario_id=session_id, label=f"Patient {bundle['patient_id']}")
        payload["gait_summary"] = _normalize_web_gait_summary(
            {
                **payload.get("gait_summary", {}),
                **{k: raw_gait.get(k) for k in GAIT_SUMMARY_NUMERIC_KEYS},
            }
        )
        for i, frame in enumerate(payload.get("frames", [])):
            src_row = rows_sorted[i] if i < len(rows_sorted) else {}
            if _is_missing(src_row.get("motor_temp_c")):
                frame["motor_temp_c"] = None
                frame["thermal_flag"] = None
                if frame.get("alert_level") != "critical":
                    frame["alert_level"] = "unknown"
            if _is_missing(src_row.get("motor_current_a")):
                frame["motor_current_a"] = None
                if frame.get("alert_level") != "critical":
                    frame["alert_level"] = "unknown"
            for src_col, dst_key in angle_cols:
                if _is_missing(src_row.get(src_col)) or _is_missing(frame.get(dst_key)):
                    frame[dst_key] = None
    else:
        frames = []
        for r in rows:
            raw_temp = r.get("motor_temp_c")
            raw_curr = r.get("motor_current_a")
            temp_val = None if _is_missing(raw_temp) else float(raw_temp)
            curr_val = None if _is_missing(raw_curr) else float(raw_curr)
            if temp_val is not None and temp_val >= 65.0:
                alert_level = "critical"
            elif temp_val is None or curr_val is None:
                alert_level = "unknown"
            else:
                alert_level = "normal"
            frames.append(
                {
                    "timestamp_sec": r.get("timestamp_sec"),
                    "motor_temp_c": temp_val,
                    "motor_current_a": curr_val,
                    "error_code": r.get("error_code"),
                    "knee_l": None if _is_missing(r.get("robot_knee_angle_l_deg")) else float(r["robot_knee_angle_l_deg"]),
                    "knee_r": None if _is_missing(r.get("robot_knee_angle_r_deg")) else float(r["robot_knee_angle_r_deg"]),
                    "alert_level": alert_level,
                }
            )
        payload = {
            "scenario_id": session_id,
            "gait_summary": _normalize_web_gait_summary(dict(gait_rows[-1]) if gait_rows else {}),
            "frames": frames,
        }

    has_missing_motor_io = any(
        _is_missing(r.get("motor_temp_c")) or _is_missing(r.get("motor_current_a"))
        for r in rows
    )
    health = (
        {"unavailable_reason": "Health score not available"}
        if has_missing_motor_io
        else _safe_score_joints(df)
    )
    return {
        **payload,
        "insufficient_data": False,
        "sample_count": len(rows),
        "joint_health": health,
        "provenance": provenance,
        "gait_provenance": gait_provenance,
        "source_tag": source_tag,
    }


def _sanitize_mcid_rows(
    mcid_rows: list[dict[str, Any]],
    assessments: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Never compute a numeric MCID delta or mark Goal Met from a 0.0 walking non-completion placeholder.
    """
    walking_zero_keys = {"walk_10m_speed_ms", "walk_6m_dist_m"}
    out: list[dict[str, Any]] = []
    for row in mcid_rows:
        item = dict(row)
        key = item.get("metric_key")
        if key in walking_zero_keys:
            v0 = item.get("baseline")
            v1 = item.get("latest")
            b_zero = v0 is not None and float(v0) <= 0.0
            l_zero = v1 is not None and float(v1) <= 0.0
            if b_zero and l_zero:
                item["delta"] = None
                item["meets_mcid"] = False
                item["non_completion_state"] = "unable"
                item["status_label"] = "Unable to complete"
            elif b_zero and v1 is not None and float(v1) > 0.0:
                item["delta"] = None
                item["meets_mcid"] = False
                item["non_completion_state"] = "became_able"
                item["status_label"] = "Became able to complete"
            elif l_zero:
                item["delta"] = None
                item["meets_mcid"] = False
                item["non_completion_state"] = "unable"
                item["status_label"] = "Unable to complete"
        out.append(item)
    return out


def _safe_score_joints(df: pd.DataFrame) -> dict[str, Any]:
    try:
        return score_joint_health(df)
    except Exception as exc:
        return {"unavailable_reason": str(exc)}


app = create_app()
