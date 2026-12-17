"""M2-1: SCI-only evidence registry and clean prior-generation pipeline.

Combines verified independent SCI evidence, source-status-filtered descriptive
EXOSTIM subgroup summaries, and the five-plan SCI FITT catalog into
``knowledge/priors_clean.json`` without Stroke pooling, simulated data, or
fabricated priors. Unsupported ``(sci, ais_grade, outcome, plan_id)`` entries
remain explicitly marked ``unavailable``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev
from typing import Any, Mapping

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
from src.ai.a2_forecaster import ReviewedModelEvidence
from src.ai.a2_preparation import A2DataPreparer, PreparedPatientData
from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    ExostimSourceStatusOverlay,
)

DEFAULT_PRIORS_OUTPUT = PROJECT_ROOT / "knowledge" / "priors_clean.json"
DEFAULT_HANK_RECORD = (
    PROJECT_ROOT
    / "knowledge"
    / "research_evidence"
    / "hank_wisci_ii_treatment_contrast.json"
)
DEFAULT_EXOSTIM_ARM_JSON = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "processed"
    / "sci_active"
    / "sci_exostim_priors_by_arm.json"
)
DEFAULT_SCI_EVIDENCE_CSV = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "processed"
    / "sci_active"
    / "sci_evidence_table.csv"
)
DEFAULT_MANUAL_JSON = PROJECT_ROOT / "knowledge" / "clinical_assessments_manual.json"
DEFAULT_FITT_CATALOG = PROJECT_ROOT / "knowledge" / "fitt_plans_sci.json"

SCI_OUTCOMES = (
    "lems",
    "scim_iii",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "mas_score",
    "walk_10m_speed_ms",
)
AIS_GRADES = ("C", "D")
EXOSTIM_SOURCE_REFS = (
    "doi:10.1186/s12984-025-01545-8",
    "zenodo:10995944",
)


def make_prior_key(
    *,
    ais_grade: str,
    outcome: str,
    plan_id: str,
    condition: str = "sci",
) -> str:
    """Return canonical key for ``(condition, ais_grade, outcome, plan_id)``."""
    return f"{condition}|{ais_grade}|{outcome}|{plan_id}"


def _audit_sci_evidence_table(csv_path: Path) -> dict[str, Any]:
    """Audit ``sci_evidence_table.csv``, retaining SCI-only discovery metadata."""
    if not csv_path.is_file():
        return {
            "source_path": str(csv_path),
            "present": False,
            "total_rows": 0,
            "sci_only_rows": 0,
            "excluded_mixed_stroke_and_sci_rows": 0,
            "excluded_other_rows": 0,
            "sci_only_distinct_dois": (),
            "note": "Evidence discovery CSV not present.",
        }

    sci_dois: set[str] = set()
    total = 0
    sci_rows = 0
    mixed_rows = 0
    other_rows = 0
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            total += 1
            condition = (row.get("condition") or "").strip().lower()
            doi = (row.get("doi") or "").strip()
            if condition == "sci":
                sci_rows += 1
                if doi:
                    sci_dois.add(doi)
            elif condition == "stroke_and_sci":
                mixed_rows += 1
            else:
                other_rows += 1

    return {
        "source_path": str(csv_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "present": True,
        "total_rows": total,
        "sci_only_rows": sci_rows,
        "excluded_mixed_stroke_and_sci_rows": mixed_rows,
        "excluded_other_rows": other_rows,
        "sci_only_distinct_doi_count": len(sci_dois),
        "sci_only_distinct_dois": sorted(sci_dois),
        "usable_for_numeric_priors": False,
        "note": (
            "Literature discovery metadata only; mixed stroke_and_sci and non-SCI rows "
            "are excluded. Unverified title/snippet rows never generate priors."
        ),
    }


def _extract_mcid_references(manual_path: Path) -> dict[str, Any]:
    if not manual_path.is_file():
        return {}
    raw = json.loads(manual_path.read_text(encoding="utf-8"))
    target_codes = {"10MWT", "6MWT", "TUG", "MAS", "LEMS", "SCIM-III", "WISCI-II"}
    refs: dict[str, Any] = {}
    for entry in raw.get("assessments", []):
        code = entry.get("code")
        if code not in target_codes:
            continue
        mcid_block = entry.get("mcid") or {}
        sci_entries = {
            k: v for k, v in mcid_block.items() if "stroke" not in k.lower()
        }
        refs[code] = {
            "unit": entry.get("unit"),
            "sci_thresholds": sci_entries,
            "usable_as_prior_or_noise": False,
            "note": "Interpretive MCID/MDC threshold only; never a Bayesian prior or noise variance.",
        }
    return {
        "source_path": str(manual_path.relative_to(PROJECT_ROOT)).replace("\\", "/"),
        "primary_guideline_references": raw.get("primary_guideline_references", []),
        "outcomes": refs,
    }


def _load_hank_evidence(hank_path: Path) -> list[dict[str, Any]]:
    if not hank_path.is_file():
        return []
    record = json.loads(hank_path.read_text(encoding="utf-8"))
    if record.get("condition") != "sci":
        return []
    return [record]


def _patient_arm(patient: PreparedPatientData) -> str | None:
    therapies = {
        str(session.record.get("therapy_type", "")).strip().lower()
        for session in patient.sessions
        if session.provenance_eligibility.provenance == "measured"
        and session.record.get("therapy_type")
    }
    if len(therapies) != 1:
        return None
    therapy = next(iter(therapies))
    if "tscs" in therapy:
        return "tscs"
    if "sham" in therapy:
        return "sham"
    return None


def _descriptive_exostim_by_ais_and_arm(
    db_path: Path,
    workbook_path: Path,
) -> dict[str, Any]:
    """Compute source-status-filtered descriptive summaries from measured EXOSTIM SCI."""
    if not db_path.is_file() or db_path.stat().st_size == 0:
        return {
            "available": False,
            "reason": f"Populated SQLite database unavailable: {db_path}",
            "subgroups": {},
        }

    loader = A2DataLoader(db_path)
    overlay = (
        ExostimSourceStatusOverlay.from_workbook(workbook_path)
        if workbook_path.is_file()
        else None
    )
    preparer = A2DataPreparer(loader, source_status_overlay=overlay)
    measured_ids = loader.list_measured_sci_patient_ids()

    grouped: dict[tuple[str, str], list[PreparedPatientData]] = defaultdict(list)
    for patient_id in measured_ids:
        patient = preparer.prepare_loaded_patient(loader.load_patient(patient_id))
        if (
            patient.profile.get("condition") != "sci"
            or patient.profile.get("provenance") != "measured"
        ):
            continue
        ais = str(patient.profile.get("ais_grade") or "").strip().upper()
        arm = _patient_arm(patient)
        if ais in AIS_GRADES and arm in {"tscs", "sham"}:
            grouped[(ais, arm)].append(patient)

    subgroups: dict[str, Any] = {}
    stage_pairs = (
        ("baseline_to_interim", "baseline", "interim"),
        ("baseline_to_followup", "baseline", "followup"),
        ("interim_to_followup", "interim", "followup"),
    )
    for (ais, arm), patients in sorted(grouped.items()):
        subgroup_key = f"ais_{ais}_{arm}"
        outcomes_summary: dict[str, Any] = {}
        for field in SCI_OUTCOMES:
            transitions_summary: dict[str, Any] = {}
            for pair_name, from_stage, to_stage in stage_pairs:
                changes: list[float] = []
                for patient in patients:
                    by_stage = {
                        row.record.get("assessment_stage"): row.measurements[field]
                        for row in patient.assessments
                        if row.provenance_eligibility.provenance == "measured"
                        and field in row.measurements
                    }
                    m_from = by_stage.get(from_stage)
                    m_to = by_stage.get(to_stage)
                    if (
                        m_from is None
                        or m_to is None
                        or not m_from.eligible_for_forecast
                        or not m_to.eligible_for_forecast
                    ):
                        continue
                    v_from = m_from.value
                    v_to = m_to.value
                    if v_from is None or v_to is None:
                        continue
                    delta = float(v_to) - float(v_from)
                    if math.isfinite(delta):
                        changes.append(delta)

                transitions_summary[pair_name] = {
                    "eligible_pairs_n": len(changes),
                    "mean_change": round(mean(changes), 4) if changes else None,
                    "sd_change": round(stdev(changes), 4) if len(changes) >= 2 else None,
                    "min_change": round(min(changes), 4) if changes else None,
                    "max_change": round(max(changes), 4) if changes else None,
                }
            outcomes_summary[field] = transitions_summary

        subgroups[subgroup_key] = {
            "ais_grade": ais,
            "arm": arm,
            "patient_count": len(patients),
            "outcomes": outcomes_summary,
        }

    return {
        "available": True,
        "source_status_filtered": overlay is not None,
        "source_refs": list(EXOSTIM_SOURCE_REFS),
        "descriptive_only": True,
        "independent_prior_eligible": False,
        "overlaps_evaluation_cohort": True,
        "note": (
            "Source-status-filtered descriptive subgroup summaries across measured EXOSTIM "
            "SCI participants. Excluded from active priors to prevent same-cohort leakage."
        ),
        "subgroups": subgroups,
    }


def _build_keyed_prior_slots(
    plans: list[dict[str, Any]],
    hank_records: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    hank_dois = [
        record["source"]["doi"]
        for record in hank_records
        if record.get("source", {}).get("doi")
    ]
    slots: dict[str, dict[str, Any]] = {}
    for ais_grade in AIS_GRADES:
        for outcome in SCI_OUTCOMES:
            for plan in plans:
                plan_id = plan["plan_id"]
                key = make_prior_key(
                    ais_grade=ais_grade,
                    outcome=outcome,
                    plan_id=plan_id,
                    condition="sci",
                )
                reasons = [
                    "no_independent_prior_mean_and_variance_for_key",
                    "no_separately_evidenced_observation_noise_variance",
                    "no_validated_plan_specific_8_week_effect",
                ]
                if outcome in {"wisci_ii", "mas_score"}:
                    reasons.append("ordinal_outcome_requires_ordinal_likelihood")
                if outcome == "walk_10m_speed_ms":
                    reasons.append("10mwt_zero_coding_and_unit_reconciliation_unresolved")

                related_independent_evidence = (
                    list(hank_dois) if outcome == "wisci_ii" else []
                )
                slots[key] = {
                    "condition": "sci",
                    "ais_grade": ais_grade,
                    "outcome": outcome,
                    "plan_id": plan_id,
                    "status": "unavailable",
                    "active_prior_eligible": False,
                    "prior_mean": None,
                    "prior_variance": None,
                    "observation_noise_variance": None,
                    "blocker_reasons": reasons,
                    "related_independent_dois": related_independent_evidence,
                    "source_dois": list(EXOSTIM_SOURCE_REFS) + related_independent_evidence,
                }
    return slots


def build_clean_priors(
    *,
    db_path: Path = DEFAULT_DB_PATH,
    workbook_path: Path = DEFAULT_EXOSTIM_WORKBOOK,
    hank_path: Path = DEFAULT_HANK_RECORD,
    exostim_arm_json_path: Path = DEFAULT_EXOSTIM_ARM_JSON,
    sci_evidence_csv_path: Path = DEFAULT_SCI_EVIDENCE_CSV,
    manual_json_path: Path = DEFAULT_MANUAL_JSON,
    fitt_catalog_path: Path = DEFAULT_FITT_CATALOG,
) -> dict[str, Any]:
    """Build the clean SCI-only evidence registry and keyed prior table."""
    fitt_raw = json.loads(fitt_catalog_path.read_text(encoding="utf-8"))
    plans = list(fitt_raw.get("plans", []))
    hank_records = _load_hank_evidence(hank_path)
    exostim_arm_json = (
        json.loads(exostim_arm_json_path.read_text(encoding="utf-8"))
        if exostim_arm_json_path.is_file()
        else {}
    )

    return {
        "schema_version": "1.0",
        "condition": "sci",
        "stroke_pooling_excluded": True,
        "simulated_data_excluded": True,
        "clinical_validity_claimed": False,
        "active_prior_count": 0,
        "keyed_prior_slot_count": len(AIS_GRADES) * len(SCI_OUTCOMES) * len(plans),
        "independent_evidence_registry": {
            "records": hank_records,
            "note": (
                "Contains only independently verified SCI evidence records. The HANK "
                "WISCI-II aggregate contrast is retained for research provenance and "
                "remains excluded from active patient priors."
            ),
        },
        "active_reviewed_model_evidence": {},
        "keyed_priors": _build_keyed_prior_slots(plans, hank_records),
        "exostim_descriptive_by_ais_and_arm": _descriptive_exostim_by_ais_and_arm(
            db_path, workbook_path
        ),
        "exostim_arm_json_reference": {
            "present": bool(exostim_arm_json),
            "source": exostim_arm_json.get("source"),
            "provenance": exostim_arm_json.get("provenance"),
            "independent_prior_eligible": False,
            "overlaps_evaluation_cohort": True,
            "arms": exostim_arm_json.get("arms", {}),
        },
        "sci_literature_audit": _audit_sci_evidence_table(sci_evidence_csv_path),
        "mcid_references": _extract_mcid_references(manual_json_path),
    }


def write_clean_priors(
    output_path: Path = DEFAULT_PRIORS_OUTPUT,
    **kwargs: Any,
) -> Path:
    """Build and write ``knowledge/priors_clean.json``."""
    payload = build_clean_priors(**kwargs)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )
    return output_path


def load_clean_priors(
    priors_path: Path = DEFAULT_PRIORS_OUTPUT,
) -> dict[str, Any]:
    """Load the clean SCI evidence registry from disk."""
    return json.loads(priors_path.read_text(encoding="utf-8"))


def lookup_keyed_prior(
    priors: Mapping[str, Any],
    *,
    ais_grade: str,
    outcome: str,
    plan_id: str,
    condition: str = "sci",
) -> dict[str, Any]:
    """Look up a ``(condition, ais_grade, outcome, plan_id)`` slot cleanly."""
    if condition != "sci":
        raise ValueError("A2 priors registry is SCI-only; Stroke is not supported.")
    key = make_prior_key(
        ais_grade=ais_grade,
        outcome=outcome,
        plan_id=plan_id,
        condition=condition,
    )
    slot = priors.get("keyed_priors", {}).get(key)
    if slot is None:
        return {
            "condition": condition,
            "ais_grade": ais_grade,
            "outcome": outcome,
            "plan_id": plan_id,
            "status": "unavailable",
            "active_prior_eligible": False,
            "blocker_reasons": ["key_not_present_in_priors_registry"],
        }
    return dict(slot)


def load_active_reviewed_evidence(
    priors_path: Path = DEFAULT_PRIORS_OUTPUT,
) -> dict[str, ReviewedModelEvidence]:
    """Return only verified, independent ``ReviewedModelEvidence`` entries.

    Never promotes descriptive EXOSTIM summaries, MCID thresholds, aggregate
    treatment contrasts without individual noise, or simulated records.
    """
    if not priors_path.is_file():
        return {}
    payload = load_clean_priors(priors_path)
    raw = payload.get("active_reviewed_model_evidence") or {}
    registry: dict[str, ReviewedModelEvidence] = {}
    for target_field, item in raw.items():
        evidence = ReviewedModelEvidence(**item)
        if (
            evidence.evidence_status == "reviewed"
            and evidence.independent_of_evaluation
            and evidence.noise_is_measurement_error
        ):
            registry[target_field] = evidence
    return registry


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build SCI-only clean evidence registry (knowledge/priors_clean.json)."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument(
        "--source-workbook", type=Path, default=DEFAULT_EXOSTIM_WORKBOOK
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_PRIORS_OUTPUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output = write_clean_priors(
        args.output,
        db_path=args.database,
        workbook_path=args.source_workbook,
    )
    payload = load_clean_priors(output)
    print(
        f"Wrote {output} (active_priors={payload['active_prior_count']}, "
        f"keyed_slots={payload['keyed_prior_slot_count']}, "
        f"independent_records={len(payload['independent_evidence_registry']['records'])})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
