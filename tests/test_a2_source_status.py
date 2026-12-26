from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from src.ai.a2_data import A2DataLoader
from src.ai.a2_preparation import A2DataPreparer
from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    ExostimSourceStatusOverlay,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECOVERED_DATABASE = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "exo_digital_twin.db"
)


@pytest.fixture
def exostim_overlay() -> ExostimSourceStatusOverlay:
    if not DEFAULT_EXOSTIM_WORKBOOK.is_file():
        pytest.skip("EXOSTIM source workbook is not present")
    return ExostimSourceStatusOverlay.from_workbook()


def test_workbook_status_overlay_maps_patient_stage_and_outcome(
    exostim_overlay: ExostimSourceStatusOverlay,
) -> None:
    assert len(exostim_overlay.entries) == 567
    counts = Counter(
        entry.source_status for entry in exostim_overlay.entries.values()
    )
    assert counts == {
        "observed": 423,
        "non_completion": 123,
        "last_result_carry_forward": 21,
    }

    non_completion = exostim_overlay.get(
        "EXOSTIM_S01", "baseline", "walk_10m_speed_ms"
    )
    carried_forward = exostim_overlay.get(
        "EXOSTIM_S03", "followup", "lems"
    )
    observed = exostim_overlay.get("EXOSTIM_S01", "baseline", "lems")

    assert non_completion is not None
    assert non_completion.source_status == "non_completion"
    assert non_completion.source_cell == "AE8"
    assert carried_forward is not None
    assert carried_forward.source_status == "last_result_carry_forward"
    assert carried_forward.source_cell == "M10"
    assert observed is not None
    assert observed.source_status == "observed"
    assert observed.source_cell == "K8"
    assert observed.expected_processed_value == 24.0


def test_preparation_preserves_source_status_and_excludes_ineligible_values(
    exostim_overlay: ExostimSourceStatusOverlay,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    preparer = A2DataPreparer(
        A2DataLoader(RECOVERED_DATABASE),
        source_status_overlay=exostim_overlay,
    )
    s01 = preparer.prepare_patient("EXOSTIM_S01")
    s03 = preparer.prepare_patient("EXOSTIM_S03")

    s01_baseline = next(
        assessment
        for assessment in s01.assessments
        if assessment.record["assessment_stage"] == "baseline"
    )
    assert s01_baseline.measurements["lems"].source_status == "observed"
    assert s01_baseline.measurements["lems"].eligible_for_forecast
    assert (
        s01_baseline.measurements["walk_10m_speed_ms"].source_status
        == "non_completion"
    )
    assert not s01_baseline.measurements["walk_10m_speed_ms"].eligible_for_forecast
    assert s01_baseline.measurements["walk_10m_speed_ms"].value == 0.0
    for field in ("walk_6m_dist_m", "tug_sec"):
        assert s01_baseline.measurements[field].source_status == "non_completion"
        assert not s01_baseline.measurements[field].eligible_for_forecast

    s03_followup = next(
        assessment
        for assessment in s03.assessments
        if assessment.record["assessment_stage"] == "followup"
    )
    lems = s03_followup.measurements["lems"]
    assert lems.source_status == "last_result_carry_forward"
    assert lems.status == "source_last_result_carry_forward"
    assert not lems.eligible_for_forecast
    assert not lems.eligible_for_pipeline_demo


def test_carried_forward_status_is_preserved_when_processed_value_differs(
    exostim_overlay: ExostimSourceStatusOverlay,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    patient = A2DataPreparer(
        A2DataLoader(RECOVERED_DATABASE),
        source_status_overlay=exostim_overlay,
    ).prepare_patient("EXOSTIM_S14")
    followup = next(
        assessment
        for assessment in patient.assessments
        if assessment.record["assessment_stage"] == "followup"
    )
    measurement = followup.measurements["walk_10m_speed_ms"]

    assert measurement.source_status == "last_result_carry_forward"
    assert measurement.status == "source_last_result_carry_forward"
    assert any(
        flag.code == "source_measurement_value_mismatch"
        for flag in measurement.flags
    )


def test_unmarked_10mwt_value_mismatch_is_not_reclassified_as_noncompletion(
    exostim_overlay: ExostimSourceStatusOverlay,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    patient = A2DataPreparer(
        A2DataLoader(RECOVERED_DATABASE),
        source_status_overlay=exostim_overlay,
    ).prepare_patient("EXOSTIM_S07")
    baseline = next(
        assessment
        for assessment in patient.assessments
        if assessment.record["assessment_stage"] == "baseline"
    )
    measurement = baseline.measurements["walk_10m_speed_ms"]

    assert measurement.source_status == "observed"
    assert measurement.status == "source_mapping_mismatch"
    assert not measurement.eligible_for_forecast
