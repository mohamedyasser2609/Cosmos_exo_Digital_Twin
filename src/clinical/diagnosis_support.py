"""
M1-3 · Clinical Gait Anomaly & Physiotherapy Diagnosis-Support Mapper (AI 4).

Maps biomechanical gait anomalies (from Omar's AI 1 or frozen M6-1 schemas) and
patient SCI assessment indicators to:
  1. Likely clinical physiotherapy hypotheses (never autonomous medical diagnoses)
  2. Safe physiotherapy review & exoskeleton adjustment considerations
  3. Top 2–3 DB-verified 2016–2026 Q1/Q2 SCI research passages via M1-2 BM25 RAG

Schema-agnostic by design: accepts plain dicts, dataclasses, or Pydantic v1/v2
models (.model_dump() / .dict()) so it integrates seamlessly with M6-1 schemas
and Omar's M3-1 gait feature extractor with zero rework.
"""

from __future__ import annotations

import dataclasses
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Mapping

from src.clinical.safety_rules import (
    DEFAULT_LIMITS_PATH,
    DEFAULT_RULES_PATH,
    PROJECT_ROOT,
    check_patient,
    is_lesion_at_or_above_t6,
    load_limits,
)
from src.rag.retriever import search as rag_search

DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"

CLINICAL_SUPPORT_DISCLAIMER = (
    "Clinical decision support only — not an autonomous medical diagnosis. "
    "All hypotheses and therapy adjustments require licensed physiotherapist evaluation and sign-off."
)


