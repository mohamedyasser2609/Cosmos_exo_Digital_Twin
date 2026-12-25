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
from src.ai.a2_preparation import A2DataPreparer, MEASUREMENT_RULES, PreparedPatientData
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
_ROOT_EXOSTIM_ARM_JSON = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "sci_active"
    / "sci_exostim_priors_by_arm.json"
)
_SNAPSHOT_EXOSTIM_ARM_JSON = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "processed"
    / "sci_active"
    / "sci_exostim_priors_by_arm.json"
)
DEFAULT_EXOSTIM_ARM_JSON = (
    _ROOT_EXOSTIM_ARM_JSON
    if _ROOT_EXOSTIM_ARM_JSON.is_file()
    else _SNAPSHOT_EXOSTIM_ARM_JSON
    if _SNAPSHOT_EXOSTIM_ARM_JSON.is_file()
    else _ROOT_EXOSTIM_ARM_JSON
)
_ROOT_SCI_EVIDENCE_CSV = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "sci_active"
    / "sci_evidence_table.csv"
)
_SNAPSHOT_SCI_EVIDENCE_CSV = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "processed"
    / "sci_active"
    / "sci_evidence_table.csv"
)
DEFAULT_SCI_EVIDENCE_CSV = (
    _ROOT_SCI_EVIDENCE_CSV
    if _ROOT_SCI_EVIDENCE_CSV.is_file()
    else _SNAPSHOT_SCI_EVIDENCE_CSV
    if _SNAPSHOT_SCI_EVIDENCE_CSV.is_file()
    else _ROOT_SCI_EVIDENCE_CSV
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

    arm_priors = {}
    arm_fields = {
        "lems": ("lems_fu", "points"),
        "walk_10m_speed_ms": ("speed_fu", "m/s"),
        "walk_6m_dist_m": ("m6_fu", "meters"),
        "wisci_ii": ("wisci_fu", "points"),
        "scim_iii": ("scim_fu", "points"),
    }
    for arm, summaries in exostim_arm_json.get("arms", {}).items():
        for outcome, (summary_key, unit) in arm_fields.items():
            summary = summaries.get(summary_key)
            if summary:
                arm_priors[f"{arm}|{outcome}"] = {
                    "mean_gain": summary["mean_change"],
                    "sd_gain": summary["sd_change"],
                    "n": summary["n"],
                    "source_dois": ["10.1186/s12984-025-01545-8"],
                    "provenance": "published_aggregate",
                    "unit": unit,
                    "arm": arm,
                    "timepoint": "followup",
                    "independent_prior_eligible": False,
                    "source_kind": "EXOSTIM cohort-derived aggregate; overlaps evaluation cohort",
                    "clinical_validity_claimed": False,
                }
    exostim_descriptive = _descriptive_exostim_by_ais_and_arm(
        db_path, workbook_path
    )
    # TUG is present in the source-status-filtered patient records but omitted
    # from the supplied arm-summary JSON. Combine the AIS-specific arm
    # summaries without changing their source-cohort provenance.
    if exostim_descriptive.get("available"):
        for arm in ("tscs", "sham"):
            subgroup_rows = [
                exostim_descriptive["subgroups"].get(f"ais_{ais}_{arm}", {})
                for ais in AIS_GRADES
            ]
            for transition, timepoint in (
                ("baseline_to_interim", "post"),
                ("baseline_to_followup", "followup"),
            ):
                parts = [
                    row.get("outcomes", {}).get("tug_sec", {}).get(transition, {})
                    for row in subgroup_rows
                ]
                parts = [part for part in parts if part.get("eligible_pairs_n", 0)]
                n = sum(int(part["eligible_pairs_n"]) for part in parts)
                if n < 2:
                    continue
                mu = sum(
                    int(part["eligible_pairs_n"]) * float(part["mean_change"])
                    for part in parts
                ) / n
                ss = sum(
                    max(int(part["eligible_pairs_n"]) - 1, 0)
                    * (float(part["sd_change"]) ** 2 if part.get("sd_change") is not None else 0.0)
                    + int(part["eligible_pairs_n"])
                    * (float(part["mean_change"]) - mu) ** 2
                    for part in parts
                )
                tug_summary = {
                    "mean_gain": round(mu, 4),
                    "sd_gain": round(math.sqrt(ss / (n - 1)), 4),
                    "n": n,
                    "source_dois": ["10.1186/s12984-025-01545-8"],
                    "provenance": "published_aggregate",
                    "unit": "seconds",
                    "arm": arm,
                    "timepoint": timepoint,
                    "independent_prior_eligible": False,
                    "source_kind": "source-status-filtered EXOSTIM patient-level TUG changes; overlapping cohort-derived descriptive statistic",
                    "clinical_validity_claimed": False,
                }
                arm_priors[
                    f"{arm}|tug_sec|post" if timepoint == "post" else f"{arm}|tug_sec"
                ] = tug_summary
    evidence_dois: dict[str, list[str]] = defaultdict(list)
    evidence_outcome_labels = {
        "lems": "LEMS", "walk_10m_speed_ms": "10MWT",
        "walk_6m_dist_m": "6MWT", "tug_sec": "TUG",
        "wisci_ii": "WISCI-II", "scim_iii": "SCIM-III",
    }
    if sci_evidence_csv_path.is_file():
        with sci_evidence_csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("condition", "").strip().lower() == "sci" and row.get("doi"):
                    measured_outcomes = (row.get("outcomes_measured") or "").lower()
                    for field, label in evidence_outcome_labels.items():
                        if label.lower() in measured_outcomes:
                            if row["doi"].strip().lower() not in {
                                "10.1186/s12984-023-01158-z",
                                "10.1186/s12984-023-01281-x",
                            }:
                                evidence_dois[field].append(row["doi"].strip())
    # Outcome tags and titles in the discovery CSV establish relevance only.
    # They do not establish a numeric estimate, SD, sample size, or DOI-level
    # evidence location. Never turn them into numerical priors.
    literature_discovery = {
        outcome: sorted(set(dois)) for outcome, dois in evidence_dois.items()
    }

    keyed_priors = _build_keyed_prior_slots(plans, hank_records)
    for slot in keyed_priors.values():
        item = arm_priors.get(f"tscs|{slot['outcome']}")
        if item is not None and slot["outcome"] not in {"wisci_ii", "mas_score"}:
            slot.update({
                "status": "cohort_aggregate_reference", "active_prior_eligible": False,
                "prior_mean": item["mean_gain"],
                "prior_variance": float(item["sd_gain"]) ** 2,
                "observation_noise_variance": None,
                "provenance": "published_aggregate",
                "blocker_reasons": ["same_cohort_aggregate_not_independent_prior", "observation_noise_not_reported"],
            })

    return {
        "schema_version": "1.0",
        "condition": "sci",
        "stroke_pooling_excluded": True,
        "simulated_data_excluded": True,
        "clinical_validity_claimed": False,
        "active_prior_count": len(arm_priors),
        "active_prior_count_semantics": "numeric cohort aggregate references retained; see forecast_model_prior_count for evidence-eligible forecast models",
        "forecast_model_prior_count": 0,
        "numeric_priors": arm_priors,
        "literature_outcome_discovery_dois": literature_discovery,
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
        "keyed_priors": keyed_priors,
        "exostim_descriptive_by_ais_and_arm": exostim_descriptive,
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


def load_prototype_forecast_evidence(
    priors_path: Path = DEFAULT_PRIORS_OUTPUT,
) -> dict[str, ReviewedModelEvidence]:
    """Return no model evidence unless independently justified parameters exist.

    The historical implementation filled prior and observation-noise fields
    with hand-selected constants and reused cohort SDs as noise. These are not
    justified by the evidence registry, so they must not enable forecasts.
    """
    return {}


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
