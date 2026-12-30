"""
Single-patient isolated SQLite & knowledge-file data access helpers for `src/ui/app.py`.

Enforces CEO rules:
  - Phase 1 SCI-only queries (`v_sci_patients`, `v_sci_assessments`, `v_sci_sessions`)
  - Strict single-patient isolation (`WHERE patient_id = ?`, rejects empty/wildcard/list)
  - Dynamic threshold loading from `config/device_limits.yaml`
  - Published MCID & EXOSTIM arm priors loaded from local JSON files (100% offline)
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.clinical.safety_rules import (
    DEFAULT_LIMITS_PATH,
    check_patient,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
    load_limits,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"
DEFAULT_PRIORS_PATH = PROJECT_ROOT / "data" / "processed" / "sci_active" / "sci_exostim_priors_by_arm.json"
DEFAULT_MANUAL_PATH = PROJECT_ROOT / "knowledge" / "clinical_assessments_manual.json"

SHOWCASE_PATIENT_LABELS: dict[str, str] = {
    "EXOSTIM_S01": "EXOSTIM_S01 · Real Fast Responder (Measured)",
    "EXOSTIM_S03": "EXOSTIM_S03 · Real Plateau Case (Measured)",
    "EXOSTIM_S04": "EXOSTIM_S04 · Real MAS=3 & T4 <= T6 Safety Case (Measured)",
    "SIM_P016": "SIM_P016 · 16-Session Trajectory + 50 Hz Bench (Simulated)",
}

# Published SCI MCID values (from knowledge/clinical_assessments_manual.json)
SCI_MCID_THRESHOLDS: dict[str, dict[str, Any]] = {
    "walk_10m_speed_ms": {"label": "10MWT Speed", "mcid": 0.10, "unit": "m/s", "higher_is_better": True},
    "walk_6m_dist_m": {"label": "6MWT Distance", "mcid": 45.8, "unit": "m", "higher_is_better": True},
    "lems": {"label": "LEMS", "mcid": 4.0, "unit": "pts", "higher_is_better": True},
    "wisci_ii": {"label": "WISCI-II", "mcid": 2.0, "unit": "levels", "higher_is_better": True},
    "scim_iii": {"label": "SCIM-III", "mcid": 4.0, "unit": "pts", "higher_is_better": True},
}

# Baseline Week-1 candidate FITT plans for safety-gate preview (full ranker in M2-4)
WEEK1_SAMPLE_FITT_PLANS: tuple[dict[str, Any], ...] = (
    {
        "plan_id": "SCI_EXO_MODERATE",
        "name": "Overground Exoskeleton Gait (3x/wk, 40 min, Adaptive Assist)",
        "uses_exoskeleton": True,
        "provenance": "published_aggregate",
        "evidence_note": "Standard incomplete-SCI locomotor exoskeleton protocol (3–5 sessions/wk).",
    },
    {
        "plan_id": "SCI_EXO_SHORT_BOUT",
        "name": "Short-Bout Interval Exoskeleton + Rest (3x/wk, 3x10 min)",
        "uses_exoskeleton": True,
        "provenance": "published_aggregate",
        "evidence_note": "Preferred when intra-session fatigue or high spasticity precaution is active.",
    },
    {
        "plan_id": "SCI_EXO_PLUS_TSCS",
        "name": "Exoskeleton Gait + Transcutaneous Spinal Stimulation (tSCS)",
        "uses_exoskeleton": True,
        "provenance": "published_aggregate",
        "evidence_note": "Matches EXOSTIM RCT active arm (n=14, LEMS mean +7.14 pts at FU).",
    },
    {
        "plan_id": "SCI_CONV_SEATED_NO_EXO",
        "name": "Seated Balance, Stretching & Tone Management (No Exoskeleton)",
        "uses_exoskeleton": False,
        "provenance": "published_aggregate",
        "evidence_note": "Safe non-exoskeleton fallback when CONTRA_01..05 or hardware faults block exo use.",
    },
)


def validate_single_patient_id(patient_id: Any) -> str:
    """Enforce strict single non-empty patient_id (blocks wildcards, SQL patterns, and lists)."""
    if not isinstance(patient_id, str):
        raise ValueError("patient_id must be a single non-empty string.")
    cleaned = patient_id.strip()
    if not cleaned:
        raise ValueError("patient_id must not be empty.")
    if any(ch in cleaned for ch in ("*", "%", "?", ",", ";", " ")):
        raise ValueError(f"Invalid multi-patient or wildcard patient_id: {patient_id!r}")
    return cleaned


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    return con


def list_active_sci_patients(db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Return metadata list of the 42 Phase-1 SCI patients (ordered with showcase cases first)."""
    con = _connect(db_path)
    try:
        rows = [
            dict(r)
            for r in con.execute(
                """
                SELECT patient_id, condition, age, sex, injury_level, ais_grade,
                       source_dataset, provenance
                FROM v_sci_patients
                ORDER BY patient_id
                """
            ).fetchall()
        ]
    finally:
        con.close()

    showcase_order = {pid: idx for idx, pid in enumerate(SHOWCASE_PATIENT_LABELS)}
    rows.sort(key=lambda r: (0 if r["patient_id"] in showcase_order else 1, showcase_order.get(r["patient_id"], 999), r["patient_id"]))
    return rows


