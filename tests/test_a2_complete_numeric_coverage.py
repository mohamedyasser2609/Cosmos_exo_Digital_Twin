"""Complete numeric-coverage audit tests across every A2 module."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from scripts.audit_a2_numeric_coverage import CONTINUOUS_OUTCOMES, run_audit
from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
from src.ai.a2_evaluation import evaluate_simulated_lopo_matrix
from src.ai.a2_service import A2Service
from src.ai.forecaster import PatientIsolatedForecaster
from src.ai.plan_ranker import SafetyContext, SciPlanRanker
from src.clinical.mcid import build_day1_80_prior_band_with_fallback


def _has_populated_db() -> bool:
    return DEFAULT_DB_PATH.is_file() and DEFAULT_DB_PATH.stat().st_size > 0


def test_day1_fallback_covers_all_five_continuous_outcomes_without_weakening_gate() -> None:
    for outcome in CONTINUOUS_OUTCOMES:
        band = build_day1_80_prior_band_with_fallback(outcome)
        assert band["status"] == "available_simulated_fallback"
        assert band["evidence_gate_status"] == "unavailable"
        assert band["provenance"] == "simulated"
        assert band["parameter_provenance"] == "prototype_assumption"
        assert band["is_measured"] is False
        assert band["is_simulated"] is True
        assert band["clinical_validity_claimed"] is False
        assert math.isfinite(band["mean_gain"])
        assert math.isfinite(band["sd_gain"]) and band["sd_gain"] > 0.0
        assert band["lower_80"] <= band["mean_gain"] <= band["upper_80"]

    with pytest.raises(ValueError, match="continuous"):
        build_day1_80_prior_band_with_fallback("wisci_ii")


def test_simulated_lopo_covers_all_seven_outcomes_and_uses_measured_targets_first() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    loader = A2DataLoader(DEFAULT_DB_PATH)
    service = A2Service(loader)
    patients = tuple(
        service._preparer.prepare_loaded_patient(loader.load_patient(pid))
        for pid in loader.list_measured_sci_patient_ids()
    )
    rows_a = evaluate_simulated_lopo_matrix(patients)
    rows_b = evaluate_simulated_lopo_matrix(patients)
    assert rows_a == rows_b
    assert len(rows_a) == 7

    by_outcome = {row.outcome: row for row in rows_a}
    assert by_outcome["lems"].measured_targets_used == 24
    assert by_outcome["lems"].simulated_targets_used == 3
    for row in rows_a:
        assert row.patients_evaluated == 27
        assert row.measured_targets_used + row.simulated_targets_used == 27
        assert row.measured_anchors_used + row.simulated_anchors_used == 27
        assert row.provenance == "simulated"
        assert row.is_measured is False
        assert row.patient_level_isolation is True
        assert row.cross_patient_training_used is False
        assert row.clinical_validity_claimed is False
        assert math.isfinite(row.mae) and row.mae >= 0.0
        assert math.isfinite(row.rmse) and row.rmse >= row.mae
        assert 0.0 <= row.coverage <= 1.0
        assert row.intervals_inside + row.intervals_outside == 27
        assert 0.0 <= row.wilson_95_lower <= row.coverage <= row.wilson_95_upper <= 1.0


def test_service_forecast_and_rank_attach_labeled_fallbacks_without_bypassing_ai4() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    service = A2Service(A2DataLoader(DEFAULT_DB_PATH))
    fc = service.forecast("EXOSTIM_S01", "lems")
    assert fc["status"] == "unavailable"
    assert fc["point_estimate"] is None
    fb = fc["simulation_fallback"]
    assert fb["status"] == "simulated_display_only"
    assert fb["provenance"] == "prototype_assumption"
    assert fb["ci_lower_80"] <= fb["predicted_mean"] <= fb["ci_upper_80"]

    rank = service.rank_sci_plans("EXOSTIM_S01")
    assert rank["safety_status"] == "unavailable"
    assert rank["ranking_status"] == "blocked"
    assert rank["clinical_recommendation"] is False
    display = rank["simulation_display"]
    assert display["is_approved_ranking"] is False
    assert display["approved_ranking_score"] is None
    assert len(display["plan_display_scores"]) == 5
    assert all(0.0 <= p["simulation_display_score"] <= 100.0 for p in display["plan_display_scores"])

    # Direct SciPlanRanker call with incomplete context also carries display scores
    direct = SciPlanRanker().rank(
        SafetyContext(
            patient_id="SYNTH_TEST",
            profile={},
            latest_assessment={"lems": 22.0},
            gait_metrics=None,
            telemetry=None,
            forecast_history=None,
            provenance="simulated",
            complete=False,
        )
    )
    assert direct.safety_status == "unavailable"
    assert direct.ranking_status == "blocked"
    assert direct.simulation_display is not None
    assert len(direct.simulation_display["plan_display_scores"]) == 5


def test_simulated_session_progress_carries_1200_finite_fallbacks() -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    forecaster = PatientIsolatedForecaster()
    count = 0
    for patient_no in range(16, 31):
        res = forecaster.forecast_simulated_progress(f"SIM_P{patient_no:03d}")
        assert res["forecast_status"] == "unavailable"
        for origin in res["session_origins"]:
            for fc in origin["forecasts"]:
                assert fc["status"] == "unavailable"
                assert fc["predicted_mean"] is None
                fb = fc["simulation_fallback"]
                assert fb["provenance"] == "simulated"
                assert fb["status"] == "simulated_display_only"
                assert 0.0 <= fb["ci_lower_80"] <= fb["predicted_mean"] <= fb["ci_upper_80"] <= 2.0
                count += 1
    assert count == 1200


def test_complete_numeric_coverage_audit_reports_zero_missing_display_results(
    tmp_path: Path,
) -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    payload = run_audit(
        database=DEFAULT_DB_PATH,
        json_out=tmp_path / "audit.json",
        md_out=tmp_path / "audit.md",
        proof_doc_out=tmp_path / "proof.md",
        proof_chart_out=tmp_path / "proof.svg",
    )
    assert payload["audit_metadata"]["ai4_bypassed"] is False
    assert payload["audit_metadata"]["cross_patient_reads"] == 0
    assert payload["remaining_missing_outputs"]["missing_numeric_display_results_count"] == 0
    assert payload["simulated_outputs"]["forecasts_4w_numeric"] == "294 / 294"
    assert payload["simulated_outputs"]["forecasts_4w_and_8w_numeric"] == "588 / 588"
    assert payload["simulated_outputs"]["simulated_session_horizons_numeric"] == "1200 / 1200"
    assert payload["simulated_outputs"]["day1_continuous_bands_global"] == "5 / 5"
    assert payload["simulated_outputs"]["day1_continuous_bands_per_patient"] == "210 / 210"
    assert payload["simulated_outputs"]["calibration_metrics_mae_rmse_coverage"] == "7 / 7"
    assert payload["simulated_outputs"]["lopo_simulated_metrics_all_outcomes"] == "7 / 7"
    assert payload["simulated_outputs"]["plan_display_scores_all_patients"] == "210 / 210"
    assert payload["simulated_outputs"]["same_injury_forecasts_numeric"] == "8 / 8"
    assert payload["simulated_outputs"]["same_injury_comparison_display_scores"] == "8 / 8"
    assert payload["simulated_outputs"]["same_injury_plan_display_scores"] == "40 / 40"
    assert payload["safety_blocked_recommendations"]["ai4_blocked_patients"] == 42
    assert payload["safety_blocked_recommendations"]["ai4_blocked_plan_instances"] == 210
    assert payload["safety_blocked_recommendations"]["clinical_recommendations_emitted_without_ai4"] == 0

    md = (tmp_path / "audit.md").read_text(encoding="utf-8")
    assert "## 1. Measured Outputs" in md
    assert "## 2. Simulated Outputs" in md
    assert "## 3. Safety-Blocked Recommendations" in md
    assert "## 4. Remaining Missing Outputs" in md


def test_audit_custom_output_paths_prevent_writes_to_docs(tmp_path: Path) -> None:
    if not _has_populated_db():
        pytest.skip("populated database not present")

    docs_proof = Path(__file__).resolve().parents[1] / "docs" / "same_injury_proof.md"
    docs_chart = Path(__file__).resolve().parents[1] / "docs" / "same_injury_divergence.svg"
    proof_mtime_before = docs_proof.stat().st_mtime_ns if docs_proof.exists() else None
    chart_mtime_before = docs_chart.stat().st_mtime_ns if docs_chart.exists() else None

    out_dir = tmp_path / "custom_out"
    run_audit(
        database=DEFAULT_DB_PATH,
        json_out=out_dir / "audit.json",
        md_out=out_dir / "audit.md",
    )

    assert (out_dir / "audit.json").is_file()
    assert (out_dir / "audit.md").is_file()
    assert (out_dir / "same_injury_proof.md").is_file()
    assert (out_dir / "same_injury_divergence.svg").is_file()
    assert (docs_proof.stat().st_mtime_ns if docs_proof.exists() else None) == proof_mtime_before
    assert (docs_chart.stat().st_mtime_ns if docs_chart.exists() else None) == chart_mtime_before
