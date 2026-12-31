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

from src.clinical.diagnosis_support import analyze_clinical_patterns, diagnose_patient_from_db
from src.gait.telemetry_features import analyze_session
from src.gait.unity_bridge import build_demo_bundle, build_unity_payload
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
    compute_mcid_deltas,
    list_active_sci_patients,
    list_screening_demo_patients,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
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
        return {
            "count": len(enriched),
            "patients": enriched,
            "demo_patients": list_screening_demo_patients(),
        }

    @app.get("/api/patients/{patient_id}/overview")
    def get_patient_overview(patient_id: str) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        try:
            bundle = load_single_sci_patient_bundle(pid, db_path=_db())
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        mcid = compute_mcid_deltas(bundle["assessments"])
        patient_device_data = _build_patient_device_payload(bundle)

        # Overall traffic-light clearance derived strictly from safety_rules.py
        clearance = bundle.get("clearance")
        if not clearance:
            alerts = bundle["alerts"]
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
            "mcid_deltas": mcid,
            "patient_device_data": patient_device_data,
            "requires_clinician_signoff": True,
        }

    def _get_demo_bundle(pid: str) -> dict[str, Any] | None:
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
    def post_patient_report(patient_id: str, body: ReportRequest) -> dict[str, Any]:
        pid = _require_pid(patient_id)
        demo_bundle = _get_demo_bundle(pid)
        if demo_bundle is not None:
            assess, gait = _pick_demo_inputs(demo_bundle, body.assessment_stage)
            return _run_synthesis(
                mode="auto_report",
                question=None,
                patient_id=None,
                assessment_stage=body.assessment_stage,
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
                use_cache=body.use_cache,
                cache_path=DEFAULT_ANSWER_CACHE_PATH,
                allow_extractive_fallback=True,
                db_path=_db(),
            )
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
            )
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
        # Preserve None/missing values as "not available" in the web payload without editing unity_bridge.py
        payload["gait_summary"] = _normalize_web_gait_summary(
            {
                **payload.get("gait_summary", {}),
                **{k: raw_gait.get(k) for k in GAIT_SUMMARY_NUMERIC_KEYS},
            }
        )
        # Never let missing temp/current/angles be masked by unity_bridge.py defaults (42.0 / 5.0 / NaN)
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


def _safe_score_joints(df: pd.DataFrame) -> dict[str, Any]:
    try:
        return score_joint_health(df)
    except Exception as exc:
        return {"unavailable_reason": str(exc)}


app = create_app()
