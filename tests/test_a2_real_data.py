from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.ai.a2_real_data import (
    RealSCIDataError,
    load_real_sci_assessments,
    patient_level_split,
)
from scripts.evaluate_exostim_real_baseline import evaluate


FIELDS = (
    "patient_id",
    "condition",
    "source_dataset",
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
)


def _write_rows(path: Path, rows: list[dict[str, str]]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _row(**overrides: str) -> dict[str, str]:
    row = {
        "patient_id": "P1",
        "condition": "sci",
        "source_dataset": "zenodo_10995944_exostim_sci_rct",
        "intervention_group": "sham",
        "assessment_stage": "baseline",
        "target_field": "lems",
        "value": "20",
        "provenance": "measured",
        "source_status": "observed",
        "eligible_for_forecasting": "true",
        "source_file": "PUBLIC DATASET EXOSTIM_clean.xlsx",
        "source_sha256": "a" * 64,
        "source_cell": "B2",
    }
    row.update(overrides)
    return row


def test_loader_accepts_measured_sci_and_keeps_ineligible_status_rows(
    tmp_path: Path,
) -> None:
    path = _write_rows(
        tmp_path / "normalized.csv",
        [
            _row(),
            _row(
                assessment_stage="followup",
                source_status="last_result_carry_forward",
                eligible_for_forecasting="false",
            ),
        ],
    )

    result = load_real_sci_assessments(path)

    assert len(result) == 2
    assert result[1]["source_status"] == "last_result_carry_forward"
    assert result[1]["eligible_for_forecasting"] == "false"


@pytest.mark.parametrize(
    "overrides",
    [
        {"condition": "stroke"},
        {"provenance": "simulated"},
        {"provenance": "published_aggregate"},
        {"source_dataset": "another_source"},
    ],
)
def test_loader_rejects_mixed_or_nonreal_observations(
    tmp_path: Path, overrides: dict[str, str]
) -> None:
    path = _write_rows(tmp_path / "normalized.csv", [_row(**overrides)])

    with pytest.raises(RealSCIDataError):
        load_real_sci_assessments(path)


def test_split_keeps_all_longitudinal_rows_for_a_patient_together() -> None:
    patient_ids = [f"P{index}" for index in range(10)]

    train, test = patient_level_split(patient_ids, test_fraction=0.2, seed=19)

    assert train.isdisjoint(test)
    assert train | test == set(patient_ids)
    assert len(test) == 2
    assert patient_level_split(
        patient_ids, test_fraction=0.2, seed=19
    ) == (train, test)


def test_split_rejects_duplicate_patient_ids() -> None:
    with pytest.raises(ValueError, match="unique"):
        patient_level_split(["P1", "P1", "P2"])


def test_mean_change_evaluation_keeps_intervention_arms_separate(
    tmp_path: Path,
) -> None:
    patient_ids = [f"P{index}" for index in range(1, 11)]
    rows = []
    for index, patient_id in enumerate(patient_ids, start=1):
        intervention = "sham" if index % 2 else "tscs"
        change = 2 if intervention == "sham" else 10
        rows.extend(
            [
                _row(
                    patient_id=patient_id,
                    intervention_group=intervention,
                    assessment_stage="interim",
                    target_field="lems",
                    value="30",
                    source_cell=f"A{index}",
                ),
                _row(
                    patient_id=patient_id,
                    intervention_group=intervention,
                    assessment_stage="followup",
                    target_field="lems",
                    value=str(30 + change),
                    source_cell=f"B{index}",
                ),
            ]
        )
    path = _write_rows(tmp_path / "normalized.csv", rows)

    result = evaluate(path, seed=19)
    lems = next(item for item in result["outcomes"] if item["outcome"] == "lems")

    assert result["patient_overlap_between_splits"] == 0
    assert result["intervention_arms_kept_separate_for_mean_change"] is True
    assert lems["training_mean_followup_change_by_intervention"]["sham"][
        "mean_change"
    ] == 2
    assert lems["training_mean_followup_change_by_intervention"]["tscs"][
        "mean_change"
    ] == 10
    assert lems["mean_change_forecast"]["mae"] == 0
