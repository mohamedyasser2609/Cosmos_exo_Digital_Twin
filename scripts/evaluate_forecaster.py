#!/usr/bin/env python3
"""Generate the M2-6 SCI forecaster calibration report.

This script opens the recovered SQLite database read-only and reuses the
existing patient-level, fold-safe A2 evaluator. It does not write to the
database or clinical source records.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
from src.ai.a2_evaluation import evaluate_calibration_matrix
from src.ai.a2_forecaster import A2Forecaster
from src.ai.a2_preparation import A2DataPreparer
from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    ExostimSourceStatusOverlay,
)


DEFAULT_DATABASE = DEFAULT_DB_PATH
DEFAULT_DOCUMENT = PROJECT_ROOT / "docs" / "forecaster_calibration.md"
DEFAULT_SYNTHETIC_ASSESSMENTS = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "simulated"
    / "longitudinal_assessments.csv"
)
DEFAULT_SYNTHETIC_SESSIONS = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "simulated"
    / "longitudinal_sessions.csv"
)

OUTCOME_LABELS = {
    "lems": "LEMS",
    "scim_iii": "SCIM-III",
    "walk_6m_dist_m": "6MWT",
    "tug_sec": "TUG",
    "wisci_ii": "WISCI-II",
    "mas_score": "MAS",
    "walk_10m_speed_ms": "10MWT",
}


def exostim_s01_through_s27_ids(ids: Iterable[str]) -> tuple[str, ...]:
    selected = []
    pattern = re.compile(r"^EXOSTIM_S([0-9]+)$")
    for patient_id in ids:
        match = pattern.fullmatch(patient_id)
        if match and 1 <= int(match.group(1)) <= 27:
            selected.append(patient_id)
    return tuple(sorted(selected, key=lambda value: int(pattern.fullmatch(value).group(1))))


def load_measured_sci_patients(
    database: Path,
    source_workbook: Path = DEFAULT_EXOSTIM_WORKBOOK,
):
    loader = A2DataLoader(database)
    source_status_overlay = ExostimSourceStatusOverlay.from_workbook(
        source_workbook
    )
    preparer = A2DataPreparer(
        loader,
        source_status_overlay=source_status_overlay,
    )
    selected_ids = exostim_s01_through_s27_ids(
        loader.list_measured_sci_patient_ids()
    )
    if not selected_ids:
        raise RuntimeError("No measured EXOSTIM S01-S27 SCI patients found.")
    patients = tuple(
        preparer.prepare_loaded_patient(loader.load_patient(patient_id))
        for patient_id in selected_ids
    )
    if any(
        patient.profile.get("condition") != "sci"
        or patient.profile.get("provenance") != "measured"
        for patient in patients
    ):
        raise RuntimeError("Measured evaluation cohort contains a non-SCI/non-measured patient.")
    return loader, selected_ids, patients


def audit_synthetic_sessions(
    assessment_csv: Path,
    session_csv: Path,
) -> dict[str, Any]:
    if not assessment_csv.is_file() or not session_csv.is_file():
        return {
            "status": "blocked",
            "reason": "SIM_P016-P030 assessment or session source is unavailable.",
            "patient_count": 0,
        }

    patient_ids = {f"SIM_P{number:03d}" for number in range(16, 31)}
    assessment_rows = []
    session_rows = []
    with assessment_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        assessment_rows = [
            row
            for row in csv.DictReader(handle)
            if row.get("patient_id") in patient_ids
        ]
    with session_csv.open("r", encoding="utf-8-sig", newline="") as handle:
        session_rows = [
            row
            for row in csv.DictReader(handle)
            if row.get("patient_id") in patient_ids
        ]

    assessment_patients = {row["patient_id"] for row in assessment_rows}
    session_patients = {row["patient_id"] for row in session_rows}
    observed_session_numbers = {
        (row["patient_id"], int(row["session_number"]))
        for row in session_rows
        if str(row.get("session_number", "")).isdigit()
    }
    session_1_through_16_complete = all(
        sum(
            1
            for patient_id, session_number in observed_session_numbers
            if patient_id == patient
            and 1 <= session_number <= 16
        )
        >= 16
        for patient in patient_ids
    )
    assessment_positions = {
        (row["patient_id"], int(row["session_number"]))
        for row in assessment_rows
        if str(row.get("session_number", "")).isdigit()
    }
    mapped_assessment_positions_complete = all(
        (patient, position) in assessment_positions
        for patient in patient_ids
        for position in (1, 8, 16)
    )
    if (
        len(assessment_patients) != 15
        or len(session_patients) != 15
        or not session_1_through_16_complete
        or not mapped_assessment_positions_complete
    ):
        return {
            "status": "blocked",
            "reason": (
                "The recovered simulated files provide three assessment observations "
                "(sessions 1, 8, and 16), not a genuine clinical outcome mapped to "
                "each session 9-16."
            ),
            "patient_count": len(patient_ids & (assessment_patients | session_patients)),
        }
    return {
        "status": "blocked",
        "reason": (
            "Synthetic session-level gait fields exist, but they are not outcome "
            "assessments; they must not be used as clinical calibration targets."
        ),
        "patient_count": len(patient_ids & (assessment_patients & session_patients)),
    }


def format_float(value: float | None, digits: int = 3) -> str:
    return "N/A" if value is None else f"{value:.{digits}f}"


def format_percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.2f}%"


def source_status_summary(patients: tuple[Any, ...]) -> dict[str, Any]:
    counts = {
        "observed": 0,
        "non_completion": 0,
        "last_result_carry_forward": 0,
        "outlier_excluded": 0,
        "missing": 0,
        "value_mismatches": 0,
    }
    mismatch_details = []
    for patient in patients:
        for assessment in patient.assessments:
            for measurement in assessment.measurements.values():
                if measurement.source_status in counts:
                    counts[measurement.source_status] += 1
                if any(
                    flag.code == "source_measurement_value_mismatch"
                    for flag in measurement.flags
                ):
                    counts["value_mismatches"] += 1
                    mismatch_details.append(
                        f"{patient.patient_id}/{assessment.record['assessment_stage']}/"
                        f"{measurement.field} ({measurement.source_cell})"
                    )
    return {**counts, "mismatch_details": tuple(sorted(mismatch_details))}


def render_forecaster_calibration(
    patient_ids: tuple[str, ...],
    measured_results: tuple[Any, ...],
    synthetic_audit: dict[str, Any],
    status_counts: dict[str, Any],
) -> str:
    lines = [
        "# M2-6 SCI Forecaster Calibration",
        "",
        "## Scope",
        "",
        "This report describes only the measured SCI EXOSTIM cohort. Synthetic "
        "records are excluded from every measured clinical metric.",
        "",
        f"- Measured cohort: `{len(patient_ids)} of 27` EXOSTIM patient IDs "
        "S01-S27.",
        "- Protocol: measured-patient leave-one-patient-out, baseline/Post "
        "history → held-out Follow-Up target.",
        "- Training input: baseline and interim observations plus fold-local "
        "observations from other measured patients.",
        "- Held-out target: the patient’s Follow-Up observation.",
        "- The held-out patient and Follow-Up target never enter fitting, prior "
        "construction, preprocessing, or interval calculation.",
        "- Source cell statuses are mapped from the original EXOSTIM workbook "
        "using subject ID, outcome column, and assessment stage. The workbook "
        "and SQLite database are read-only.",
        "- Horizon: next recorded visit, because assessment dates are absent.",
        "- Nominal interval: 80%; empirical coverage is reported without claiming "
        "a 70-90% target.",
        "",
        "## Measured EXOSTIM results",
        "",
        "| Outcome | Forecasts / unique patients | Primary metric | Secondary metric | Coverage | "
        "Inside / outside | Wilson 95% coverage | Mean width | Mean interval score | "
        "No-change MAE/RMSE or ordinal baseline | Status |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    ordinal_fields = {"wisci_ii", "mas_score"}
    for result in measured_results:
        if result.target_field in ordinal_fields:
            baseline = (
                f"{format_float(result.no_change_baseline_ordinal_accuracy)} accuracy, "
                f"{format_float(result.no_change_baseline_ranked_probability_score)} RPS"
            )
        else:
            baseline = (
                f"{format_float(result.no_change_baseline_mae)} / "
                f"{format_float(result.no_change_baseline_rmse)}"
            )
        wilson = (
            f"{format_percent(result.coverage_wilson_95_lower)}–"
            f"{format_percent(result.coverage_wilson_95_upper)}"
            if result.coverage_wilson_95_lower is not None
            else "N/A"
        )
        model_primary_metric = (
            f"MAE {format_float(result.model_mae)}"
            if result.model_mae is not None
            else (
                f"Accuracy {format_float(result.ordinal_accuracy)}"
                if result.target_field in ordinal_fields
                else "N/A"
            )
        )
        model_secondary_metric = (
            f"RMSE {format_float(result.model_rmse)}"
            if result.model_rmse is not None
            else (
                f"RPS {format_float(result.ordinal_ranked_probability_score)}"
                if result.target_field in ordinal_fields
                else "N/A"
            )
        )
        lines.append(
            "| "
            + " | ".join(
                (
                    OUTCOME_LABELS[result.target_field],
                    f"{result.forecast_count} / {result.unique_patients_with_forecasts}",
                    model_primary_metric,
                    model_secondary_metric,
                    format_percent(result.predictive_interval_coverage),
                    f"{result.intervals_inside} / {result.intervals_outside}",
                    wilson,
                    format_float(result.mean_interval_width),
                    format_float(result.mean_interval_score),
                    baseline,
                    result.calibration_status,
                )
            )
            + " |"
        )

    lines.extend(
        [
            "",
            "## Source status quality layer",
            "",
            "| Workbook-derived assessment status | Assessment-outcome cells |",
            "|---|---:|",
            f"| Observed source values | {status_counts['observed']} |",
            f"| Non-completion markers | {status_counts['non_completion']} |",
            f"| Last-result carry-forward markers | "
            f"{status_counts['last_result_carry_forward']} |",
            f"| Outlier-excluded markers | {status_counts['outlier_excluded']} |",
            f"| Missing source values | {status_counts['missing']} |",
            f"| Observed/carry-forward value mapping mismatches | "
            f"{status_counts['value_mismatches']} |",
            "",
            "- Mismatch records excluded from evaluation: "
            + (
                ", ".join(status_counts["mismatch_details"])
                if status_counts["mismatch_details"]
                else "none"
            )
            + ".",
            "Non-completion, carried-forward, outlier-excluded, and missing "
            "source outcomes are ineligible for forecasting and evaluation. "
            "Observed workbook values are checked against the processed record; "
            "mismatches are excluded. The 10MWT source seconds are compared only "
            "after conversion to m/s and database precision rounding.",
            "",
            "",
            "## Low precision and unavailable outcomes",
            "",
            "- Wilson intervals and coverage estimates are low precision when the "
            "number of held-out forecasts is small.",
            "- Outcomes without sufficient source-eligible same-arm training "
            "patients are reported as not estimable rather than assigned metrics.",
            "- These are exploratory software metrics; they do not establish "
            "clinical validation.",
            "- Non-completion sentinels are not treated as ordinary continuous "
            "observations, and carried-forward Follow-Up values are neither targets "
            "nor fold-training observations.",
            "- Ordinal outcomes use discrete predictive distributions and ranked "
            "probability score, not continuous MAE.",
            "",
            "## Simulated SCI software evaluation",
            "",
            f"- Status: `{synthetic_audit['status']}`.",
            f"- Synthetic SCI patients: `{synthetic_audit['patient_count']}`.",
            f"- Reason: {synthetic_audit['reason']}",
            "- Simulated data is not included in the measured EXOSTIM metrics above.",
            "- No clinical 70-90% coverage claim is made from synthetic software data.",
            "",
            "## Leakage and limitations",
            "",
            "- The existing `A2Forecaster` rejects held-out-patient rows in the "
            "training cohort.",
            "- The evaluator rebuilds each held-out patient with baseline/Post "
            "history only and reads an observed Follow-Up value only after the "
            "forecast.",
            "- No actual assessment dates are used or fabricated.",
            "- Synthetic records cannot provide a genuine Sessions 1-8 → 9-16 "
            "clinical-outcome evaluation from the recovered files.",
            "- No source database or clinical record was modified.",
        ]
    )
    return "\n".join(lines) + "\n"


def evaluate_and_write(
    database: Path,
    assessment_csv: Path,
    session_csv: Path,
    output_document: Path,
    source_workbook: Path = DEFAULT_EXOSTIM_WORKBOOK,
) -> tuple[tuple[Any, ...], dict[str, Any], str]:
    _loader, patient_ids, patients = load_measured_sci_patients(
        database, source_workbook
    )
    results = evaluate_calibration_matrix(patients, A2Forecaster())
    synthetic_audit = audit_synthetic_sessions(assessment_csv, session_csv)
    report = render_forecaster_calibration(
        patient_ids,
        results,
        synthetic_audit,
        source_status_summary(patients),
    )
    output_document.parent.mkdir(parents=True, exist_ok=True)
    output_document.write_text(report, encoding="utf-8")
    return results, synthetic_audit, report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run read-only M2-6 SCI forecaster calibration."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_DOCUMENT)
    parser.add_argument(
        "--source-workbook",
        type=Path,
        default=DEFAULT_EXOSTIM_WORKBOOK,
    )
    parser.add_argument(
        "--synthetic-assessments",
        type=Path,
        default=DEFAULT_SYNTHETIC_ASSESSMENTS,
    )
    parser.add_argument(
        "--synthetic-sessions",
        type=Path,
        default=DEFAULT_SYNTHETIC_SESSIONS,
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        _results, _synthetic, report = evaluate_and_write(
            args.database,
            args.synthetic_assessments,
            args.synthetic_sessions,
            args.output,
            args.source_workbook,
        )
    except Exception as exc:
        print(f"Evaluation blocked: {exc}", file=sys.stderr)
        return 2
    ascii_report = report.replace("\u2192", "->").replace("\u2013", "-")
    print(ascii_report, end="")
    print(f"\nReport written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
