"""Strict reader and patient-level split helpers for the separate real-SCI pipeline."""

from __future__ import annotations

import csv
import hashlib
import math
from pathlib import Path
from typing import Any


REAL_SCI_SOURCE = "zenodo_10995944_exostim_sci_rct"
REAL_PROVENANCE = frozenset({"measured", "calculated"})
REAL_SOURCE_STATUSES = frozenset(
    {
        "observed",
        "non_completion",
        "last_result_carry_forward",
        "outlier_excluded",
        "missing",
    }
)
REQUIRED_FIELDS = frozenset(
    {
        "patient_id",
        "source_dataset",
        "condition",
        "intervention_group",
        "assessment_stage",
        "target_field",
        "value",
        "provenance",
        "source_status",
        "eligible_for_forecasting",
        "source_file",
        "source_sha256",
        "source_cell",
    }
)


class RealSCIDataError(ValueError):
    """Raised when a source file violates the real-SCI dataset contract."""


def load_real_sci_assessments(path: str | Path) -> tuple[dict[str, Any], ...]:
    """Load normalized rows without accepting simulated or non-SCI observations."""
    source_path = Path(path)
    if not source_path.is_file():
        raise FileNotFoundError(f"Normalized real-SCI data not found: {source_path}")

    with source_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = set(reader.fieldnames or ())
        missing_fields = sorted(REQUIRED_FIELDS - fields)
        if missing_fields:
            raise RealSCIDataError(
                "Normalized real-SCI file is missing required fields: "
                + ", ".join(missing_fields)
            )
        records = tuple(dict(row) for row in reader)

    seen: set[tuple[str, str, str]] = set()
    for row_number, record in enumerate(records, start=2):
        patient_id = record["patient_id"].strip()
        if not patient_id:
            raise RealSCIDataError(f"Missing patient_id on row {row_number}.")
        if record["condition"] != "sci":
            raise RealSCIDataError(
                f"Non-SCI condition on row {row_number}; refusing mixed cohorts."
            )
        if record["source_dataset"] != REAL_SCI_SOURCE:
            raise RealSCIDataError(
                f"Unexpected source_dataset on row {row_number}: "
                f"{record['source_dataset']!r}."
            )
        if record["assessment_stage"] not in {"baseline", "interim", "followup"}:
            raise RealSCIDataError(
                f"Unknown assessment_stage on row {row_number}: "
                f"{record['assessment_stage']!r}."
            )
        if record["provenance"] not in REAL_PROVENANCE:
            raise RealSCIDataError(
                f"Non-real provenance on row {row_number}: "
                f"{record['provenance']!r}."
            )
        if record["source_status"] not in REAL_SOURCE_STATUSES:
            raise RealSCIDataError(
                f"Unknown source_status on row {row_number}: "
                f"{record['source_status']!r}."
            )
        if record["eligible_for_forecasting"] not in {"true", "false"}:
            raise RealSCIDataError(
                f"Invalid eligible_for_forecasting on row {row_number}."
            )
        if not record["source_file"] or not record["source_cell"]:
            raise RealSCIDataError(
                f"Missing observation provenance on row {row_number}."
            )
        if (
            len(record["source_sha256"]) != 64
            or any(character not in "0123456789abcdef" for character in record["source_sha256"])
        ):
            raise RealSCIDataError(
                f"Invalid source SHA-256 on row {row_number}."
            )

        key = (patient_id, record["target_field"], record["assessment_stage"])
        if key in seen:
            raise RealSCIDataError(
                "Duplicate patient/outcome/timepoint row: "
                f"{patient_id}, {record['target_field']}, "
                f"{record['assessment_stage']}."
            )
        seen.add(key)
    return records


def patient_level_split(
    patient_ids: tuple[str, ...] | list[str],
    *,
    test_fraction: float = 0.20,
    seed: int = 20261231,
) -> tuple[frozenset[str], frozenset[str]]:
    """Create a deterministic split that assigns all visits of each person together."""
    if not 0.0 < test_fraction < 1.0:
        raise ValueError("test_fraction must be between 0 and 1.")
    unique_ids = set(patient_ids)
    if len(unique_ids) != len(patient_ids):
        raise ValueError("patient_ids must contain unique identifiers.")
    if len(unique_ids) < 2:
        raise ValueError("At least two patients are required for a split.")

    ordered = sorted(
        unique_ids,
        key=lambda patient_id: hashlib.sha256(
            f"{seed}\0{patient_id}".encode("utf-8")
        ).digest(),
    )
    test_count = max(1, math.ceil(len(ordered) * test_fraction))
    test_ids = frozenset(ordered[:test_count])
    train_ids = frozenset(ordered[test_count:])
    if not train_ids:
        raise ValueError("The split must leave at least one training patient.")
    return train_ids, test_ids
