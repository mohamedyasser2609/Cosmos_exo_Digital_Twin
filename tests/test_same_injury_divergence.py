"""Tests for M2-5 same-injury divergence proof."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.prove_same_injury_divergence import (
    build_synthetic_pair,
    evaluate_proof,
    experimental_plan_comparison,
    load_measured_pair,
    progressive_forecast,
    synthetic_software_forecaster,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECOVERED_DATABASE = (
    PROJECT_ROOT
    / "external_data"
    / "github_snapshot"
    / "data"
    / "exo_digital_twin.db"
)


def test_s01_and_s03_have_different_interim_forecasts_without_future_leakage() -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    _loader, s01, s03, cohort = load_measured_pair(RECOVERED_DATABASE)
    s03_followup = next(
        assessment
        for assessment in s03.assessments
        if assessment.record["assessment_stage"] == "followup"
    )
    assert (
        s03_followup.measurements["lems"].source_status
        == "last_result_carry_forward"
    )
    assert not s03_followup.measurements["lems"].eligible_for_forecast
    from src.ai.a2_forecaster import A2Forecaster

    forecaster = A2Forecaster()
    s01_records = progressive_forecast(
        forecaster,
        s01,
        training_patients=tuple(
            patient for patient in cohort if patient.patient_id != s01.patient_id
        ),
    )
    s03_records = progressive_forecast(
        forecaster,
        s03,
        training_patients=tuple(
            patient for patient in cohort if patient.patient_id != s03.patient_id
        ),
    )

    assert s01_records[0]["history_stages"] == ("baseline",)
    assert s03_records[0]["history_stages"] == ("baseline",)
    assert s01_records[1]["history_stages"] == ("baseline", "interim")
    assert s03_records[1]["history_stages"] == ("baseline", "interim")
    assert s01_records[0]["status"] == "unavailable"
    assert s03_records[0]["status"] == "unavailable"
    assert s01_records[1]["point_estimate"] is None
    assert s03_records[1]["point_estimate"] is None
    assert s01_records[1]["observed_at_origin"] == pytest.approx(30.0)
    assert s03_records[1]["observed_at_origin"] == pytest.approx(24.0)
    assert s01_records[1]["observed_at_origin"] != s03_records[1]["observed_at_origin"]

    interim_result = s01_records[1]
    comparison = experimental_plan_comparison(s01, interim_result)
    assert comparison["safety_status"] == "unavailable"
    assert comparison["ranking_status"] == "not_ranked"
    assert not comparison["ranked_plans"]
    assert "gait metrics" in (comparison["reason"] or "")
    assert comparison["clinical_recommendation"] is False


def test_synthetic_twin_pair_is_deterministic_and_diverges() -> None:
    twin_a, twin_b, _training = build_synthetic_pair()
    forecaster = synthetic_software_forecaster()

    a_records = progressive_forecast(forecaster, twin_a)
    b_records = progressive_forecast(forecaster, twin_b)

    assert twin_a.profile["patient_id"] != twin_b.profile["patient_id"]
    assert twin_a.profile["source_dataset"] == "deterministic_synthetic_m2_5"
    assert twin_b.profile["source_dataset"] == "deterministic_synthetic_m2_5"
    assert twin_a.profile["provenance"] == twin_b.profile["provenance"] == "simulated"
    assert all(
        assessment.record["provenance"] == "simulated"
        and assessment.provenance_eligibility.provenance == "simulated"
        for patient in (twin_a, twin_b)
        for assessment in patient.assessments
    )
    assert all(
        session.record["provenance"] == "simulated"
        and session.provenance_eligibility.provenance == "simulated"
        for patient in (twin_a, twin_b)
        for session in patient.sessions
    )
    assert a_records[0]["status"] == "available_prototype_assumption"
    assert b_records[0]["status"] == "available_prototype_assumption"
    assert a_records[1]["history_stages"] == ("baseline", "interim")
    assert b_records[1]["history_stages"] == ("baseline", "interim")
    assert a_records[1]["point_estimate"] == pytest.approx(28.0)
    assert b_records[1]["point_estimate"] == pytest.approx(34.0)
    assert a_records[1]["observed_at_origin"] == pytest.approx(28.0)
    assert b_records[1]["observed_at_origin"] == pytest.approx(34.0)
    assert a_records[1]["observed_at_origin"] != b_records[1]["observed_at_origin"]
    assert a_records[1]["status"] == "available_prototype_assumption"
    assert b_records[1]["status"] == "available_prototype_assumption"
    assert a_records[1]["input_provenance"] == "simulated"
    assert b_records[1]["input_provenance"] == "simulated"
    assert all(record["reason_code"] == "clinical_forecasting_requires_measured_sci" for record in (a_records[1], b_records[1]))


def test_changing_synthetic_twin_a_does_not_change_twin_b_forecast() -> None:
    twin_a, twin_b, _training = build_synthetic_pair()
    forecaster = synthetic_software_forecaster()

    before = progressive_forecast(forecaster, twin_b)[1]["observed_at_origin"]
    modified_a = build_synthetic_pair()[0]
    modified_a.assessments[-1].record["lems"] = 50.0
    modified_a.assessments[-2].record["lems"] = 40.0
    after = progressive_forecast(forecaster, twin_b)[1]["observed_at_origin"]

    assert twin_a.patient_id == "M2_5_TWIN_A"
    assert before == pytest.approx(after)
    assert before != 50.0


def test_same_injury_script_generates_report_and_svg(tmp_path: Path) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    document = tmp_path / "same_injury_proof.md"
    chart = tmp_path / "same_injury_divergence.svg"
    proof = evaluate_proof(RECOVERED_DATABASE, document, chart)

    assert document.is_file()
    assert chart.is_file()
    assert "M2-5 Same-Injury Divergence Proof" in document.read_text(
        encoding="utf-8"
    )
    assert "<svg" in chart.read_text(encoding="utf-8")
    assert proof["measured"]["EXOSTIM_S01"][1]["observed_at_origin"] != (
        proof["measured"]["EXOSTIM_S03"][1]["observed_at_origin"]
    )
    assert proof["synthetic"]["M2_5_TWIN_A"][1]["observed_at_origin"] != (
        proof["synthetic"]["M2_5_TWIN_B"][1]["observed_at_origin"]
    )
    assert proof["synthetic"]["M2_5_TWIN_A"][1]["input_provenance"] == "simulated"
    assert not proof["measured_rankings"]["EXOSTIM_S03"]["interim"]["ranked_plans"]


def test_synthetic_evidence_mode_is_separate_from_reviewed_clinical_evidence() -> None:
    forecaster = synthetic_software_forecaster()
    twin_a, twin_b, _training = build_synthetic_pair()
    records = progressive_forecast(forecaster, twin_a)

    assert records[1]["status"] == "available_prototype_assumption"
    assert records[1]["input_provenance"] == "simulated"
    assert records[1]["evidence_refs"] == ()
    assert records[1]["observed_baseline"] == pytest.approx(24.0)
    assert records[1]["observed_at_origin"] == pytest.approx(28.0)
