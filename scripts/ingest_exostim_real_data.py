"""Normalize original EXOSTIM observations into A2's separate real-SCI table."""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    EXOSTIM_SOURCE_DATASET,
    ExostimSourceStatusOverlay,
    _cell_value,
    _clinical_sheet_path,
    _column_name,
    _find_outcome_headers,
    _shared_strings,
)


ACQUIRED_EXOSTIM_WORKBOOK = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "real_sci_acquired"
    / "zenodo_10995944"
    / "PUBLIC DATASET EXOSTIM_clean.xlsx"
)
DEFAULT_OUTPUT = (
    PROJECT_ROOT / "data" / "processed" / "real_sci" / "exostim_assessments.csv"
)
DEFAULT_PROFILE_OUTPUT = (
    PROJECT_ROOT / "data" / "processed" / "real_sci" / "exostim_patients.csv"
)
TIMEPOINT_LABELS = {
    "baseline": "pre_intervention",
    "interim": "post_intervention",
    "followup": "one_month_followup",
}
UNITS = {
    "lems": "points",
    "scim_iii": "points",
    "walk_10m_speed_ms": "m/s",
    "walk_6m_dist_m": "m",
    "tug_sec": "s",
    "wisci_ii": "ordinal_level",
    "mas_score": "ordinal_category",
}
PROFILE_SOURCE_COLUMNS = {
    "age_years": "AGE (years)",
    "sex": "SEX",
    "injury_level": "SCI LEVEL",
    "ais_grade": "AIS SCORE",
    "time_since_injury_days": "TIME FROM INJURY (days)",
    "etiology": "AETIOLOGY",
    "intervention_group": "INTERVENTION",
    "height_m": "HEIGHT (m)",
    "weight_kg": "WEIGHT (Kg)",
}


def _read_patient_profiles(workbook: Path) -> list[dict[str, str]]:
    with ZipFile(workbook) as archive:
        shared_strings = _shared_strings(archive)
        worksheet = ET.fromstring(archive.read(_clinical_sheet_path(archive)))
    rows = worksheet.findall(
        ".//{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"
    )
    header_index, headers = _find_outcome_headers(rows, shared_strings)
    header_columns = {value: column for column, value in headers.items()}
    needed_columns = {"SUBJECT", *PROFILE_SOURCE_COLUMNS.values()}
    missing_columns = sorted(needed_columns - set(header_columns))
    if missing_columns:
        raise ValueError(
            "EXOSTIM workbook is missing patient profile column(s): "
            + ", ".join(missing_columns)
        )

    profiles: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in rows:
        row_number = int(row.attrib.get("r", "0"))
        if row_number <= header_index:
            continue
        cells = {
            _column_name(cell.attrib["r"]): cell
            for cell in row.findall(
                "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"
            )
        }
        subject_column = header_columns["SUBJECT"]
        subject_value = _cell_value(cells.get(subject_column), shared_strings)
        if subject_value is None:
            continue
        try:
            subject_number = int(float(subject_value))
        except ValueError:
            continue
        if not 1 <= subject_number <= 27:
            continue
        patient_id = f"EXOSTIM_S{subject_number:02d}"
        if patient_id in seen:
            raise ValueError(f"Duplicate EXOSTIM profile for {patient_id}.")
        seen.add(patient_id)
        profile = {
            "patient_id": patient_id,
            "condition": "sci",
            "source_dataset": EXOSTIM_SOURCE_DATASET,
            "provenance": "source_recorded_patient_characteristics",
            "source_row": str(row_number),
        }
        for normalized_name, source_name in PROFILE_SOURCE_COLUMNS.items():
            source_column = header_columns[source_name]
            profile[normalized_name] = (
                _cell_value(cells.get(source_column), shared_strings) or ""
            )
        profiles.append(profile)
    if len(profiles) != 27:
        raise ValueError(
            f"Expected 27 EXOSTIM patient profiles; found {len(profiles)}."
        )
    return profiles


