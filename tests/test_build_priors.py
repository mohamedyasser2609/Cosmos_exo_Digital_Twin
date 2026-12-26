"""Tests for M2-1 SCI-only clean evidence registry and priors pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.ai.a2_data import DEFAULT_DB_PATH
from src.ai.build_priors import (
    AIS_GRADES,
    DEFAULT_PRIORS_OUTPUT,
    SCI_OUTCOMES,
    build_clean_priors,
    load_active_reviewed_evidence,
    load_clean_priors,
    lookup_keyed_prior,
)


def test_priors_clean_json_exists_and_contains_safe_offline_registry(
    tmp_path: Path,
) -> None:
    assert DEFAULT_PRIORS_OUTPUT.is_file()
    from src.ai.build_priors import DEFAULT_EXOSTIM_ARM_JSON, DEFAULT_SCI_EVIDENCE_CSV
    missing = [path for path in (DEFAULT_EXOSTIM_ARM_JSON, DEFAULT_SCI_EVIDENCE_CSV) if not path.is_file()]
    if missing:
        pytest.skip("priors rebuild not verifiable: required source input(s) unavailable: " + ", ".join(str(path) for path in missing))
    persisted = load_clean_priors(DEFAULT_PRIORS_OUTPUT)
    rebuilt = build_clean_priors()

    assert persisted["keyed_priors"] == rebuilt["keyed_priors"]
    assert (
        persisted["independent_evidence_registry"]
        == rebuilt["independent_evidence_registry"]
    )
    assert persisted["active_prior_count"] > 0
    assert len(persisted["numeric_priors"]) == 13
    assert persisted["forecast_model_prior_count"] == 0
    exostim_summary = persisted["exostim_descriptive_by_ais_and_arm"]
    assert exostim_summary.get("independent_prior_eligible", False) is False
    if not exostim_summary["available"]:
        assert exostim_summary.get("subgroups", {}) == {}


def test_priors_rebuild_source_availability_is_explicit() -> None:
    from src.ai.build_priors import DEFAULT_EXOSTIM_ARM_JSON, DEFAULT_SCI_EVIDENCE_CSV
    missing = [path for path in (DEFAULT_EXOSTIM_ARM_JSON, DEFAULT_SCI_EVIDENCE_CSV) if not path.is_file()]
    if missing:
        pytest.skip("rebuild comparison not performed because source input(s) are unavailable: " + ", ".join(str(path) for path in missing))
    rebuilt = build_clean_priors()
    assert rebuilt["keyed_priors"]


def test_priors_clean_excludes_stroke_and_simulated_and_never_fabricates() -> None:
    priors = load_clean_priors(DEFAULT_PRIORS_OUTPUT)

    assert priors["condition"] == "sci"
    assert priors["stroke_pooling_excluded"] is True
    assert priors["simulated_data_excluded"] is True
    assert priors["clinical_validity_claimed"] is False
    assert priors["active_prior_count"] > 0
    assert priors["active_reviewed_model_evidence"] == {}
    assert load_active_reviewed_evidence(DEFAULT_PRIORS_OUTPUT) == {}
    numeric = priors["numeric_priors"]
    for outcome in ("lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "wisci_ii", "scim_iii"):
        entry = numeric.get(f"tscs|{outcome}")
        assert entry is not None
        assert all(entry[key] is not None for key in ("mean_gain", "sd_gain", "n", "source_dois"))
        assert entry["provenance"] == "published_aggregate"
        assert entry["independent_prior_eligible"] is False
    assert numeric["tscs|tug_sec"]["source_kind"].startswith("source-status-filtered")
    assert not any(key.startswith("prototype|") for key in numeric)
    assert priors["literature_outcome_discovery_dois"]

    lit = priors["sci_literature_audit"]
    assert lit.get("usable_for_numeric_priors", False) is False
    assert lit["excluded_mixed_stroke_and_sci_rows"] >= 0
    assert lit["excluded_other_rows"] >= 0


def test_priors_clean_retains_independent_hank_record_separately() -> None:
    priors = load_clean_priors(DEFAULT_PRIORS_OUTPUT)
    records = priors["independent_evidence_registry"]["records"]
    assert len(records) == 1
    hank = records[0]
    assert hank["source"]["doi"] == "10.1186/s12984-023-01158-z"
    assert hank["source"]["correction_doi"] == "10.1186/s12984-023-01281-x"
    assert hank["a2_use"]["active_prior_eligible"] is False
    assert hank["a2_use"]["kept_separate_from_exostim"] is True


def test_keyed_priors_cover_sci_ais_outcome_plan_with_demo_priors() -> None:
    priors = load_clean_priors(DEFAULT_PRIORS_OUTPUT)
    assert priors["keyed_prior_slot_count"] == len(AIS_GRADES) * len(SCI_OUTCOMES) * 5
    assert len(priors["keyed_priors"]) == 70

    slot = lookup_keyed_prior(
        priors, ais_grade="D", outcome="wisci_ii", plan_id="SCI_PLAN_04"
    )
    assert slot["status"] == "unavailable"
    assert slot["active_prior_eligible"] is False
    assert slot["prior_mean"] is None
    assert slot["observation_noise_variance"] is None
    assert "10.1186/s12984-023-01158-z" in slot["related_independent_dois"]

    with pytest.raises(ValueError, match="SCI-only"):
        lookup_keyed_prior(
            priors,
            ais_grade="D",
            outcome="lems",
            plan_id="SCI_PLAN_01",
            condition="stroke",
        )


def test_exostim_descriptive_summaries_are_source_filtered_and_non_independent() -> None:
    if not DEFAULT_DB_PATH.is_file() or DEFAULT_DB_PATH.stat().st_size == 0:
        pytest.skip("populated database not present")

    from src.ai.a2_source_status import DEFAULT_EXOSTIM_WORKBOOK

    if not DEFAULT_EXOSTIM_WORKBOOK.is_file():
        pytest.skip("EXOSTIM source workbook not present")

    priors = build_clean_priors()
    desc = priors["exostim_descriptive_by_ais_and_arm"]
    assert desc["available"] is True
    assert desc["source_status_filtered"] is True
    assert desc["descriptive_only"] is True
    assert desc["independent_prior_eligible"] is False
    assert desc["overlaps_evaluation_cohort"] is True

    subgroups = desc["subgroups"]
    assert set(subgroups) == {
        "ais_C_sham",
        "ais_C_tscs",
        "ais_D_sham",
        "ais_D_tscs",
    }
    assert sum(group["patient_count"] for group in subgroups.values()) == 27
    # Carried-forward S03/S14/S21 follow-ups are excluded -> 24 baseline_to_followup LEMS pairs
    total_lems_fu_pairs = sum(
        group["outcomes"]["lems"]["baseline_to_followup"]["eligible_pairs_n"]
        for group in subgroups.values()
    )
    assert total_lems_fu_pairs == 24
