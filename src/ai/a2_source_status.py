"""Read-only mapping of EXOSTIM workbook outcome-status markers."""

from __future__ import annotations

import math
import posixpath
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ROOT_EXOSTIM_WORKBOOK = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "sci_rct_zenodo_10995944"
    / "PUBLIC DATASET EXOSTIM_clean.xlsx"
)
SNAPSHOT_EXOSTIM_WORKBOOK = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "raw"
    / "sci_rct_zenodo_10995944"
    / "PUBLIC DATASET EXOSTIM_clean.xlsx"
)
DEFAULT_EXOSTIM_WORKBOOK = (
    ROOT_EXOSTIM_WORKBOOK
    if ROOT_EXOSTIM_WORKBOOK.is_file()
    else SNAPSHOT_EXOSTIM_WORKBOOK
    if SNAPSHOT_EXOSTIM_WORKBOOK.is_file()
    else ROOT_EXOSTIM_WORKBOOK
)
EXOSTIM_SOURCE_DATASET = "zenodo_10995944_exostim_sci_rct"

_MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_DOCUMENT_REL_NS = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
)
_PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
_NS = {"main": _MAIN_NS, "package": _PACKAGE_REL_NS}

_FIELD_PREFIXES = {
    "LEMS_": "lems",
    "MAS TOT_": "mas_score",
    "T10_": "walk_10m_speed_ms",
    "TUG_": "tug_sec",
    "T6_": "walk_6m_dist_m",
    "WISCI_": "wisci_ii",
    "SCIM_": "scim_iii",
}
_STAGE_NAMES = {"PRE": "baseline", "POST": "interim", "FU": "followup"}
_PATIENT_ID = re.compile(r"^EXOSTIM_S(?P<number>\d{2})$")
_STAGE_TOKEN = re.compile(r"_(PRE|POST|FU)\b")


class SourceStatusMappingError(ValueError):
    """Raised when source workbook status markers cannot be mapped safely."""


@dataclass(frozen=True)
class SourceMeasurementStatus:
    patient_id: str
    assessment_stage: str
    target_field: str
    source_status: str
    source_cell: str
    source_value: float | None
    expected_processed_value: float | None


