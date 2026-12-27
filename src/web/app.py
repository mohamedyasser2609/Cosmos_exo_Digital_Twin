"""
Option B · Custom FastAPI Clinical Web Cockpit Backend (100% Offline, N=1 Isolated).

Serves a dedicated web application (zero Streamlit look, zero external CDN links)
unifying:
  - Single-patient SQLite records (`v_sci_*` views via `data_access.py`)
  - `AI 1` 50 Hz Gait DSP & Unity/3D Replay (`unity_bridge.py` + `telemetry_features.py`)
  - `AI 3` Motor Health & CWRU Bearing Benchmark (`motor_health.py`, `cwru_metrics.json`)
  - `AI 4` Safety Rules, Clinical Diagnosis Mapper & Offline BM25 Search
  - `AI 5` Zero-Input Automated Clinical Report & Optional Q&A (`copilot.py`)
  - Clinician Sign-Off persistence (`doctor_reports` table)
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from src.ai.a2_data import A2DataLoader
from src.ai.a2_service import A2Service
from src.clinical.diagnosis_support import diagnose_patient_from_db
from src.gait.unity_bridge import build_demo_bundle, build_unity_payload
from src.maintenance.motor_health import score_joint_health
from src.rag.copilot import ask_clinical_copilot, generate_clinical_report
from src.rag.retriever import search as rag_search
from src.ui.data_access import (
    DEFAULT_DB_PATH,
    DEFAULT_LIMITS_PATH,
    SHOWCASE_PATIENT_LABELS,
    compute_day1_prior_bands,
    compute_mcid_deltas,
    list_active_sci_patients,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
    load_sci_priors,
    load_single_sci_patient_bundle,
    validate_single_patient_id,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATIC_DIR = Path(__file__).resolve().parent / "static"
SCENARIOS_DIR = PROJECT_ROOT / "data" / "simulated" / "scenarios"
CWRU_METRICS_PATH = PROJECT_ROOT / "models" / "cwru_metrics.json"


class ReportRequest(BaseModel):
    assessment_stage: str | None = None
    use_cache: bool = True


class CopilotQuestionRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=800)
    assessment_stage: str | None = None
    use_cache: bool = True


class SignOffRequest(BaseModel):
    clinician_status: Literal["approved", "modified", "rejected", "pending_review"]
    recommended_plan: str = Field(..., min_length=1, max_length=300)
    clinician_notes: str = Field(default="", max_length=2000)
    summary_text: str = Field(default="", max_length=6000)
    session_id: str | None = None


def create_app(*, db_path: Path = DEFAULT_DB_PATH) -> FastAPI:
    """Create the FastAPI application wired to an explicit SQLite DB path (for safe test isolation)."""
    app = FastAPI(
        title="Cosmos Bionics Digital Twin · Clinical Cockpit API",
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url=None,
    )
    app.state.db_path = Path(db_path)

    if STATIC_DIR.is_dir():
        app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def _db() -> Path:
        return Path(app.state.db_path)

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
                }
            )
        return {"count": len(enriched), "patients": enriched}

    @app.get("/api/patients/{patient_id}/overview")
    def get_patient_overview(patient_id: str) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            bundle = load_single_sci_patient_bundle(pid, db_path=_db())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        priors = load_sci_priors()
        mcid = compute_mcid_deltas(bundle["assessments"])
        day1_bands = compute_day1_prior_bands(bundle["assessments"], priors, arm="tscs")
        day1_bands_sham = compute_day1_prior_bands(bundle["assessments"], priors, arm="sham")

        ai2_forecast: dict[str, Any] = {}
        try:
            ai2_forecast = A2Service(A2DataLoader(_db())).prototype_prediction_outputs(pid)
        except Exception:
            ai2_forecast = {}

        # Overall traffic-light clearance derived strictly from safety_rules.py alerts
        alerts = bundle["alerts"]
        if any(a.get("blocks_exoskeleton") for a in alerts):
            clearance = {"level": "hold", "label": "CLINICAL HOLD · EXO BLOCKED"}
        elif alerts or bundle["t6_vigil"]:
            clearance = {"level": "caution", "label": "PROCEED WITH PRECAUTIONS"}
        else:
            clearance = {"level": "clear", "label": "CLEAR FOR EXOSKELETON"}

        return {
            **bundle,
            "clearance": clearance,
            "mcid_deltas": mcid,
            "day1_prior_bands": day1_bands,
            "day1_prior_bands_sham": day1_bands_sham,
            "ai2_forecast": ai2_forecast,
            "requires_clinician_signoff": True,
        }

    @app.get("/api/patients/{patient_id}/diagnosis")
    def get_patient_diagnosis(
        patient_id: str,
        stage: str | None = Query(default=None),
        k: int = Query(default=2, ge=1, le=5),
    ) -> dict[str, Any]:
        pid = _require_pid(patient_id)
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
    def post_patient_report(patient_id: str, body: ReportRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            return generate_clinical_report(
                pid,
                assessment_stage=body.assessment_stage,
                use_cache=body.use_cache,
                db_path=_db(),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/patients/{patient_id}/copilot")
    def post_patient_copilot(patient_id: str, body: CopilotQuestionRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            return ask_clinical_copilot(
                body.question,
                patient_id=pid,
                assessment_stage=body.assessment_stage,
                use_cache=body.use_cache,
                db_path=_db(),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/patients/{patient_id}/signoff")
    def post_patient_signoff(patient_id: str, body: SignOffRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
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


def _safe_score_joints(df: pd.DataFrame) -> dict[str, Any]:
    try:
        return score_joint_health(df)
    except Exception as exc:
        return {"unavailable_reason": str(exc)}


app = create_app()
