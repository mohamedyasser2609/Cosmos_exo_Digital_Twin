"""
M1-1 · Clinical Contraindication & Configurable Safety-Flag Engine (AI 4).

Evaluates a single patient's clinical profile, latest assessment, gait metrics,
forecast history, and exoskeleton telemetry against:
  - 5 absolute contraindications (CONTRA_01 .. CONTRA_05) -> blocks exoskeleton plans
  - 5 automated session/clinical flags (FLAG_SPASTICITY, FLAG_ASYMMETRY,
    FLAG_FATIGUE, FLAG_PLATEAU, FLAG_ACTUATOR_THERMAL_CURRENT)

All thresholds are read from config/device_limits.yaml (never hardcoded) and every
alert carries its provenance source ('clinical_rule' vs 'simulated_hw_limit') and
requires_clinician_signoff = True.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_RULES_PATH = PROJECT_ROOT / "knowledge" / "safety_contraindications.json"
DEFAULT_LIMITS_PATH = PROJECT_ROOT / "config" / "device_limits.yaml"

VALID_SCREENING_STATES = frozenset({"cleared", "contraindicated", "unknown"})

# Clinician-entered screening items required before clearing overground crutch-exo use.
SCREENING_ITEMS: dict[str, str] = {
    "bone_density_fracture": "Bone density and fracture history",
    "cardiovascular_dvt": "Cardiovascular and DVT status",
    "pressure_sores": "Pressure sores / skin integrity at cuff sites",
    "range_of_motion": "Hip/knee/ankle range of motion",
    "autonomic_dysreflexia": "Autonomic dysreflexia status",
    "blood_pressure_drop_on_standing": "Blood pressure drop on standing (orthostatic)",
    "arm_shoulder_strength": "Arm and shoulder strength for crutch support",
    "shoulder_wrist_pain": "Shoulder or wrist pain",
    "trunk_standing_balance": "Trunk and standing balance",
    "fall_risk": "Fall risk",
}

_LEGACY_CONTRA_KEYS: dict[str, tuple[str, ...]] = {
    "bone_density_fracture": ("severe_osteoporosis", "unhealed_fracture"),
    "cardiovascular_dvt": ("unstable_cardiovascular", "acute_dvt"),
    "pressure_sores": ("unhealed_pressure_injury", "skin_breakdown_at_cuff"),
    "range_of_motion": ("fixed_contracture", "fixed_joint_contracture"),
    "autonomic_dysreflexia": ("uncontrolled_autonomic_dysreflexia",),
    "blood_pressure_drop_on_standing": ("severe_orthostatic_hypotension",),
}

_LEGACY_CONTRA_IDS: dict[str, str] = {
    "bone_density_fracture": "CONTRA_01",
    "cardiovascular_dvt": "CONTRA_02",
    "pressure_sores": "CONTRA_03",
    "range_of_motion": "CONTRA_04",
    "autonomic_dysreflexia": "CONTRA_05",
}


def resolve_screening_states(
    profile: Mapping[str, Any] | None = None,
    latest_assessment: Mapping[str, Any] | None = None,
    *,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, str]:
    """Resolve clinician-entered screening states (cleared | contraindicated | unknown).

    Missing items always resolve to 'unknown'. Never derives screening from LEMS
    or other functional scores.
    """
    prof = dict(profile or {})
    assess = dict(latest_assessment or {})
    raw_screening = prof.get("screening") if isinstance(prof.get("screening"), Mapping) else {}
    explicit_contras = {str(c).upper() for c in (prof.get("contraindications") or [])}

    cfg = load_limits(limits_path)
    cl_cfg = cfg.get("clinical_thresholds", {})
    sbp_rise = _to_float(prof.get("sbp_rise_mmhg") or assess.get("sbp_rise_mmhg"))
    sbp_limit = float(cl_cfg.get("autonomic_dysreflexia_sbp_rise_mmhg", 20.0))
    high_lesion = is_lesion_at_or_above_t6(prof.get("injury_level"))

    states: dict[str, str] = {}
    for item in SCREENING_ITEMS:
        raw_val = raw_screening.get(item) if item in raw_screening else prof.get(item)
        state = "unknown"
        if isinstance(raw_val, str) and raw_val.strip().lower() in VALID_SCREENING_STATES:
            state = raw_val.strip().lower()

        # Legacy explicit contraindication booleans/IDs always mark contraindicated.
        if any(bool(prof.get(k)) for k in _LEGACY_CONTRA_KEYS.get(item, ())):
            state = "contraindicated"
        contra_id = _LEGACY_CONTRA_IDS.get(item)
        if contra_id and contra_id in explicit_contras:
            state = "contraindicated"
        if item == "autonomic_dysreflexia" and high_lesion and sbp_rise is not None and sbp_rise >= sbp_limit:
            state = "contraindicated"

        states[item] = state
    return states


def load_safety_catalog(rules_path: Path = DEFAULT_RULES_PATH) -> dict[str, dict[str, Any]]:
    """Load CONTRA_* and FLAG_* definitions keyed by rule ID."""
    raw = json.loads(rules_path.read_text(encoding="utf-8"))
    catalog: dict[str, dict[str, Any]] = {}
    for item in raw.get("absolute_contraindications", []):
        catalog[item["id"]] = item
    for item in raw.get("precautions_and_session_flags", []):
        catalog[item["id"]] = item
    return catalog


def load_limits(limits_path: Path = DEFAULT_LIMITS_PATH) -> dict[str, Any]:
    """Load configurable clinical and hardware thresholds from YAML."""
    return yaml.safe_load(limits_path.read_text(encoding="utf-8"))


def is_lesion_at_or_above_t6(injury_level: str | None) -> bool:
    """
    Return True for cervical (C1-C8) or upper-thoracic (T1-T6 / D1-D6) SCI levels.
    Handles single levels ('C4', 'T6', 'D5') and compound clinical notation ('C5/C6', 'T4-T6', 'T5 incomplete').
    """
    if not injury_level:
        return False
    matches = re.findall(r"\b([CTDL])\s*(\d{1,2})\b", str(injury_level).upper())
    if not matches:
        return False
    for region, num_str in matches:
        num = int(num_str)
        if region == "C" and 1 <= num <= 8:
            return True
        if region in ("T", "D") and 1 <= num <= 6:  # 'D' (dorsal) appears in European SCI datasets like EXOSTIM
            return True
    return False


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _make_alert(
    rule_id: str,
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    severity: str,
    blocks_exoskeleton: bool,
    reason: str,
    source: str,
) -> dict[str, Any]:
    entry = catalog.get(rule_id, {})
    title = entry.get("condition") or entry.get("trigger") or rule_id
    rec = entry.get("action") or entry.get("recommendation") or "Clinician review required."
    return {
        "id": rule_id,
        "severity": severity,
        "blocks_exoskeleton": blocks_exoskeleton,
        "title": title,
        "reason": reason,
        "recommendation": rec,
        "source": source,
        "requires_clinician_signoff": True,
    }


def check_patient(
    profile: Mapping[str, Any] | None = None,
    latest_assessment: Mapping[str, Any] | None = None,
    gait_metrics: Mapping[str, Any] | None = None,
    telemetry: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    forecast_history: Iterable[Mapping[str, Any]] | None = None,
    *,
    rules_path: Path = DEFAULT_RULES_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> list[dict[str, Any]]:
    """
    Evaluate all 10 clinical & hardware safety rules for a single patient.

    Parameters
    ----------
    profile : patient profile dict (may include explicit contraindication booleans or
              `contraindications: ["CONTRA_01", ...]`, `injury_level`, `sbp_rise_mmhg`)
    latest_assessment : clinical assessment dict (`mas_score`, `mas_left`, `mas_right`, `rpe`)
    gait_metrics : gait summary dict (`symmetry_index`, `stance_pct_l`, `stance_pct_r`,
                   `fatigue_drop_pct`, `cadence_drop_pct`, `speed_drop_pct`, `rpe`)
    telemetry : single telemetry dict OR iterable of 50 Hz telemetry dicts
                (`motor_temp_c`, `motor_current_a`, `error_code`)
    forecast_history : ordered iterable of past session forecast comparisons
                       `[{"actual": 0.22, "ci_lower_80": 0.28}, ...]`
    """
    prof = dict(profile or {})
    assess = dict(latest_assessment or {})
    gait = dict(gait_metrics or {})

    catalog = load_safety_catalog(rules_path)
    cfg = load_limits(limits_path)
    hw_cfg = cfg.get("hardware_limits", {})
    cl_cfg = cfg.get("clinical_thresholds", {})

    explicit_contras = {str(c).upper() for c in (prof.get("contraindications") or [])}
    alerts: list[dict[str, Any]] = []

    # --- 1. Absolute Contraindications (CONTRA_01 .. CONTRA_05) ---
    if (
        "CONTRA_01" in explicit_contras
        or bool(prof.get("severe_osteoporosis"))
        or bool(prof.get("unhealed_fracture"))
    ):
        alerts.append(
            _make_alert(
                "CONTRA_01",
                catalog,
                severity="block",
                blocks_exoskeleton=True,
                reason="Severe osteoporosis or unhealed lower-limb/spinal fracture flagged on patient profile.",
                source="clinical_rule",
            )
        )

    if (
        "CONTRA_02" in explicit_contras
        or bool(prof.get("unstable_cardiovascular"))
        or bool(prof.get("acute_dvt"))
        or bool(prof.get("severe_orthostatic_hypotension"))
    ):
        alerts.append(
            _make_alert(
                "CONTRA_02",
                catalog,
                severity="block",
                blocks_exoskeleton=True,
                reason="Unstable cardiovascular/hemodynamic status (uncontrolled BP, acute DVT, or severe orthostatic hypotension).",
                source="clinical_rule",
            )
        )

    if (
        "CONTRA_03" in explicit_contras
        or bool(prof.get("unhealed_pressure_injury"))
        or bool(prof.get("skin_breakdown_at_cuff"))
    ):
        alerts.append(
            _make_alert(
                "CONTRA_03",
                catalog,
                severity="block",
                blocks_exoskeleton=True,
                reason="Unhealed pressure injury or skin breakdown at exoskeleton cuff/strap contact sites.",
                source="clinical_rule",
            )
        )

    if (
        "CONTRA_04" in explicit_contras
        or bool(prof.get("fixed_contracture"))
        or bool(prof.get("fixed_joint_contracture"))
    ):
        alerts.append(
            _make_alert(
                "CONTRA_04",
                catalog,
                severity="block",
                blocks_exoskeleton=True,
                reason="Fixed hip, knee, or ankle flexion contracture exceeding device mechanical ROM.",
                source="clinical_rule",
            )
        )

    sbp_rise = _to_float(prof.get("sbp_rise_mmhg") or assess.get("sbp_rise_mmhg"))
    sbp_limit = float(cl_cfg.get("autonomic_dysreflexia_sbp_rise_mmhg", 20.0))
    high_lesion = is_lesion_at_or_above_t6(prof.get("injury_level"))
    if (
        "CONTRA_05" in explicit_contras
        or bool(prof.get("uncontrolled_autonomic_dysreflexia"))
        or (high_lesion and sbp_rise is not None and sbp_rise >= sbp_limit)
    ):
        detail = (
            f"SCI level {prof.get('injury_level')} (>= T6) with systolic BP rise +{sbp_rise:.0f} mmHg (>= {sbp_limit:.0f} mmHg)."
            if (high_lesion and sbp_rise is not None and sbp_rise >= sbp_limit)
            else "Uncontrolled autonomic dysreflexia flagged on patient profile."
        )
        alerts.append(
            _make_alert(
                "CONTRA_05",
                catalog,
                severity="block",
                blocks_exoskeleton=True,
                reason=detail,
                source="clinical_rule",
            )
        )

    # --- 2. Clinical & Session Precaution Flags (FLAG_*) ---
    # FLAG_SPASTICITY: MAS >= 3.0
    mas_threshold = float(cl_cfg.get("spasticity_mas_min", 3.0))
    mas_candidates = [
        _to_float(assess.get(k))
        for k in ("mas_score", "mas_left", "mas_right", "mas_hip", "mas_knee", "mas_ankle")
    ]
    mas_vals = [v for v in mas_candidates if v is not None]
    if mas_vals and max(mas_vals) >= mas_threshold:
        alerts.append(
            _make_alert(
                "FLAG_SPASTICITY",
                catalog,
                severity="warning",
                blocks_exoskeleton=False,
                reason=f"High spasticity detected: max MAS = {max(mas_vals):.1f} (threshold >= {mas_threshold:.1f}).",
                source="clinical_rule",
            )
        )

    # FLAG_ASYMMETRY: > 15%
    asym_limit = float(cl_cfg.get("gait_asymmetry_max_pct", 15.0))
    asym_val = _to_float(
        gait.get("symmetry_index")
        or gait.get("stance_asymmetry_pct")
        or gait.get("step_length_asymmetry_pct")
    )
    if asym_val is None:
        st_l = _to_float(gait.get("stance_pct_l"))
        st_r = _to_float(gait.get("stance_pct_r"))
        if st_l and st_r and (st_l + st_r) > 0:
            asym_val = abs(st_l - st_r) / (0.5 * (st_l + st_r)) * 100.0
    if asym_val is not None and asym_val > asym_limit:
        alerts.append(
            _make_alert(
                "FLAG_ASYMMETRY",
                catalog,
                severity="warning",
                blocks_exoskeleton=False,
                reason=f"Gait asymmetry = {asym_val:.1f}% exceeds {asym_limit:.1f}% threshold.",
                source="clinical_rule",
            )
        )

    # FLAG_FATIGUE: cadence/speed drop > 15% OR RPE >= 17
    fatigue_limit = float(cl_cfg.get("session_fatigue_drop_max_pct", 15.0))
    rpe_limit = float(cl_cfg.get("session_rpe_max", 17.0))
    drop_candidates = [
        _to_float(gait.get(k))
        for k in ("fatigue_drop_pct", "cadence_drop_pct", "speed_drop_pct")
    ]
    drops = [v for v in drop_candidates if v is not None]
    rpe_val = _to_float(gait.get("rpe") if gait.get("rpe") is not None else assess.get("rpe"))

    fatigue_reasons = []
    if drops and max(drops) > fatigue_limit:
        fatigue_reasons.append(f"intra-session cadence/speed drop = {max(drops):.1f}% (> {fatigue_limit:.1f}%)")
    if rpe_val is not None and rpe_val >= rpe_limit:
        fatigue_reasons.append(f"RPE = {rpe_val:.0f} (>= {rpe_limit:.0f})")
    if fatigue_reasons:
        alerts.append(
            _make_alert(
                "FLAG_FATIGUE",
                catalog,
                severity="warning",
                blocks_exoskeleton=False,
                reason="Intra-session fatigue detected: " + "; ".join(fatigue_reasons) + ".",
                source="clinical_rule",
            )
        )

    # FLAG_PLATEAU: >= 3 consecutive sessions below 80% forecast lower bound
    plateau_min = int(cl_cfg.get("plateau_consecutive_sessions", 3))
    consec_below = int(gait.get("consecutive_below_ci") or 0)
    if forecast_history is not None:
        streak = 0
        max_streak = 0
        for pt in forecast_history:
            act = _to_float(pt.get("actual"))
            low = _to_float(pt.get("ci_lower_80"))
            if act is not None and low is not None and act < low:
                streak += 1
                max_streak = max(max_streak, streak)
            else:
                streak = 0
        consec_below = max(consec_below, max_streak)
    if consec_below >= plateau_min:
        alerts.append(
            _make_alert(
                "FLAG_PLATEAU",
                catalog,
                severity="warning",
                blocks_exoskeleton=False,
                reason=f"Walking progress fell below 80% forecast interval for {consec_below} consecutive sessions (>= {plateau_min}).",
                source="clinical_rule",
            )
        )

    # FLAG_ACTUATOR_THERMAL_CURRENT: temp > 65 C OR current > peak OR error_code != NONE
    if telemetry is not None:
        rows = [telemetry] if isinstance(telemetry, Mapping) else list(telemetry)
        temp_max_limit = float(hw_cfg.get("motor_temp_max_c", 65.0))
        curr_max_limit = float(hw_cfg.get("motor_current_peak_a", 12.0))
        safe_codes = {str(c).upper() for c in hw_cfg.get("safe_error_codes", ["NONE", ""])}

        temps = [_to_float(r.get("motor_temp_c")) for r in rows]
        currs = [_to_float(r.get("motor_current_a")) for r in rows]
        temps_clean = [v for v in temps if v is not None]
        currs_clean = [v for v in currs if v is not None]
        bad_codes = sorted(
            {
                str(r.get("error_code")).strip()
                for r in rows
                if r.get("error_code") is not None
                and str(r.get("error_code")).strip().upper() not in safe_codes
            }
        )

        hw_reasons = []
        if temps_clean and max(temps_clean) > temp_max_limit:
            hw_reasons.append(f"peak motor_temp_c = {max(temps_clean):.1f} C (> {temp_max_limit:.1f} C)")
        if currs_clean and max(currs_clean) > curr_max_limit:
            hw_reasons.append(f"peak motor_current_a = {max(currs_clean):.2f} A (> {curr_max_limit:.1f} A)")
        if bad_codes:
            hw_reasons.append(f"device error_code = {', '.join(bad_codes)}")

        if hw_reasons:
            alerts.append(
                _make_alert(
                    "FLAG_ACTUATOR_THERMAL_CURRENT",
                    catalog,
                    severity="critical",
                    blocks_exoskeleton=True,
                    reason="Hardware safety threshold exceeded: " + "; ".join(hw_reasons) + ".",
                    source="simulated_hw_limit",
                )
            )

    # --- 3. Clinician-Entered Crutch-Exo Screening Gate ---
    screening_states = resolve_screening_states(
        prof, assess, limits_path=limits_path
    )
    already_blocked = {a["id"] for a in alerts}
    for item, state in screening_states.items():
        if state != "contraindicated":
            continue
        legacy_id = _LEGACY_CONTRA_IDS.get(item)
        if legacy_id and legacy_id in already_blocked:
            continue
        if item == "blood_pressure_drop_on_standing" and "CONTRA_02" in already_blocked:
            continue
        alerts.append(
            {
                "id": f"CONTRA_SCREENING_{item.upper()}",
                "severity": "block",
                "blocks_exoskeleton": True,
                "title": f"Contraindicated: {SCREENING_ITEMS[item]}",
                "reason": f"Clinician marked {SCREENING_ITEMS[item]} as contraindicated.",
                "recommendation": "Block exoskeleton use; clinician review required.",
                "source": "clinical_rule",
                "requires_clinician_signoff": True,
            }
        )

    missing_items = [item for item, state in screening_states.items() if state == "unknown"]
    if missing_items:
        missing_labels = [SCREENING_ITEMS[item] for item in missing_items]
        alerts.append(
            {
                "id": "SCREENING_INCOMPLETE",
                "severity": "block",
                "blocks_exoskeleton": True,
                "title": "Screening incomplete, exo not cleared",
                "reason": (
                    "Screening incomplete, exo not cleared. Missing/unknown items: "
                    + ", ".join(missing_labels)
                    + "."
                ),
                "recommendation": "Complete clinician screening for all missing items before exoskeleton use.",
                "source": "clinical_rule",
                "missing_items": missing_items,
                "requires_clinician_signoff": True,
            }
        )

    return alerts


def evaluate_clearance(
    profile: Mapping[str, Any] | None = None,
    latest_assessment: Mapping[str, Any] | None = None,
    gait_metrics: Mapping[str, Any] | None = None,
    telemetry: Mapping[str, Any] | Iterable[Mapping[str, Any]] | None = None,
    forecast_history: Iterable[Mapping[str, Any]] | None = None,
    *,
    rules_path: Path = DEFAULT_RULES_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """Evaluate alerts, clinician screening completeness, and gait/telemetry presence."""
    alerts = check_patient(
        profile=profile,
        latest_assessment=latest_assessment,
        gait_metrics=gait_metrics,
        telemetry=telemetry,
        forecast_history=forecast_history,
        rules_path=rules_path,
        limits_path=limits_path,
    )
    screening = resolve_screening_states(profile, latest_assessment, limits_path=limits_path)
    missing_items = [item for item, state in screening.items() if state == "unknown"]
    contraindicated_items = [item for item, state in screening.items() if state == "contraindicated"]

    non_screening_blocks = [
        a for a in alerts if a.get("blocks_exoskeleton") and a.get("id") != "SCREENING_INCOMPLETE"
    ]
    if non_screening_blocks:
        clearance = {"level": "hold", "label": "CLINICAL HOLD · EXO BLOCKED"}
    elif missing_items:
        clearance = {"level": "screening_incomplete", "label": "Screening incomplete, exo not cleared"}
    elif alerts or is_lesion_at_or_above_t6((profile or {}).get("injury_level")):
        clearance = {"level": "caution", "label": "PROCEED WITH PRECAUTIONS"}
    else:
        clearance = {"level": "clear", "label": "CLEAR FOR EXOSKELETON"}

    telem_rows = (
        [telemetry] if isinstance(telemetry, Mapping) else list(telemetry or [])
    ) if telemetry is not None else []
    return {
        "clearance": clearance,
        "screening": screening,
        "missing_screening_items": missing_items,
        "contraindicated_screening_items": contraindicated_items,
        "gait_status": "recorded" if gait_metrics else "not recorded",
        "telemetry_status": "recorded" if telem_rows else "not recorded",
        "alerts": alerts,
    }


def filter_safe_plans(
    candidate_plans: Iterable[Mapping[str, Any]],
    alerts: Iterable[Mapping[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """
    Safety Filter (AI 4 -> AI 2): separate candidate therapy plans into
    `allowed_plans` and `blocked_plans` based on active blocking alerts.
    """
    blocking = [a for a in alerts if a.get("blocks_exoskeleton")]
    allowed: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []

    for plan in candidate_plans:
        p = dict(plan)
        uses_exo = bool(p.get("uses_exoskeleton", True))
        if uses_exo and blocking:
            p["blocked_by"] = [a["id"] for a in blocking]
            blocked.append(p)
        else:
            allowed.append(p)

    return {"allowed_plans": allowed, "blocked_plans": blocked}


if __name__ == "__main__":
    # Quick CLI smoke demo on a real EXOSTIM SCI patient + fault-injected simulated telemetry
    db_path = PROJECT_ROOT / "data" / "exo_digital_twin.db"
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    prof = dict(con.execute("SELECT * FROM v_sci_patients WHERE patient_id = 'EXOSTIM_S04'").fetchone())
    assess = dict(
        con.execute(
            "SELECT * FROM v_sci_assessments WHERE patient_id = 'EXOSTIM_S04' AND assessment_stage = 'baseline'"
        ).fetchone()
    )
    telem = [
        dict(r)
        for r in con.execute(
            "SELECT * FROM exoskeleton_telemetry WHERE error_code != 'NONE' LIMIT 5"
        ).fetchall()
    ]
    con.close()

    demo_alerts = check_patient(prof, assess, telemetry=telem)
    print(f"Checked real SCI patient {prof['patient_id']} (level={prof['injury_level']}, AIS={prof['ais_grade']}):")
    for a in demo_alerts:
        print(f"  [{a['severity'].upper()}] {a['id']} ({a['source']}): {a['reason']}")
