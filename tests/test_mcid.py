"""Focused tests for M2-2 SCI MCID comparisons.

Prior-band formula tests use explicitly labeled synthetic fixture values only.
They do not establish clinical evidence or observation noise.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from src.clinical.mcid import (
    SCI_MCID,
    build_day1_80_prior_band,
    compare_sci_mcid,
    convert_10mwt_seconds_to_speed,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_REGISTRY = PROJECT_ROOT / "docs" / "evidence_registry.json"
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


def test_6mwt_zero_is_ambiguous_until_noncompletion_status_is_confirmed() -> None:
    result = compare_sci_mcid(
        "6MWT", 0.0, 45.8, patient_id="SYNTH_6MWT_ZERO", unit="meters"
    )
    assert result.status == "ambiguous_zero"
    assert result.meaningful_change is False
    assert "non-completion" in result.limitation

    with pytest.raises(ValueError, match="cannot be negative"):
        compare_sci_mcid("6MWT", -1.0, 45.8, unit="meters")


def test_day1_prior_band_requires_independent_supported_evidence() -> None:
    unavailable = build_day1_80_prior_band(
        4.0,
        2.0,
        evidence_status="unverified",
    )
    assert unavailable.status == "unavailable"
    assert unavailable.lower_80 is None
    assert unavailable.upper_80 is None
    assert "registry record" in unavailable.limitation

    # Caller-supplied DOI text and evidence labels must never open the gate.
    fixture = build_day1_80_prior_band(
        4.0,
        2.0,
        source_dois=("synthetic-test-only",),
        evidence_status="independently_supported",
        outcome="lems",
    )
    assert fixture.status == "unavailable"
    assert fixture.lower_80 is None
    assert "cannot establish evidence eligibility" in fixture.limitation


def test_day1_band_cannot_be_enabled_by_caller_supplied_parameters_or_registry(tmp_path: Path) -> None:
    result = build_day1_80_prior_band(
        999.0, 888.0, source_dois=("fake-doi",),
        evidence_status="independently_supported", outcome="lems",
        evidence_record_id="caller-created:lems",
    )
    assert result.status == "unavailable"
    assert result.mean_gain is None
    assert result.source_dois == ()


def test_day1_prior_band_rejects_ineligible_registry_record() -> None:
    result = build_day1_80_prior_band(
        outcome="lems", evidence_record_id="exostim:tscs:lems:followup",
    )
    assert result.status == "unavailable"
    assert result.mean_gain is None
    assert "not an independent" in result.limitation


@pytest.mark.parametrize("outcome", ["lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii"])
def test_current_registry_has_no_eligible_independent_continuous_prior(outcome: str) -> None:
    import json

    registry = json.loads(EVIDENCE_REGISTRY.read_text(encoding="utf-8"))
    eligible = [
        row for row in registry["numeric_evidence_records"]
        if row.get("outcome") == outcome
        and row.get("forecast_prior_eligible") is True
        and row.get("independent_of_evaluation") is True
        and row.get("ordinal") is False
    ]
    assert eligible == []


def test_day1_prior_band_rejects_ordinal_outcome_without_eligible_record() -> None:
    ordinal = build_day1_80_prior_band(
        3.0, 2.0, source_dois=("doi:synthetic",),
        evidence_status="independently_supported", outcome="wisci_ii",
    )
    assert ordinal.status == "unavailable"
    assert ordinal.lower_80 is None
    assert "No registry record" in ordinal.limitation
