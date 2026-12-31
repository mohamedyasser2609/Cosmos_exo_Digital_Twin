"""Verify acquired source checksums and summarize clinical-data availability."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_source_status import ExostimSourceStatusOverlay
from src.ai.a2_real_data import load_real_sci_assessments
from scripts.ingest_exostim_real_data import DEFAULT_OUTPUT, normalize


REGISTRY_PATH = PROJECT_ROOT / "data" / "raw" / "real_sci_acquired" / "provenance_registry.json"
DEFAULT_OUTPUT_PATH = (
    PROJECT_ROOT / "data" / "processed" / "real_sci" / "validation_summary.json"
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_guttmann(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    required = {
        "subject_id",
        "condition",
        "timepoint",
        "lems",
        "mas_overall",
    }
    if not rows or not required <= set(rows[0]):
        raise ValueError("Guttmann tSCS table has missing required columns.")
    patients = {row["subject_id"] for row in rows if row["subject_id"]}
    conditions = {row["condition"] for row in rows if row["condition"]}
    timepoints = {row["timepoint"] for row in rows if row["timepoint"]}
    if any(not row["subject_id"] for row in rows):
        raise ValueError("Guttmann tSCS table has rows without subject identifiers.")
    return {
        "classification": "publicly_downloadable_patient_level_data",
        "patient_count": len(patients),
        "record_count": len(rows),
        "conditions": sorted(conditions),
        "timepoints": sorted(timepoints),
        "outcome_columns_present": sorted(
            name for name in ("lems", "total_motor_score", "mas_overall") if name in rows[0]
        ),
        "assessment_repeated_within_patient": True,
    }


def _validate_exostim(workbook: Path, normalized_path: Path) -> dict[str, Any]:
    overlay = ExostimSourceStatusOverlay.from_workbook(workbook)
    source_status_counts = Counter(
        entry.source_status for entry in overlay.entries.values()
    )
    outcome_names = sorted({entry.target_field for entry in overlay.entries.values()})
    stages = sorted({entry.assessment_stage for entry in overlay.entries.values()})
    normalized_count = normalize(workbook, normalized_path)
    normalized_rows = load_real_sci_assessments(normalized_path)
    eligible_count = sum(
        row["eligible_for_forecasting"] == "true" for row in normalized_rows
    )
    return {
        "classification": "publicly_downloadable_patient_level_data",
        "patient_count": len({entry.patient_id for entry in overlay.entries.values()}),
        "source_observation_cells": len(overlay.entries),
        "normalized_rows": normalized_count,
        "eligible_observed_rows": eligible_count,
        "outcomes": outcome_names,
        "assessment_stages": stages,
        "source_status_counts": dict(sorted(source_status_counts.items())),
        "exact_assessment_dates_present": False,
        "repeated_assessments_within_patient": True,
    }


def _validate_workbook_container(path: Path) -> dict[str, Any]:
    try:
        with ZipFile(path) as archive:
            if "xl/workbook.xml" not in archive.namelist():
                raise ValueError(f"Not a readable XLSX workbook: {path.name}")
            import xml.etree.ElementTree as ET

            workbook = ET.fromstring(archive.read("xl/workbook.xml"))
            namespace = {
                "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            }
            sheet_names = [
                sheet.attrib["name"]
                for sheet in workbook.findall(".//main:sheet", namespace)
            ]
    except (BadZipFile, KeyError) as exc:
        raise ValueError(f"Invalid XLSX container {path.name}: {exc}") from exc
    return {"xlsx_valid": True, "worksheet_count": len(sheet_names), "sheet_names": sheet_names}


def _validate_hnpt(path: Path) -> dict[str, Any]:
    import xml.etree.ElementTree as ET

    namespaces = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "office": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
        "package": "http://schemas.openxmlformats.org/package/2006/relationships",
    }
    patient_ids: set[str] = set()
    timepoints: set[str] = set()
    assessment_tables = 0
    with ZipFile(path) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        relationships = ET.fromstring(
            archive.read("xl/_rels/workbook.xml.rels")
        )
        targets = {
            relationship.attrib["Id"]: relationship.attrib["Target"]
            for relationship in relationships.findall("package:Relationship", namespaces)
        }
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared_root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
            shared_strings = [
                "".join(text.text or "" for text in item.findall(".//main:t", namespaces))
                for item in shared_root.findall("main:si", namespaces)
            ]

        def cell_value(cell: ET.Element) -> str:
            if cell.attrib.get("t") == "inlineStr":
                return "".join(
                    text.text or "" for text in cell.findall(".//main:t", namespaces)
                )
            value = cell.find("main:v", namespaces)
            if value is None:
                return ""
            text = value.text or ""
            if cell.attrib.get("t") == "s":
                return shared_strings[int(text)]
            return text

        for sheet in workbook.findall(".//main:sheet", namespaces):
            relation_id = sheet.attrib[f"{{{namespaces['office']}}}id"]
            target = targets[relation_id]
            sheet_path = (
                target.lstrip("/")
                if target.startswith("/")
                else f"xl/{target}"
            )
            sheet_root = ET.fromstring(archive.read(sheet_path))
            sheet_rows = sheet_root.findall(".//main:sheetData/main:row", namespaces)
            header_index: int | None = None
            for index, row in enumerate(sheet_rows):
                values = {
                    "".join(character for character in cell.attrib["r"] if character.isalpha()):
                    cell_value(cell)
                    for cell in row.findall("main:c", namespaces)
                }
                if values.get("A") == "ID" and values.get("B") == "T":
                    header_index = index
                    assessment_tables += 1
                    break
            if header_index is None:
                continue
            for row in sheet_rows[header_index + 1 :]:
                values = {
                    "".join(character for character in cell.attrib["r"] if character.isalpha()):
                    cell_value(cell)
                    for cell in row.findall("main:c", namespaces)
                }
                patient_id = values.get("A", "")
                timepoint = values.get("B", "")
                if patient_id.startswith("S") and patient_id[1:].isdigit():
                    patient_ids.add(patient_id)
                    if timepoint in {"T0", "T1"}:
                        timepoints.add(timepoint)

    if len(patient_ids) != 6 or timepoints != {"T0", "T1"}:
        raise ValueError(
            "HNPT patient workbook did not validate the six-person SCI cohort "
            "and its T0/T1 records."
        )
    return {
        **_validate_workbook_container(path),
        "classification": "publicly_downloadable_patient_level_data",
        "a2_suitability": "not_suitable",
        "patient_count": len(patient_ids),
        "population": "cervical SCI participants; healthy controls excluded",
        "timepoints": sorted(timepoints),
        "assessment_tables_with_patient_ids": assessment_tables,
        "patient_level": True,
        "primary_relevance": "upper-limb rehabilitation; no A2 gait targets",
    }


def validate(
    registry_path: Path = REGISTRY_PATH,
    normalized_path: Path = DEFAULT_OUTPUT,
) -> dict[str, Any]:
    if not registry_path.is_file():
        raise FileNotFoundError(f"Provenance registry missing: {registry_path}")
    with registry_path.open(encoding="utf-8") as stream:
        registry = json.load(stream)

    files_by_name: dict[str, Path] = {}
    for dataset in registry.get("datasets", []):
        if dataset.get("license") != "cc-by-4.0":
            raise ValueError(
                f"Unexpected license in registry for {dataset.get('doi')}."
            )
        for file_record in dataset.get("files", []):
            source_path = PROJECT_ROOT / file_record["local_path"]
            if not source_path.is_file():
                raise FileNotFoundError(f"Acquired source file missing: {source_path}")
            digest = _sha256(source_path)
            if digest != file_record["sha256"]:
                raise ValueError(f"SHA-256 mismatch: {source_path}")
            files_by_name[file_record["filename"]] = source_path

    exostim_path = files_by_name["PUBLIC DATASET EXOSTIM_clean.xlsx"]
    guttmann_path = files_by_name["tSCS_dataset_tidy_v2.csv"]
    hnpt_path = files_by_name["PrePost_assessments_patients.xlsx"]
    thoracic_path = files_by_name["Data file S1.xlsx"]
    datasets = {
        "exostim": _validate_exostim(exostim_path, normalized_path),
        "guttmann_tscs": _validate_guttmann(guttmann_path),
        "hnpt_rehab_immersive": _validate_hnpt(hnpt_path),
        "thoracic_rehabilitation": {
            **_validate_workbook_container(thoracic_path),
            "classification": "published_aggregate_data_only",
            "patient_level": False,
            "source_description_patient_count": 15,
            "forecasting_eligible": False,
            "reason": "supplement workbook contains figure/statistical tables, not patient rows",
        },
    }
    return {
        "validation_version": 1,
        "provenance_registry_sha256": _sha256(registry_path),
        "datasets": datasets,
        "forecasting_sufficiency": {
            "sufficient_for_clinical_validation": False,
            "best_candidate": "EXOSTIM (27 patients; 3 labeled stages; 1-month follow-up)",
            "limitations": [
                "small single-trial cohort",
                "only 27 patients and sparse follow-up",
                "no exact assessment dates",
                "source-status exclusions reduce outcome-specific counts",
                "no external cohort in the acquired data",
            ],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=REGISTRY_PATH)
    parser.add_argument("--normalized", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    summary = validate(args.registry, args.normalized)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    for dataset, result in summary["datasets"].items():
        print(
            f"{dataset}: {result.get('classification')}; "
            f"patients={result.get('patient_count', 'not patient-level')}"
        )
    print(f"Validation summary: {args.output}")


if __name__ == "__main__":
    main()