def normalize(
    workbook: Path,
    output: Path,
    profile_output: Path = DEFAULT_PROFILE_OUTPUT,
) -> int:
    if not workbook.is_file():
        raise FileNotFoundError(f"EXOSTIM source workbook not found: {workbook}")
    source_digest = hashlib.sha256(workbook.read_bytes()).hexdigest()
    overlay = ExostimSourceStatusOverlay.from_workbook(workbook)
    profiles = _read_patient_profiles(workbook)
    intervention_by_patient = {
        profile["patient_id"]: profile["intervention_group"] for profile in profiles
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    profile_output.parent.mkdir(parents=True, exist_ok=True)

    fields = (
        "patient_id",
        "condition",
        "source_dataset",
        "intervention_group",
        "assessment_stage",
        "timepoint_order",
        "timepoint_label",
        "time_since_baseline_days",
        "target_field",
        "raw_value",
        "raw_unit",
        "value",
        "unit",
        "provenance",
        "source_status",
        "eligible_for_forecasting",
        "source_file",
        "source_sha256",
        "source_cell",
    )
    stage_order = {"baseline": 0, "interim": 1, "followup": 2}
    row_count = 0
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for key in sorted(overlay.entries):
            entry = overlay.entries[key]
            is_10mwt = entry.target_field == "walk_10m_speed_ms"
            is_observed = entry.source_status == "observed"
            normalized_value = entry.expected_processed_value
            writer.writerow(
                {
                    "patient_id": entry.patient_id,
                    "condition": "sci",
                    "source_dataset": EXOSTIM_SOURCE_DATASET,
                    "intervention_group": intervention_by_patient[entry.patient_id],
                    "assessment_stage": entry.assessment_stage,
                    "timepoint_order": stage_order[entry.assessment_stage],
                    "timepoint_label": TIMEPOINT_LABELS[entry.assessment_stage],
                    "time_since_baseline_days": "",
                    "target_field": entry.target_field,
                    "raw_value": (
                        "" if entry.source_value is None else entry.source_value
                    ),
                    "raw_unit": "s" if is_10mwt else UNITS[entry.target_field],
                    "value": "" if normalized_value is None else normalized_value,
                    "unit": UNITS[entry.target_field],
                    "provenance": "calculated" if is_10mwt else "measured",
                    "source_status": entry.source_status,
                    "eligible_for_forecasting": (
                        "true"
                        if is_observed and normalized_value is not None
                        else "false"
                    ),
                    "source_file": workbook.name,
                    "source_sha256": source_digest,
                    "source_cell": entry.source_cell,
                }
            )
            row_count += 1
    profile_fields = (
        "patient_id",
        "condition",
        "source_dataset",
        "provenance",
        *PROFILE_SOURCE_COLUMNS.keys(),
        "source_file",
        "source_sha256",
        "source_row",
    )
    with profile_output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=profile_fields)
        writer.writeheader()
        for profile in profiles:
            writer.writerow(
                {
                    **profile,
                    "source_file": workbook.name,
                    "source_sha256": source_digest,
                }
            )
    return row_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    default_workbook = (
        ACQUIRED_EXOSTIM_WORKBOOK
        if ACQUIRED_EXOSTIM_WORKBOOK.is_file()
        else DEFAULT_EXOSTIM_WORKBOOK
    )
    parser.add_argument("--workbook", type=Path, default=default_workbook)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--profile-output", type=Path, default=DEFAULT_PROFILE_OUTPUT)
    args = parser.parse_args()
    row_count = normalize(args.workbook, args.output, args.profile_output)
    print(f"Normalized {row_count} source cells into {args.output}")
    print(f"Preserved patient characteristics in {args.profile_output}")
    print("Source workbook preserved; no dates or missing measurements were imputed.")


if __name__ == "__main__":
    main()