@dataclass(frozen=True)
class ExostimSourceStatusOverlay:
    """Workbook-derived status entries keyed by patient, stage, and outcome."""

    entries: dict[tuple[str, str, str], SourceMeasurementStatus]
    source_path: Path

    def applies_to(self, patient_id: str, profile: dict[str, Any]) -> bool:
        return (
            _PATIENT_ID.fullmatch(patient_id) is not None
            and profile.get("condition") == "sci"
            and profile.get("provenance") == "measured"
            and profile.get("source_dataset") == EXOSTIM_SOURCE_DATASET
        )

    def get(
        self, patient_id: str, assessment_stage: str, target_field: str
    ) -> SourceMeasurementStatus | None:
        return self.entries.get((patient_id, assessment_stage, target_field))

    @classmethod
    def from_workbook(
        cls, workbook_path: str | Path = DEFAULT_EXOSTIM_WORKBOOK
    ) -> ExostimSourceStatusOverlay:
        source_path = Path(workbook_path)
        if not source_path.is_file():
            raise FileNotFoundError(
                f"EXOSTIM source workbook does not exist: {source_path}"
            )
        try:
            with ZipFile(source_path) as archive:
                shared_strings = _shared_strings(archive)
                worksheet_path = _clinical_sheet_path(archive)
                worksheet = ET.fromstring(archive.read(worksheet_path))
                styles = ET.fromstring(archive.read("xl/styles.xml"))
        except (BadZipFile, KeyError, ET.ParseError) as exc:
            raise SourceStatusMappingError(
                f"Unable to read EXOSTIM source workbook {source_path}: {exc}"
            ) from exc

        style_fills = _style_fill_ids(styles)
        rows = worksheet.findall(".//main:sheetData/main:row", _NS)
        marker_fills = _legend_marker_fills(rows, shared_strings, style_fills)
        header_index, headers = _find_outcome_headers(rows, shared_strings)
        outcome_columns = _outcome_columns(headers)
        entries: dict[tuple[str, str, str], SourceMeasurementStatus] = {}
        seen_patients: set[str] = set()

        for row in rows:
            row_number = int(row.attrib.get("r", "0"))
            if row_number <= header_index:
                continue
            cells = {
                _column_name(cell.attrib["r"]): cell
                for cell in row.findall("main:c", _NS)
            }
            subject = _cell_value(cells.get("A"), shared_strings)
            if subject is None:
                continue
            try:
                subject_number = int(float(subject))
            except (TypeError, ValueError):
                continue
            if not 1 <= subject_number <= 27:
                continue
            patient_id = f"EXOSTIM_S{subject_number:02d}"
            if patient_id in seen_patients:
                raise SourceStatusMappingError(
                    f"Duplicate subject row for {patient_id} in {source_path}."
                )
            seen_patients.add(patient_id)

            for target_field, stage_columns in outcome_columns.items():
                for assessment_stage, column in stage_columns.items():
                    cell = cells.get(column)
                    coordinate = f"{column}{row_number}"
                    raw_value = _cell_value(cell, shared_strings)
                    style_id = (
                        int(cell.attrib.get("s", "0")) if cell is not None else 0
                    )
                    fill_id = style_fills.get(style_id)
                    if fill_id is None:
                        raise SourceStatusMappingError(
                            f"Workbook style {style_id} has no fill definition."
                        )
                    numeric_value = _numeric_value(raw_value, coordinate)
                    if raw_value is None:
                        source_status = "missing"
                    else:
                        source_status = marker_fills.get(fill_id, "observed")
                    expected_value = _expected_processed_value(
                        target_field, numeric_value
                    )
                    entry = SourceMeasurementStatus(
                        patient_id=patient_id,
                        assessment_stage=assessment_stage,
                        target_field=target_field,
                        source_status=source_status,
                        source_cell=coordinate,
                        source_value=numeric_value,
                        expected_processed_value=expected_value,
                    )
                    entries[(patient_id, assessment_stage, target_field)] = entry

        if seen_patients != {
            f"EXOSTIM_S{number:02d}" for number in range(1, 28)
        }:
            missing = sorted(
                {f"EXOSTIM_S{number:02d}" for number in range(1, 28)}
                - seen_patients
            )
            raise SourceStatusMappingError(
                "The EXOSTIM workbook does not contain all expected subjects: "
                + ", ".join(missing)
            )
        expected_entry_count = 27 * len(_FIELD_PREFIXES) * len(_STAGE_NAMES)
        if len(entries) != expected_entry_count:
            raise SourceStatusMappingError(
                f"Expected {expected_entry_count} outcome-status entries, "
                f"found {len(entries)}."
            )
        return cls(entries=entries, source_path=source_path)


def _shared_strings(archive: ZipFile) -> tuple[str, ...]:
    try:
        root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    except KeyError:
        return ()
    return tuple(
        "".join(node.text or "" for node in item.findall(".//main:t", _NS))
        for item in root.findall("main:si", _NS)
    )


def _clinical_sheet_path(archive: ZipFile) -> str:
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    relationships = ET.fromstring(
        archive.read("xl/_rels/workbook.xml.rels")
    )
    targets = {
        relationship.attrib["Id"]: relationship.attrib["Target"]
        for relationship in relationships.findall("package:Relationship", _NS)
    }
    sheets = workbook.findall(".//main:sheet", _NS)
    sheet = next(
        (item for item in sheets if item.attrib.get("name") == "CLINICAL DATA"),
        None,
    )
    if sheet is None:
        raise SourceStatusMappingError(
            "The EXOSTIM workbook has no 'CLINICAL DATA' worksheet."
        )
    relationship_id = sheet.attrib.get(f"{{{_DOCUMENT_REL_NS}}}id")
    target = targets.get(relationship_id or "")
    if not target:
        raise SourceStatusMappingError(
            "The EXOSTIM clinical worksheet relationship is missing."
        )
    return posixpath.normpath(
        target.lstrip("/") if target.startswith("/") else f"xl/{target}"
    )


