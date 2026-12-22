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
from pathlib import Path
from typing import Any

import httpx
from pydantic import TypeAdapter

from src.contracts.schemas import PatientOverview, PatientSummary, TherapyPlanOption
from src.db import DEFAULT_DB_PATH, PatientIsolatedRepository, validate_single_patient_id
from src.clinical.safety_rules import (
    DEFAULT_LIMITS_PATH,
    check_patient,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
    load_limits,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_PRIORS_PATH = PROJECT_ROOT / "data" / "processed" / "sci_active" / "sci_exostim_priors_by_arm.json"
DEFAULT_MANUAL_PATH = PROJECT_ROOT / "knowledge" / "clinical_assessments_manual.json"

SHOWCASE_PATIENT_LABELS: dict[str, str] = {
    "EXOSTIM_S01": "EXOSTIM_S01 · Real Fast Responder (Measured)",
    "EXOSTIM_S03": "EXOSTIM_S03 · Real Plateau Case (Measured)",
    "EXOSTIM_S04": "EXOSTIM_S04 · Measured T4 Safety Case (Measured)",
    "SIM_P016": "SIM_P016 · 16-Session Trajectory (Simulated)",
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


def _connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    return con


def _read_api(api_url: str, path: str) -> bytes:
    response = httpx.get(api_url.rstrip("/") + path, timeout=5, trust_env=False)
    response.raise_for_status()
    return response.content


def list_active_sci_patients(
    db_path: Path = DEFAULT_DB_PATH, *, api_url: str | None = None
) -> list[dict[str, Any]]:
    """Keep showcase ordering in the presentation layer."""
    if api_url:
        patients = TypeAdapter(list[PatientSummary]).validate_json(_read_api(api_url, "/patients"))
    else:
        patients = PatientIsolatedRepository(db_path).list_patients()
    rows = [p.model_dump(mode="json") for p in patients if p.condition == "sci"]

    showcase_order = {pid: idx for idx, pid in enumerate(SHOWCASE_PATIENT_LABELS)}
    rows.sort(key=lambda r: (showcase_order.get(r["patient_id"], len(showcase_order)), r["patient_id"]))
    return rows


def load_single_sci_patient_bundle(
    patient_id: str,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
    api_url: str | None = None,
) -> dict[str, Any]:
    """Load one clinical history and apply the existing UI safety policy."""
    pid = validate_single_patient_id(patient_id)
    if api_url:
        overview = PatientOverview.model_validate_json(_read_api(api_url, f"/patients/{pid}/overview"))
    else:
        overview = PatientIsolatedRepository(db_path).get_overview(pid)
    if overview.patient_id != pid or overview.profile.condition != "sci":
        raise ValueError("Overview does not match the requested SCI patient")
    bundle = overview.model_dump(mode="json")
    profile = bundle["profile"]
    assessments = bundle["assessments"]
    gait_rows = bundle["gait_measurements"]
    patient_telemetry = bundle["patient_telemetry"]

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
    plans = [
        TherapyPlanOption.model_validate(p).model_dump(mode="json", exclude_unset=True)
        for p in WEEK1_SAMPLE_FITT_PLANS
    ]
    return {
        **bundle,
        "t6_vigil": is_lesion_at_or_above_t6(profile.get("injury_level")),
        "alerts": alerts,
        "plan_gate": filter_safe_plans(plans, alerts),
    }


def load_prototype_telemetry_sessions(db_path: Path = DEFAULT_DB_PATH) -> dict[str, Any]:
    """
    Load simulated 50 Hz prototype bench telemetry sessions (`cosmos_telemetry.csv` in DB)
    explicitly tagged `simulated` for Tab 2 & Tab 4 hardware preview when a patient has
    no dedicated 50 Hz sensor recording yet.
    """
    # This bench recording is independent of the selected clinical patient.
    bench = ("SIM_P001", "cosmos_telemetry_simulated_unverified_v1")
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
                WHERE patient_id = ? AND source_dataset = ? AND provenance = 'simulated'
                GROUP BY session_id, patient_id
                ORDER BY session_id ASC
                """, bench,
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
                    WHERE patient_id = ? AND source_dataset = ? AND provenance = 'simulated'
                      AND session_id = ?
                    ORDER BY timestamp_sec ASC
                    """,
                    (*bench, sid),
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
