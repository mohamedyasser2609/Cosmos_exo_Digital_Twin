"""Focused tests for M2-2 SCI MCID comparisons.

Prior-band formula tests use explicitly labeled synthetic fixture values only.
They do not establish clinical evidence or observation noise.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from src.clinical.mcid import (
    SCI_MCID,
    build_day1_80_prior_band,
    compare_sci_mcid,
    convert_10mwt_seconds_to_speed,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCI_ASSESSMENTS = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "processed"
    / "sci_active"
    / "sci_assessments.csv"
)


def _exostim_values(patient_id: str, field: str) -> dict[str, float]:
    if not SCI_ASSESSMENTS.is_file():
        pytest.skip("measured SCI assessment data is not bundled")
    with SCI_ASSESSMENTS.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    patient_rows = {
        row["assessment_stage"]: row
        for row in rows
        if row["patient_id"] == patient_id
        and row["provenance"] == "measured"
        and row["source_dataset"] == "zenodo_10995944_exostim_sci_rct"
    }
    return {
        stage: float(patient_rows[stage][field])
        for stage in ("baseline", "interim", "followup")
    }


def test_sci_mcid_constants_are_science_only_and_scoped() -> None:
    assert SCI_MCID["walk_10m_speed_ms"]["threshold"] == pytest.approx(0.10)
    assert SCI_MCID["walk_10m_speed_ms"]["unit"] == "m/s"
    assert SCI_MCID["walk_6m_dist_m"]["threshold"] == pytest.approx(45.8)
    assert SCI_MCID["walk_6m_dist_m"]["unit"] == "meters"
    assert SCI_MCID["lems"]["threshold"] == pytest.approx(4.0)
    assert SCI_MCID["lems"]["unit"] == "points"


def test_exostim_s01_lems_24_to_34_is_meaningful() -> None:
    values = _exostim_values("EXOSTIM_S01", "lems")
    result = compare_sci_mcid(
        "lems",
        values["baseline"],
        values["followup"],
        patient_id="EXOSTIM_S01",
        unit="points",
    )

    assert result.delta == pytest.approx(10.0)
    assert result.status == "meaningful_improvement"
    assert result.meaningful_change is True
    assert result.unit == "points"
    assert result.direction == "higher_is_better"


def test_exostim_s11_lems_4_to_4_is_no_change_not_claimed_clinical_plateau() -> None:
    values = _exostim_values("EXOSTIM_S11", "lems")
    result = compare_sci_mcid(
        "lems",
        values["baseline"],
        values["followup"],
        patient_id="EXOSTIM_S11",
        unit="points",
    )

    assert result.delta == pytest.approx(0.0)
    assert result.status == "no_change"
    assert result.meaningful_change is False
    assert "not, by itself, a clinical plateau" in result.limitation


def test_delta_below_or_equal_mcid_is_not_meaningful() -> None:
    below = compare_sci_mcid(
        "lems", 20.0, 23.0, patient_id="SYNTH_LOWER", unit="points"
    )
    exact = compare_sci_mcid(
        "lems", 20.0, 24.0, patient_id="SYNTH_EXACT", unit="points"
    )

    assert below.status == "not_meaningful"
    assert below.meaningful_change is False
    assert exact.status == "meaningful_improvement"
    assert exact.meaningful_change is True


def test_10mwt_seconds_must_be_converted_before_mcid_comparison() -> None:
    speed = convert_10mwt_seconds_to_speed(31.0)
    result = compare_sci_mcid(
        "walk_10m_speed_ms",
        10.0 / 40.0,
        speed,
        patient_id="SYNTH_10MWT",
        unit="m/s",
    )

    assert speed == pytest.approx(10.0 / 31.0)
    assert result.unit == "m/s"

    with pytest.raises(ValueError, match="requires unit m/s"):
        compare_sci_mcid(
            "walk_10m_speed_ms",
            40.0,
            31.0,
            patient_id="SYNTH_SECONDS",
            unit="seconds",
        )


def test_10mwt_zero_is_marked_ambiguous_not_a_speed_or_missing_result() -> None:
    result = compare_sci_mcid(
        "walk_10m_speed_ms",
        0.0,
        0.323,
        patient_id="SYNTH_ZERO",
        unit="m/s",
    )

    assert result.status == "ambiguous_zero"
    assert result.meaningful_change is False
    assert "unresolved clinical meaning" in result.limitation


def test_6mwt_exact_mcid_is_meaningful() -> None:
    result = compare_sci_mcid(
        "6MWT",
        100.0,
        145.8,
        patient_id="SYNTH_6MWT",
        unit="meters",
    )

    assert result.delta == pytest.approx(45.8)
    assert result.status == "meaningful_improvement"


def test_day1_prior_band_requires_independent_supported_evidence() -> None:
    unavailable = build_day1_80_prior_band(
        4.0,
        2.0,
        evidence_status="unverified",
    )
    assert unavailable.status == "unavailable"
    assert unavailable.lower_80 is None
    assert unavailable.upper_80 is None
    assert "independently supported" in unavailable.limitation

    # Synthetic only: this exercises the arithmetic formula and is not a
    # clinical prior or observation-noise estimate.
    fixture = build_day1_80_prior_band(
        4.0,
        2.0,
        source_dois=("synthetic-test-only",),
        evidence_status="independently_supported",
    )
    assert fixture.status == "available"
    assert fixture.lower_80 == pytest.approx(1.44)
    assert fixture.upper_80 == pytest.approx(6.56)
    assert "observation noise" in fixture.limitation


def test_day1_prior_band_rejects_missing_or_invalid_sd() -> None:
    with pytest.raises(ValueError, match="finite"):
        build_day1_80_prior_band(
            4.0,
            float("nan"),
            source_dois=("doi:synthetic",),
            evidence_status="independently_supported",
        )
    with pytest.raises(ValueError, match="non-negative"):
        build_day1_80_prior_band(
            4.0,
            -1.0,
            source_dois=("doi:synthetic",),
            evidence_status="independently_supported",
        )