def _style_fill_ids(styles: ET.Element) -> dict[int, int]:
    cell_xfs = styles.find("main:cellXfs", _NS)
    if cell_xfs is None:
        raise SourceStatusMappingError("The workbook has no cell style table.")
    return {
        index: int(style.attrib.get("fillId", "0"))
        for index, style in enumerate(cell_xfs.findall("main:xf", _NS))
    }


def _legend_marker_fills(
    rows: list[ET.Element],
    shared_strings: tuple[str, ...],
    style_fills: dict[int, int],
) -> dict[int, str]:
    legend_phrases = {
        "Not able to finish": "non_completion",
        "Missing data": "last_result_carry_forward",
        "Outliers": "outlier_excluded",
    }
    marker_fills: dict[int, str] = {}
    found: set[str] = set()
    for row in rows:
        for cell in row.findall("main:c", _NS):
            value = _cell_value(cell, shared_strings)
            if not isinstance(value, str):
                continue
            for phrase, status in legend_phrases.items():
                if phrase not in value:
                    continue
                style_id = int(cell.attrib.get("s", "0"))
                fill_id = style_fills.get(style_id)
                if fill_id is None or fill_id in marker_fills:
                    raise SourceStatusMappingError(
                        f"Ambiguous source marker style for {phrase!r}."
                    )
                marker_fills[fill_id] = status
                found.add(status)
    if found != set(legend_phrases.values()):
        raise SourceStatusMappingError(
            "The workbook status legend is incomplete or unrecognized."
        )
    return marker_fills


def _find_outcome_headers(
    rows: list[ET.Element], shared_strings: tuple[str, ...]
) -> tuple[int, dict[str, str]]:
    for row in rows:
        values = {
            _column_name(cell.attrib["r"]): _cell_value(cell, shared_strings)
            for cell in row.findall("main:c", _NS)
        }
        if values.get("A") == "SUBJECT":
            headers = {
                column: " ".join(value.split())
                for column, value in values.items()
                if isinstance(value, str)
            }
            return int(row.attrib["r"]), headers
    raise SourceStatusMappingError("The EXOSTIM SUBJECT header row is missing.")


def _outcome_columns(
    headers: dict[str, str],
) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {
        target_field: {} for target_field in _FIELD_PREFIXES.values()
    }
    for column, header in headers.items():
        target_field = next(
            (
                field
                for prefix, field in _FIELD_PREFIXES.items()
                if header.startswith(prefix)
            ),
            None,
        )
        stage_match = _STAGE_TOKEN.search(header)
        if target_field is None or stage_match is None:
            continue
        result[target_field][_STAGE_NAMES[stage_match.group(1)]] = column
    for target_field, stages in result.items():
        if set(stages) != set(_STAGE_NAMES.values()):
            raise SourceStatusMappingError(
                f"Outcome {target_field!r} lacks all three assessment stages."
            )
    return result


def _column_name(reference: str) -> str:
    return "".join(character for character in reference if character.isalpha())


def _cell_value(
    cell: ET.Element | None, shared_strings: tuple[str, ...]
) -> str | None:
    if cell is None:
        return None
    if cell.attrib.get("t") == "inlineStr":
        return "".join(node.text or "" for node in cell.findall(".//main:t", _NS))
    value = cell.find("main:v", _NS)
    if value is None:
        return None
    text = value.text or ""
    if cell.attrib.get("t") == "s":
        try:
            return shared_strings[int(text)]
        except (IndexError, ValueError) as exc:
            raise SourceStatusMappingError(
                f"Invalid shared-string index in cell {cell.attrib.get('r')}."
            ) from exc
    return text


def _numeric_value(value: str | None, coordinate: str) -> float | None:
    if value is None:
        return None
    try:
        numeric = float(value)
    except ValueError as exc:
        raise SourceStatusMappingError(
            f"Expected a numeric assessment at workbook cell {coordinate}."
        ) from exc
    if not math.isfinite(numeric):
        raise SourceStatusMappingError(
            f"Non-finite assessment value at workbook cell {coordinate}."
        )
    return numeric


def _expected_processed_value(
    target_field: str, source_value: float | None
) -> float | None:
    if source_value is None:
        return None
    if target_field == "walk_10m_speed_ms":
        if source_value <= 0:
            return None
        return round(10.0 / source_value, 3)
    return source_value