def to_mapping(obj: Any) -> dict[str, Any]:
    """Convert a dict, dataclass, or Pydantic model into a plain dictionary."""
    if obj is None:
        return {}
    if isinstance(obj, Mapping):
        return dict(obj)
    if hasattr(obj, "model_dump") and callable(obj.model_dump):
        return dict(obj.model_dump())
    if hasattr(obj, "dict") and callable(obj.dict):
        return dict(obj.dict())
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    raise TypeError(f"Unsupported input object type for clinical mapper: {type(obj)!r}")


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _first_float(data: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        if key in data:
            v = _to_float(data.get(key))
            if v is not None:
                return v
    return None


def _min_bilateral_float(
    data: Mapping[str, Any],
    primary_keys: tuple[str, ...],
    left_keys: tuple[str, ...],
    right_keys: tuple[str, ...],
) -> tuple[float | None, str]:
    """Return (min_angle, affected_side_label) across combined or L/R joint ROM fields."""
    l_val = _first_float(data, *left_keys)
    r_val = _first_float(data, *right_keys)
    if l_val is not None and r_val is not None:
        if l_val < r_val - 2.0:
            return l_val, "left"
        if r_val < l_val - 2.0:
            return r_val, "right"
        return min(l_val, r_val), "bilateral"
    if l_val is not None:
        return l_val, "left"
    if r_val is not None:
        return r_val, "right"
    comb = _first_float(data, *primary_keys)
    return comb, "bilateral"


def _format_evidence(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compact, citation-verified evidence cards ready for UI & AI 5 Copilot."""
    cards: list[dict[str, Any]] = []
    for h in hits:
        cards.append(
            {
                "doi": h["doi"],
                "pmid": h.get("pmid", ""),
                "pmcid": h.get("pmcid", ""),
                "title": h["title"],
                "journal": h.get("journal", ""),
                "year": h["year"],
                "journal_quartile": h["journal_quartile"],
                "evidence_level": h.get("evidence_level", ""),
                "section": h.get("section", "Abstract"),
                "source_type": h.get("source_type", "abstract"),
                "citation_label": h["citation_label"],
                "provenance": "published_aggregate",
                "snippet": h["text"][:360].strip() + ("..." if len(h["text"]) > 360 else ""),
            }
        )
    return cards


def analyze_clinical_patterns(
    profile: Any,
    assessment: Any = None,
    gait_metrics: Any = None,
    session_metrics: Any = None,
    telemetry_summary: Any = None,
    *,
    k_papers: int = 3,
    limits_path: Path = DEFAULT_LIMITS_PATH,
    rules_path: Path = DEFAULT_RULES_PATH,
) -> dict[str, Any]:
    """
    Evaluate a single SCI patient's gait & clinical indicators and return
    evidence-backed physiotherapy hypotheses + safety status.
    """
    prof = to_mapping(profile)
    assess = to_mapping(assessment)
    gait = to_mapping(gait_metrics)
    sess = to_mapping(session_metrics)
    telem = (
        [to_mapping(row) for row in telemetry_summary]
        if isinstance(telemetry_summary, (list, tuple))
        else to_mapping(telemetry_summary)
    )

    patient_id = str(prof.get("patient_id") or assess.get("patient_id") or gait.get("patient_id") or "").strip()
    condition = str(prof.get("condition") or "sci").strip().lower()
    rag_condition = "sci" if condition in ("sci", "spinal_cord_injury", "") else condition

    limits = load_limits(limits_path)
    clin_lim = limits.get("clinical_thresholds", {})

    asym_max = float(clin_lim.get("gait_asymmetry_max_pct", 15.0))
    mas_min = float(clin_lim.get("spasticity_mas_min", 3.0))
    fatigue_max = float(clin_lim.get("session_fatigue_drop_max_pct", 15.0))
    rpe_max = float(clin_lim.get("session_rpe_max", 17.0))
    knee_rom_min = float(clin_lim.get("knee_rom_min_deg", 40.0))
    hip_rom_min = float(clin_lim.get("hip_rom_min_deg", 25.0))
    clearance_min = float(clin_lim.get("toe_clearance_min_cm", 1.5))
    stance_high_max = float(clin_lim.get("stance_pct_high_max", 68.0))
    cadence_low_min = float(clin_lim.get("cadence_low_steps_min", 45.0))

    # Merge session RPE/fatigue into assessment/gait views for safety_rules compatibility
    merged_assess = dict(sess)
    merged_assess.update(assess)
    if "rpe" not in merged_assess and "rpe_0_20" in merged_assess:
        merged_assess["rpe"] = merged_assess["rpe_0_20"]

    merged_gait = dict(sess)
    merged_gait.update(gait)

    # 1. Run deterministic M1-1 safety engine first so hard contraindications always surface
    safety_alerts = check_patient(
        prof,
        latest_assessment=merged_assess,
        gait_metrics=merged_gait,
        telemetry=telemetry_summary if telemetry_summary is not None else (telem or None),
        rules_path=rules_path,
        limits_path=limits_path,
    )
    is_safe_for_exo = not any(bool(a.get("blocks_exoskeleton")) for a in safety_alerts)

    findings: list[dict[str, Any]] = []
    used_secondary_dois: set[str] = set()

    def add_finding(
        *,
        pattern_id: str,
        title: str,
        severity: str,
        observed_metric: str,
        observed_value: float | str,
        threshold_reference: str,
        clinical_hypotheses: list[str],
        physiotherapy_focus_options: list[str],
        rag_query: str,
    ) -> None:
        raw_hits = (
            rag_search(
                rag_query,
                k=k_papers + 2,
                condition=rag_condition,
                require_doi=True,
                max_per_paper=1,
            )
            if k_papers > 0
            else []
        )
        # Preserve each finding's primary evidence link (hit[0]); deduplicate secondary DOIs across findings
        selected_hits: list[dict[str, Any]] = []
        if raw_hits:
            selected_hits.append(raw_hits[0])
            primary_doi = (raw_hits[0].get("doi") or "").strip().lower()
            if primary_doi:
                used_secondary_dois.add(primary_doi)
            for h in raw_hits[1:]:
                if len(selected_hits) >= k_papers:
                    break
                nd = (h.get("doi") or "").strip().lower()
                if nd and nd in used_secondary_dois:
                    continue
                if nd:
                    used_secondary_dois.add(nd)
                selected_hits.append(h)
            # Backfill if deduplication left fewer than k_papers
            if len(selected_hits) < k_papers:
                seen_local = {(h.get("doi") or "").strip().lower() for h in selected_hits}
                for h in raw_hits[1:]:
                    if len(selected_hits) >= k_papers:
                        break
                    nd = (h.get("doi") or "").strip().lower()
                    if nd not in seen_local:
                        seen_local.add(nd)
                        selected_hits.append(h)
        findings.append(
            {
                "pattern_id": pattern_id,
                "title": title,
                "severity": severity,
                "observed_metric": observed_metric,
                "observed_value": observed_value,
                "threshold_reference": threshold_reference,
                "clinical_hypotheses": clinical_hypotheses,
                "physiotherapy_focus_options": physiotherapy_focus_options,
                "supporting_evidence": _format_evidence(selected_hits),
                "provenance": "clinical_rule_plus_q1_q2_rag",
                "decision_support_only": True,
                "requires_clinician_signoff": True,
            }
        )

    # Pattern 1: Left/Right Gait Asymmetry (> 15%)
    asym_val = _first_float(gait, "symmetry_index", "symmetry_index_pct", "gait_asymmetry_pct")
    if asym_val is not None and asym_val > asym_max:
        stance_l = _first_float(gait, "stance_pct_l", "left_stance_pct")
        stance_r = _first_float(gait, "stance_pct_r", "right_stance_pct")
        side_hint = ""
        if stance_l is not None and stance_r is not None and abs(stance_l - stance_r) >= 3.0:
            unloaded_side = "left" if stance_l < stance_r else "right"
            side_hint = f" (reduced stance loading on {unloaded_side} limb: L={stance_l:.1f}% vs R={stance_r:.1f}%)"
        add_finding(
            pattern_id="PATTERN_GAIT_ASYMMETRY",
            title="Significant Left/Right Gait Step or Stance Asymmetry",
            severity="moderate" if asym_val <= 25.0 else "high",
            observed_metric="symmetry_index_pct",
            observed_value=round(asym_val, 2),
            threshold_reference=f"> {asym_max:.1f}% asymmetry{side_hint}",
            clinical_hypotheses=[
                "Unilateral lower-extremity motor drive discrepancy (asymmetric LEMS hip/knee extensor strength).",
                "Compensatory pelvic hike, lateral trunk lean, or unequal upper-limb crutch/walker offloading.",
                "Imbalanced left-versus-right exoskeleton swing assistance gain or cuff alignment.",
            ],
            physiotherapy_focus_options=[
                "Re-check bilateral LEMS key muscles and single-limb stance weight-acceptance tolerance.",
                "Audit exoskeleton left/right swing-assist symmetry, pelvic width fit, and thigh/shank strap alignment.",
                "Incorporate visual/tactile midline weight-shifting drills before progressing overground speed.",
            ],
            rag_query="gait symmetry step asymmetry weight bearing exoskeleton spinal cord injury rehabilitation",
        )

    # Pattern 2: Elevated Spasticity / Hypertonia Interference (MAS >= 3.0)
    mas_val = _first_float(assess, "mas_score", "modified_ashworth_score")
    if mas_val is None:
        mas_val = _first_float(sess, "mas_score")
    if mas_val is not None and mas_val >= mas_min:
        add_finding(
            pattern_id="PATTERN_SPASTICITY_TONE_INTERFERENCE",
            title="Elevated Lower-Limb Spasticity Interfering With Robotic Stepping",
            severity="high",
            observed_metric="mas_score",
            observed_value=round(mas_val, 2),
            threshold_reference=f"MAS >= {mas_min:.1f}",
            clinical_hypotheses=[
                "Velocity-dependent stretch-reflex hyperexcitability (plantarflexor, quadriceps, or hip adductor hypertonia) resisting exoskeleton trajectory tracking.",
                "Noxious afferent trigger (strap pressure, bladder distension, or fatigue) amplifying spinal reflex tone.",
            ],
            physiotherapy_focus_options=[
                "Perform pre-gait prolonged muscle stretching and slow rhythmic weight-bearing tone inhibition.",
                "Lower exoskeleton stepping cadence / peak joint angular velocity and tighten resistance-torque safety cutoffs.",
                "Inspect skin contact points under cuffs for localized noxious pressure triggers.",
            ],
            rag_query="spasticity Modified Ashworth Scale muscle tone robotic exoskeleton gait spinal cord injury",
        )

    # Pattern 3: Reduced Swing Knee Flexion / Low Toe Clearance (< 40 deg or < 1.5 cm)
    knee_rom, knee_side = _min_bilateral_float(
        gait,
        ("knee_rom_deg", "anatomical_knee_rom_deg", "robot_knee_rom_deg"),
        ("knee_rom_l_deg", "anatomical_knee_rom_l_deg", "robot_knee_rom_l_deg"),
        ("knee_rom_r_deg", "anatomical_knee_rom_r_deg", "robot_knee_rom_r_deg"),
    )
    toe_clear = _first_float(gait, "toe_clearance_cm", "min_toe_clearance_cm")
    if (knee_rom is not None and knee_rom < knee_rom_min) or (
        toe_clear is not None and toe_clear < clearance_min
    ):
        obs_metric = "knee_rom_deg" if (knee_rom is not None and knee_rom < knee_rom_min) else "toe_clearance_cm"
        obs_val = round(knee_rom, 2) if obs_metric == "knee_rom_deg" else round(float(toe_clear), 2)
        thresh_str = (
            f"{knee_side} knee ROM < {knee_rom_min:.1f} deg"
            if obs_metric == "knee_rom_deg"
            else f"toe clearance < {clearance_min:.1f} cm"
        )
        add_finding(
            pattern_id="PATTERN_REDUCED_KNEE_ROM_CLEARANCE",
            title="Reduced Swing-Phase Knee Flexion / Foot-Clearance Margin",
            severity="moderate",
            observed_metric=obs_metric,
            observed_value=obs_val,
            threshold_reference=thresh_str,
            clinical_hypotheses=[
                "Stiff-knee gait pattern or rectus femoris / hamstring co-contraction limiting pre-swing knee flexion.",
                "Insufficient swing-phase knee flexion assist or weak ankle dorsiflexion clearance causing toe-drag risk.",
            ],
            physiotherapy_focus_options=[
                "Verify ankle AFO / dorsiflexion elastic strap tension to protect swing-foot floor clearance.",
                "Review exoskeleton swing-phase knee flexion target angle and pre-swing weight unload timing.",
                "Screen quadriceps extensor tone during rapid knee flexion (Duncan-Ely check).",
            ],
            rag_query="knee flexion range of motion foot clearance swing phase exoskeleton spinal cord injury gait",
        )

    # Pattern 4: Reduced Sagittal Hip Excursion (< 25 deg)
    hip_rom, hip_side = _min_bilateral_float(
        gait,
        ("hip_rom_deg", "anatomical_hip_rom_deg", "robot_hip_rom_deg"),
        ("hip_rom_l_deg", "anatomical_hip_rom_l_deg", "robot_hip_rom_l_deg"),
        ("hip_rom_r_deg", "anatomical_hip_rom_r_deg", "robot_hip_rom_r_deg"),
    )
    if hip_rom is not None and hip_rom < hip_rom_min:
        add_finding(
            pattern_id="PATTERN_REDUCED_HIP_ROM_PROPULSION",
            title="Restricted Sagittal Hip Excursion & Terminal-Stance Extension",
            severity="moderate",
            observed_metric="hip_rom_deg",
            observed_value=round(hip_rom, 2),
            threshold_reference=f"{hip_side} hip ROM < {hip_rom_min:.1f} deg",
            clinical_hypotheses=[
                "Weak hip flexor initiation or iliopsoas tightness limiting terminal-stance hip extension.",
                "Excessive forward trunk lean over walker/crutches reducing effective pelvifemoral hip extension.",
            ],
            physiotherapy_focus_options=[
                "Check passive hip extension mobility (Thomas test) prior to exoskeleton strapping.",
                "Prioritize upright pelvic alignment and terminal-stance weight shift before lengthening step stride.",
            ],
            rag_query="hip range of motion hip extension step length overground exoskeleton spinal cord injury",
        )

    # Pattern 5: Intra-Session Neuromuscular Fatigue / Endurance Decay (> 15% drop or RPE >= 17)
    fatigue_drop = _first_float(
        gait,
        "fatigue_drop_pct",
        "cadence_drop_pct",
        "speed_drop_pct",
    )
    if fatigue_drop is None:
        fatigue_drop = _first_float(sess, "fatigue_drop_pct", "speed_drop_pct")
    rpe_val = _first_float(sess, "rpe_0_20", "borg_rpe")
    if (fatigue_drop is not None and fatigue_drop > fatigue_max) or (
        rpe_val is not None and rpe_val >= rpe_max
    ):
        obs_metric = "fatigue_drop_pct" if (fatigue_drop is not None and fatigue_drop > fatigue_max) else "rpe_0_20"
        obs_val = round(fatigue_drop, 2) if obs_metric == "fatigue_drop_pct" else round(float(rpe_val), 1)
        add_finding(
            pattern_id="PATTERN_NEUROMUSCULAR_FATIGUE_DECAY",
            title="Intra-Session Neuromuscular Fatigue / Late-Bout Stepping Decay",
            severity="moderate",
            observed_metric=obs_metric,
            observed_value=obs_val,
            threshold_reference=f"drop > {fatigue_max:.1f}% or Borg RPE >= {rpe_max:.0f}/20",
            clinical_hypotheses=[
                "Progressive motor-unit fatigue in partially innervated lower-limb muscles and upper-limb weight-bearing stabilizers.",
                "Cardiorespiratory endurance ceiling reached under continuous exoskeleton stepping load.",
            ],
            physiotherapy_focus_options=[
                "Transition from continuous walking to interval FITT dosing (e.g., 3 x 8-minute bouts with seated recovery breaks).",
                "Modestly increase late-session exoskeleton motor assistance rather than allowing compensatory posture breakdown.",
            ],
            rag_query="fatigue walking endurance 6MWT session dosage rest intervals exoskeleton spinal cord injury",
        )

    # Pattern 6: Guarded Prolonged Stance / Very Low Stepping Cadence
    stance_l = _first_float(gait, "stance_pct_l", "left_stance_pct")
    stance_r = _first_float(gait, "stance_pct_r", "right_stance_pct")
    max_stance = max([v for v in (stance_l, stance_r) if v is not None], default=None)
    cadence = _first_float(gait, "cadence_steps_min", "cadence")
    if (max_stance is not None and max_stance > stance_high_max) or (
        cadence is not None and 0.0 < cadence < cadence_low_min
    ):
        obs_metric = (
            "max_stance_pct"
            if (max_stance is not None and max_stance > stance_high_max)
            else "cadence_steps_min"
        )
        obs_val = round(max_stance, 2) if obs_metric == "max_stance_pct" else round(float(cadence), 2)
        add_finding(
            pattern_id="PATTERN_GUARDED_STANCE_LOW_CADENCE",
            title="Prolonged Double-Support Stance / Cautious Weight-Transfer Pattern",
            severity="low",
            observed_metric=obs_metric,
            observed_value=obs_val,
            threshold_reference=f"stance > {stance_high_max:.1f}% or cadence < {cadence_low_min:.1f} steps/min",
            clinical_hypotheses=[
                "Guarded lateral/anterior weight shift onto the leading foot needed to trigger exoskeleton step initiation.",
                "Reduced trunk/pelvic postural confidence or high upper-extremity walker dependency (low WISCI-II level).",
            ],
            physiotherapy_focus_options=[
                "Practice rhythmic lateral-anterior pelvic weight-shift targets inside parallel bars or frame walker.",
                "Match walking aid stability (WISCI-II progression) before increasing target stepping cadence.",
            ],
            rag_query="cadence stance phase weight shifting balance crutches WISCI exoskeleton spinal cord injury",
        )

    # Pattern 7: High-Level SCI (<= T6) Autonomic & Orthostatic Vigilance Note
    injury_level = str(prof.get("injury_level") or "").strip()
    if is_lesion_at_or_above_t6(injury_level):
        add_finding(
            pattern_id="PATTERN_HIGH_SCI_AUTONOMIC_VIGILANCE",
            title=f"High-Level SCI ({injury_level}) Upright Autonomic & Orthostatic Monitoring",
            severity="advisory",
            observed_metric="injury_level",
            observed_value=injury_level,
            threshold_reference="Lesion at or above T6 (C1-C8, T1-T6 / D1-D6)",
            clinical_hypotheses=[
                "Impaired supraspinal sympathetic splanchnic vascular regulation predisposing to orthostatic hypotension upon standing or autonomic dysreflexia from noxious stimuli below lesion.",
            ],
            physiotherapy_focus_options=[
                "Record seated baseline blood pressure and re-check after upright standing before stepping.",
                "Pause immediately and sit patient upright if SBP rises >= 20 mmHg, pounding headache, flushing, or dizziness develops.",
            ],
            rag_query="autonomic dysreflexia orthostatic hypotension blood pressure standing exoskeleton spinal cord injury",
        )

    # Targeted RAG findings for crutch-exoskeleton screening precautions & live hardware/gait flags
    alert_ids_present = {str(a.get("id") or "") for a in safety_alerts}
    screening_map = prof.get("screening") if isinstance(prof.get("screening"), Mapping) else {}
    screening_alert = next((a for a in safety_alerts if a.get("id") == "SCREENING_INCOMPLETE"), None)
    missing_screen_items = list(screening_alert.get("missing_items") or []) if screening_alert else []
    contra_alerts = [a for a in safety_alerts if str(a.get("id") or "").startswith("CONTRA_")]
    flagged_screen_items = [
        k for k, v in screening_map.items()
        if str(v or "").strip().lower() in ("blocked", "precaution", "caution", "positive", "present")
    ]
    if contra_alerts or flagged_screen_items or missing_screen_items:
        screen_terms: list[str] = ["crutch", "overground", "exoskeleton", "spinal cord injury", "safety"]
        joined_flags = " ".join([*(a.get("id", "") + " " + a.get("reason", "") for a in contra_alerts), *flagged_screen_items, *missing_screen_items]).lower()
        if any(t in joined_flags for t in ("bone", "fracture", "osteop", "bmd", "contra_02")):
            screen_terms.append("bmd osteoporosis fracture")
        if any(t in joined_flags for t in ("dvt", "thromb", "contra_03")):
            screen_terms.append("dvt venous thromboembolism")
        if any(t in joined_flags for t in ("skin", "pressure", "ulcer", "cuff", "contra_01")):
            screen_terms.append("pressure ulcer skin integrity cuff")
        if any(t in joined_flags for t in ("orthostatic", "bp", "hypotension", "contra_05")):
            screen_terms.append("oh orthostatic hypotension")
        if any(t in joined_flags for t in ("shoulder", "wrist", "upper", "crutch")):
            screen_terms.append("forearm crutches upper extremity shoulder wrist pain")
        add_finding(
            pattern_id="PATTERN_CRUTCH_EXO_SCREENING_PRECAUTIONS",
            title="Crutch-Exoskeleton Pre-Session Medical Screening & Contraindication Review",
            severity="high" if contra_alerts else "advisory",
            observed_metric="screening_status",
            observed_value=(
                ", ".join(a["id"] for a in contra_alerts)
                if contra_alerts
                else (f"{len(missing_screen_items)} screening items missing" if missing_screen_items else ", ".join(flagged_screen_items))
            ),
            threshold_reference="10-item fail-closed crutch-exoskeleton screening checklist",
            clinical_hypotheses=[
                "Incomplete or positive medical screening flags require physiotherapist verification of bone density, DVT, skin integrity, orthostatic tolerance, and upper-extremity crutch capacity before upright exoskeleton loading.",
            ],
            physiotherapy_focus_options=[
                "Complete and document all 10 crutch-exoskeleton screening items prior to strapping or standing.",
                "Use non-exoskeleton seated conditioning until any active medical contraindication is medically cleared.",
            ],
            rag_query=" ".join(screen_terms),
        )

    if "FLAG_ACTUATOR_THERMAL_CURRENT" in alert_ids_present:
        add_finding(
            pattern_id="PATTERN_ACTUATOR_THERMAL_OVERCURRENT_HOLD",
            title="Exoskeleton Actuator Thermal / Overcurrent Protective Hold",
            severity="high",
            observed_metric="actuator_fault",
            observed_value="FLAG_ACTUATOR_THERMAL_CURRENT",
            threshold_reference="Motor temp > 65 C or current > 12 A (simulated prototype limit)",
            clinical_hypotheses=[
                "Elevated actuator temperature or motor current may reflect sustained mechanical resistance (e.g., spastic tone, cuff misalignment) or drive overheating.",
            ],
            physiotherapy_focus_options=[
                "Pause stepping immediately, support patient safely to seated rest, and allow actuators to cool before inspection.",
                "Inspect mechanical alignment, strap tension, and patient lower-limb tone before resuming.",
            ],
            rag_query="powered exoskeleton safety adverse events actuator torque monitoring spinal cord injury",
        )

    all_dois = sorted(
        {
            ev["doi"]
            for f in findings
            for ev in f["supporting_evidence"]
            if ev.get("doi")
        }
    )

    return {
        "patient_id": patient_id,
        "condition": rag_condition,
        "is_safe_for_exoskeleton": is_safe_for_exo,
        "safety_alerts": safety_alerts,
        "findings_count": len(findings),
        "findings": findings,
        "cited_dois": all_dois,
        "provenance": "clinical_rule_plus_q1_q2_rag",
        "decision_support_only": True,
        "requires_clinician_signoff": True,
        "disclaimer": CLINICAL_SUPPORT_DISCLAIMER,
    }


def diagnose_patient_from_db(
    patient_id: str,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    assessment_stage: str | None = None,
    gait_metrics: Any = None,
    session_metrics: Any = None,
    telemetry_summary: Any = None,
    k_papers: int = 3,
) -> dict[str, Any]:
    """
    Strictly single-patient clinical diagnosis-support query against exo_digital_twin.db.
    Never reads or aggregates data from any other patient_id.
    """
    pid = (patient_id or "").strip()
    if not pid or "%" in pid or "*" in pid:
        raise ValueError("diagnose_patient_from_db requires a single exact non-empty patient_id.")

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    prof_row = cur.execute(
        "SELECT * FROM patient_profiles WHERE patient_id = ?",
        (pid,),
    ).fetchone()
    if prof_row is None:
        con.close()
        raise KeyError(f"Patient {pid!r} not found in {db_path}")

    if assessment_stage:
        assess_row = cur.execute(
            "SELECT * FROM clinical_assessments WHERE patient_id = ? AND assessment_stage = ? ORDER BY session_number DESC LIMIT 1",
            (pid, assessment_stage.strip().lower()),
        ).fetchone()
    else:
        assess_row = cur.execute(
            "SELECT * FROM clinical_assessments WHERE patient_id = ? ORDER BY session_number DESC LIMIT 1",
            (pid,),
        ).fetchone()

    sess_row = cur.execute(
        "SELECT * FROM rehabilitation_sessions WHERE patient_id = ? ORDER BY session_number DESC LIMIT 1",
        (pid,),
    ).fetchone()

    gait_row = None
    if gait_metrics is None:
        gait_row = cur.execute(
            "SELECT * FROM gait_measurements WHERE patient_id = ? ORDER BY rowid DESC LIMIT 1",
            (pid,),
        ).fetchone()

    con.close()

    return analyze_clinical_patterns(
        dict(prof_row),
        assessment=dict(assess_row) if assess_row is not None else None,
        gait_metrics=gait_metrics if gait_metrics is not None else (dict(gait_row) if gait_row is not None else None),
        session_metrics=session_metrics if session_metrics is not None else (dict(sess_row) if sess_row is not None else None),
        telemetry_summary=telemetry_summary,
        k_papers=k_papers,
    )


if __name__ == "__main__":
    target_pid = sys.argv[1] if len(sys.argv) > 1 else "EXOSTIM_S15"
    target_stage = sys.argv[2] if len(sys.argv) > 2 else "interim"
    report = diagnose_patient_from_db(target_pid, assessment_stage=target_stage, k_papers=2)
    print(json.dumps(report, indent=2, ensure_ascii=False))