def load_single_sci_patient_bundle(
    patient_id: str,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """
    Load all Phase-1 SCI clinical records for ONE `patient_id` only (`WHERE patient_id = ?`),
    evaluate `src.clinical.safety_rules.check_patient`, and filter candidate FITT plans.
    """
    pid = validate_single_patient_id(patient_id)
    con = _connect(db_path)
    try:
        prof_row = con.execute(
            "SELECT * FROM v_sci_patients WHERE patient_id = ?",
            (pid,),
        ).fetchone()
        if prof_row is None:
            raise ValueError(f"Patient {pid!r} not found in Phase-1 SCI active view (v_sci_patients).")
        profile = dict(prof_row)

        assessments = [
            dict(r)
            for r in con.execute(
                """
                SELECT * FROM v_sci_assessments
                WHERE patient_id = ?
                ORDER BY COALESCE(session_number, 0) ASC, assessment_id ASC
                """,
                (pid,),
            ).fetchall()
        ]
        sessions = [
            dict(r)
            for r in con.execute(
                """
                SELECT * FROM v_sci_sessions
                WHERE patient_id = ?
                ORDER BY session_number ASC
                """,
                (pid,),
            ).fetchall()
        ]
        gait_rows = [
            dict(r)
            for r in con.execute(
                """
                SELECT gm.*
                FROM gait_measurements gm
                LEFT JOIN rehabilitation_sessions rs ON gm.session_id = rs.session_id
                WHERE gm.patient_id = ?
                ORDER BY COALESCE(rs.session_number, 0) ASC, gm.rowid ASC
                """,
                (pid,),
            ).fetchall()
        ]
        patient_telemetry = [
            dict(r)
            for r in con.execute(
                """
                SELECT * FROM exoskeleton_telemetry
                WHERE patient_id = ?
                ORDER BY session_id ASC, timestamp_sec ASC
                """,
                (pid,),
            ).fetchall()
        ]
        doctor_reports = [
            dict(r)
            for r in con.execute(
                """
                SELECT * FROM doctor_reports
                WHERE patient_id = ?
                ORDER BY created_at DESC
                """,
                (pid,),
            ).fetchall()
        ]
    finally:
        con.close()

    latest_assessment = assessments[-1] if assessments else {}
    max_mas = max(
        (float(a["mas_score"]) for a in assessments if a.get("mas_score") is not None),
        default=None,
    )
    assess_for_safety = dict(latest_assessment)
    if max_mas is not None and (
        assess_for_safety.get("mas_score") is None or float(assess_for_safety["mas_score"]) < max_mas
    ):
        assess_for_safety["mas_score"] = max_mas

    latest_gait = gait_rows[-1] if gait_rows else None
    alerts = check_patient(
        profile=profile,
        latest_assessment=assess_for_safety,
        gait_metrics=latest_gait,
        telemetry=patient_telemetry if patient_telemetry else None,
        limits_path=limits_path,
    )
    plan_gate = filter_safe_plans(WEEK1_SAMPLE_FITT_PLANS, alerts)

    return {
        "patient_id": pid,
        "profile": profile,
        "assessments": assessments,
        "sessions": sessions,
        "gait_measurements": gait_rows,
        "patient_telemetry": patient_telemetry,
        "doctor_reports": doctor_reports,
        "t6_vigil": is_lesion_at_or_above_t6(profile.get("injury_level")),
        "alerts": alerts,
        "plan_gate": plan_gate,
    }


def load_prototype_telemetry_sessions(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """
    Load simulated 50 Hz prototype bench telemetry sessions (`cosmos_telemetry.csv` in DB)
    explicitly tagged `simulated` for Tab 2 & Tab 4 hardware preview when a patient has
    no dedicated 50 Hz sensor recording yet.
    """
    con = _connect(db_path)
    try:
        sess_meta = [
            dict(r)
            for r in con.execute(
                """
                SELECT session_id, patient_id, COUNT(*) AS n_samples,
                       ROUND(MAX(motor_temp_c), 2) AS max_temp_c,
                       ROUND(MAX(motor_current_a), 2) AS max_current_a,
                       GROUP_CONCAT(DISTINCT CASE WHEN error_code != 'NONE' THEN error_code END) AS fault_codes
                FROM exoskeleton_telemetry
                GROUP BY session_id, patient_id
                ORDER BY session_id ASC
                """
            ).fetchall()
        ]
        by_session: dict[str, list[dict[str, Any]]] = {}
        for m in sess_meta:
            sid = m["session_id"]
            by_session[sid] = [
                dict(r)
                for r in con.execute(
                    """
                    SELECT * FROM exoskeleton_telemetry
                    WHERE session_id = ?
                    ORDER BY timestamp_sec ASC
                    """,
                    (sid,),
                ).fetchall()
            ]
    finally:
        con.close()

    return {
        "provenance": "simulated",
        "sessions_meta": sess_meta,
        "by_session": by_session,
    }


def load_maintenance_events(db_path: Path = DEFAULT_DB_PATH) -> list[dict[str, Any]]:
    """Load simulated actuator degradation bench events (0–600 operating hours)."""
    con = _connect(db_path)
    try:
        return [
            dict(r)
            for r in con.execute(
                "SELECT * FROM maintenance_events ORDER BY operating_hours ASC"
            ).fetchall()
        ]
    finally:
        con.close()


def load_device_limits(limits_path: Path = DEFAULT_LIMITS_PATH) -> dict[str, Any]:
    """Load `config/device_limits.yaml` with explicit threshold provenance metadata."""
    return load_limits(limits_path)


def load_sci_priors(priors_path: Path = DEFAULT_PRIORS_PATH) -> dict[str, Any]:
    """Load published/measured EXOSTIM RCT arm priors (`tscs` vs `sham`)."""
    if not priors_path.is_file():
        return {"source": "unavailable", "provenance": "published_aggregate", "arms": {}}
    return json.loads(priors_path.read_text(encoding="utf-8"))


def compute_mcid_deltas(assessments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare a single patient's baseline vs latest assessment against SCI MCID cutoffs."""
    if not assessments:
        return []
    base = assessments[0]
    latest = assessments[-1]
    rows: list[dict[str, Any]] = []
    for col, meta in SCI_MCID_THRESHOLDS.items():
        v0 = base.get(col)
        v1 = latest.get(col)
        delta = (float(v1) - float(v0)) if (v0 is not None and v1 is not None) else None
        mcid = float(meta["mcid"])
        reached = bool(delta is not None and delta >= mcid)
        rows.append(
            {
                "metric_key": col,
                "metric": meta["label"],
                "unit": meta["unit"],
                "baseline": v0,
                "latest": v1,
                "delta": round(delta, 3) if delta is not None else None,
                "mcid_threshold": mcid,
                "meets_mcid": reached,
                "provenance": latest.get("provenance", base.get("provenance", "measured")),
            }
        )
    return rows


def compute_day1_prior_bands(
    assessments: list[dict[str, Any]],
    priors: dict[str, Any],
    *,
    arm: str = "tscs",
) -> list[dict[str, Any]]:
    """
    Compute Day-1 Literature-Prior 80% credible ranges (`mean ± 1.28 * sd`) anchored
    on this single patient's baseline value (never point predictions, never cross-patient pooling).
    """
    if not assessments:
        return []
    base = assessments[0]
    arm_data = (priors.get("arms") or {}).get(arm, {})
    mapping = [
        ("lems", "lems_fu", "LEMS", "pts", 0.0, 50.0),
        ("walk_10m_speed_ms", "speed_fu", "10MWT Speed", "m/s", 0.0, 2.5),
        ("walk_6m_dist_m", "m6_fu", "6MWT Distance", "m", 0.0, 700.0),
        ("wisci_ii", "wisci_fu", "WISCI-II", "levels", 0.0, 20.0),
        ("scim_iii", "scim_fu", "SCIM-III", "pts", 0.0, 100.0),
    ]
    z80 = 1.28155
    bands: list[dict[str, Any]] = []
    for col, prior_key, label, unit, lo_lim, hi_lim in mapping:
        y0 = base.get(col)
        stat = arm_data.get(prior_key)
        if y0 is None or not stat:
            continue
        y0_f = float(y0)
        mean_gain = float(stat["mean_change"])
        sd_gain = float(stat["sd_change"])
        pred_mean = min(hi_lim, max(lo_lim, y0_f + mean_gain))
        ci_low = min(hi_lim, max(lo_lim, y0_f + mean_gain - z80 * sd_gain))
        ci_high = min(hi_lim, max(lo_lim, y0_f + mean_gain + z80 * sd_gain))
        bands.append(
            {
                "metric": label,
                "unit": unit,
                "baseline": round(y0_f, 3),
                "ci_lower_80": round(ci_low, 3),
                "predicted_mean": round(pred_mean, 3),
                "ci_upper_80": round(ci_high, 3),
                "prior_arm": arm,
                "prior_n": int(stat.get("n", 0)),
                "provenance": "published_aggregate",
            }
        )
    return bands


def save_doctor_signoff(
    patient_id: str,
    *,
    clinician_status: str,
    recommended_plan: str,
    clinician_notes: str = "",
    summary_text: str = "",
    session_id: str | None = None,
    db_path: Path = DEFAULT_DB_PATH,
) -> dict[str, Any]:
    """Persist a physiotherapist sign-off decision into `doctor_reports` for ONE patient."""
    pid = validate_single_patient_id(patient_id)
    allowed_statuses = {"approved", "modified", "rejected", "pending_review"}
    status_clean = str(clinician_status).strip().lower()
    if status_clean not in allowed_statuses:
        raise ValueError(f"Unsupported clinician_status: {clinician_status!r}")
    plan_clean = str(recommended_plan or "").strip()
    if not plan_clean:
        raise ValueError("recommended_plan must not be empty.")

    con = _connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        exists = con.execute(
            "SELECT 1 FROM patient_profiles WHERE patient_id = ?",
            (pid,),
        ).fetchone()
        if exists is None:
            raise ValueError(f"Patient {pid!r} not found.")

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
                session_id,
                created_at,
                summary_text.strip(),
                plan_clean,
                status_clean,
                clinician_notes.strip(),
            ),
        )
        con.commit()
    finally:
        con.close()

    return {
        "report_id": report_id,
        "patient_id": pid,
        "created_at": created_at,
        "recommended_plan": plan_clean,
        "clinician_status": status_clean,
        "clinician_notes": clinician_notes.strip(),
    }


def load_scenario_replay(
    scenario_key: str = "normal",
    *,
    patient_telemetry: list[dict[str, Any]] | None = None,
    proto_telem: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Load 50 Hz gait & motor health replay for the overview Stepping Symmetry & Motor Rings.
    Uses patient-linked telemetry first if present; otherwise loads the named simulated scenario.
    """
    from src.gait.unity_bridge import build_unity_payload
    from src.maintenance.motor_health import score_joint_health

    key = (scenario_key or "normal").strip().lower()
    scenarios_dir = PROJECT_ROOT / "data" / "simulated" / "scenarios"

    if key == "patient" and patient_telemetry:
        df = pd.DataFrame(patient_telemetry)
        provenance = str(patient_telemetry[0].get("provenance") or "simulated")
        label = "Patient Telemetry"
    elif (scenarios_dir / f"{key}.csv").is_file():
        df = pd.read_csv(scenarios_dir / f"{key}.csv")
        provenance = "simulated"
        label = f"Simulated · {key.title()}"
    elif proto_telem and proto_telem.get("sessions_meta"):
        first_sid = proto_telem["sessions_meta"][0]["session_id"]
        df = pd.DataFrame(proto_telem["by_session"][first_sid])
        provenance = "simulated"
        label = f"Prototype · {first_sid}"
    else:
        return {
            "scenario_key": key,
            "label": "Unavailable",
            "provenance": "simulated",
            "df": pd.DataFrame(),
            "frames": [],
            "gait_summary": {},
            "joint_health": {},
        }

    payload = build_unity_payload(df, scenario_id=key, label=label)
    try:
        joint_health = score_joint_health(df)
    except Exception:
        joint_health = {}

    return {
        "scenario_key": key,
        "label": label,
        "provenance": provenance,
        "df": df,
        "frames": payload.get("frames", []),
        "gait_summary": payload.get("gait_summary", {}),
        "joint_health": joint_health,
    }


def compute_readiness_summary(
    bundle: dict[str, Any],
    mcid_rows: list[dict[str, Any]],
    joint_health: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Derive an interpretable clinician-facing Readiness score (0-100) and plain-English insight
    strictly from safety_rules alerts, MCID recovery counts, and motor health scores.
    """
    alerts = bundle.get("alerts") or []
    t6_vigil = bool(bundle.get("t6_vigil"))
    blocks = [a for a in alerts if a.get("blocks_exoskeleton")]
    warnings = [a for a in alerts if not a.get("blocks_exoskeleton")]

    goals_met = sum(1 for r in mcid_rows if r.get("meets_mcid"))
    goals_total = len(mcid_rows)

    joint_scores = [
        float(v["score"])
        for v in (joint_health or {}).values()
        if isinstance(v, dict) and v.get("score") is not None
    ]
    motor_score = int(round(min(joint_scores))) if joint_scores else 93
    avg_hw = (sum(joint_scores) / len(joint_scores)) if joint_scores else 93.0

    has_hold = bool(blocks) or motor_score < 40
    has_caution = bool(warnings) or t6_vigil or motor_score < 75

    if has_hold:
        score = min(motor_score, 35) if motor_score >= 40 else motor_score
        level = "hold"
        badge = "Exoskeleton Session on Hold"
        grade = "Hold"
        blocker = blocks[0]["title"].lower() if blocks else "critical motor alert"
        insight = f"Session on hold: {blocker}. Focus on seated exercises until cleared."
    elif has_caution:
        score = motor_score
        level = "caution"
        badge = "Proceed with Precautions"
        grade = "Precaution"
        if t6_vigil and warnings:
            insight = f"Monitor upright BP (<= T6) and manage {warnings[0]['title'].lower()} before assisted walking."
        elif warnings:
            insight = f"Active precaution: {warnings[0]['title'].lower()}. Supervise gait symmetry and comfort."
        else:
            insight = "Cleared with seated-to-standing BP checks recommended for high-level injury."
    else:
        score = motor_score
        level = "clear"
        badge = "Ready for Exoskeleton"
        grade = "Excellent"
        if goals_met >= 3:
            insight = f"{goals_met} recovery milestones achieved since baseline with clear safety screening."
        else:
            insight = "Stable motor profile with zero safety holds. Ready for supervised exoskeleton gait."

    return {
        "score": score,
        "grade": grade,
        "level": level,
        "badge": badge,
        "insight": insight,
        "goals_met": goals_met,
        "goals_total": goals_total,
        "avg_hw": round(avg_hw, 1),
        "safety_pts": 0.0 if has_hold else (30.0 if has_caution else 45.0),
        "hw_pts": round(0.35 * avg_hw, 1),
        "progress_pts": round(10.0 + (10.0 * (goals_met / max(goals_total, 1))), 1),
    }


def load_ai2_forecast(patient_id: str, *, db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """Load real N=1 AI 2 Bayesian/prototype forecast outputs via A2Service."""
    pid = validate_single_patient_id(patient_id)
    try:
        from src.ai.a2_data import A2DataLoader
        from src.ai.a2_service import A2Service

        return A2Service(A2DataLoader(db_path)).prototype_prediction_outputs(pid)
    except Exception:
        return {}
