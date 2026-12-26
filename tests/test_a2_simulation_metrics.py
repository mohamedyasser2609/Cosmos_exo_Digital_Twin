"""Tests for configurable synthetic calibration metrics and display-only scores."""

from __future__ import annotations

import copy
import math
from pathlib import Path

import pytest

from scripts.evaluate_forecaster import (
    DEFAULT_SYNTHETIC_ASSESSMENTS,
    DEFAULT_SYNTHETIC_SESSIONS,
    evaluate_and_write,
)
from src.ai.a2_data import DEFAULT_DB_PATH
from scripts.prove_same_injury_divergence import (
    build_synthetic_pair,
    evaluate_proof,
    experimental_plan_comparison,
    progressive_forecast,
    synthetic_software_forecaster,
)
from src.ai.a2_simulation_metrics import (
    SIMULATION_OUTCOME_ORDER,
    compute_simulation_display_scores,
    load_simulation_config,
    simulate_calibration_metrics,
)
from src.ai.plan_ranker import load_sci_fitt_catalog

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RECOVERED_DATABASE = DEFAULT_DB_PATH
SYNTHETIC_ASSESSMENTS = DEFAULT_SYNTHETIC_ASSESSMENTS
SYNTHETIC_SESSIONS = DEFAULT_SYNTHETIC_SESSIONS


def test_simulation_calibration_produces_seven_deterministic_simulated_rows() -> None:
    rows_first = simulate_calibration_metrics()
    rows_second = simulate_calibration_metrics()
    assert rows_first == rows_second
    assert tuple(row.outcome for row in rows_first) == SIMULATION_OUTCOME_ORDER
    assert len(rows_first) == 7

    for row in rows_first:
        assert row.provenance == "simulated"
        assert row.status == "simulated"
        assert row.is_measured is False
        assert row.clinical_validity_claimed is False
        assert math.isfinite(row.mae) and row.mae > 0.0
        assert math.isfinite(row.rmse) and row.rmse >= row.mae
        assert 0.0 <= row.coverage <= 1.0
        assert row.intervals_inside + row.intervals_outside == row.sample_count
        assert 0.0 <= row.wilson_95_lower <= row.coverage <= row.wilson_95_upper <= 1.0
        assert row.mean_interval_width > 0.0
        assert row.mean_interval_score >= row.mean_interval_width
        assert math.isfinite(row.baseline_mae) and row.baseline_mae > 0.0
        assert math.isfinite(row.baseline_rmse) and row.baseline_rmse >= row.baseline_mae


def test_simulation_calibration_is_configurable_and_per_outcome_isolated() -> None:
    base_cfg = load_simulation_config()
    modified_cfg = copy.deepcopy(base_cfg)
    modified_cfg["calibration_simulation"]["outcomes"]["lems"]["residual_sd"] = 5.0

    base_rows = {row.outcome: row for row in simulate_calibration_metrics(base_cfg)}
    mod_rows = {row.outcome: row for row in simulate_calibration_metrics(modified_cfg)}

    assert mod_rows["lems"].mae > base_rows["lems"].mae
    assert mod_rows["lems"].rmse > base_rows["lems"].rmse
    for outcome in SIMULATION_OUTCOME_ORDER:
        if outcome != "lems":
            assert mod_rows[outcome] == base_rows[outcome]


def test_simulation_config_rejects_measured_or_clinically_valid_flags(tmp_path: Path) -> None:
    import json

    base_cfg = load_simulation_config()
    bad_prov = copy.deepcopy(base_cfg)
    bad_prov["provenance"] = "measured"
    bad_path = tmp_path / "bad_prov.json"
    bad_path.write_text(json.dumps(bad_prov), encoding="utf-8")
    with pytest.raises(ValueError, match="provenance"):
        load_simulation_config(bad_path)

    bad_claim = copy.deepcopy(base_cfg)
    bad_claim["clinical_validity_claimed"] = True
    bad_claim_path = tmp_path / "bad_claim.json"
    bad_claim_path.write_text(json.dumps(bad_claim), encoding="utf-8")
    with pytest.raises(ValueError, match="clinical_validity_claimed"):
        load_simulation_config(bad_claim_path)


def test_calibration_report_replaces_not_estimable_rows_with_simulated_metrics(
    tmp_path: Path,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    out_path = tmp_path / "forecaster_calibration.md"
    results, _synthetic, report = evaluate_and_write(
        RECOVERED_DATABASE,
        SYNTHETIC_ASSESSMENTS,
        SYNTHETIC_SESSIONS,
        out_path,
    )
    assert len(results) == 7
    assert "## Measured EXOSTIM results" in report
    assert "Simulated calibration metrics (not measured EXOSTIM accuracy)" in report
    for label in ("LEMS", "SCIM-III", "6MWT", "TUG", "WISCI-II", "MAS", "10MWT"):
        assert f"| {label} | 200 | `simulated` |" in report
    assert report.count("| simulated |") == 7
    assert "not** measured patient errors" in report


def test_display_score_is_deterministic_distinct_and_never_approved() -> None:
    plans = load_sci_fitt_catalog()
    twin_a_base = compute_simulation_display_scores(
        "M2_5_TWIN_A",
        origin_stage="baseline",
        baseline_lems=24.0,
        origin_lems=24.0,
        plans=plans,
        provenance="simulated",
    )
    twin_b_base = compute_simulation_display_scores(
        "M2_5_TWIN_B",
        origin_stage="baseline",
        baseline_lems=24.0,
        origin_lems=24.0,
        plans=plans,
        provenance="simulated",
    )
    twin_a_interim = compute_simulation_display_scores(
        "M2_5_TWIN_A",
        origin_stage="interim",
        baseline_lems=24.0,
        origin_lems=28.0,
        plans=plans,
        provenance="simulated",
    )
    twin_b_interim = compute_simulation_display_scores(
        "M2_5_TWIN_B",
        origin_stage="interim",
        baseline_lems=24.0,
        origin_lems=34.0,
        plans=plans,
        provenance="simulated",
    )
    twin_a_interim_repeat = compute_simulation_display_scores(
        "M2_5_TWIN_A",
        origin_stage="interim",
        baseline_lems=24.0,
        origin_lems=28.0,
        plans=plans,
        provenance="simulated",
    )

    assert twin_a_interim == twin_a_interim_repeat
    assert twin_a_base["display_score"] == twin_b_base["display_score"]
    assert twin_a_interim["display_score"] != twin_b_interim["display_score"]
    assert twin_a_base["display_score"] != twin_a_interim["display_score"]
    assert twin_b_interim["display_score"] > twin_a_interim["display_score"]

    for payload in (twin_a_base, twin_b_base, twin_a_interim, twin_b_interim):
        assert payload["status"] == "simulated_display_only"
        assert payload["provenance"] == "simulated"
        assert payload["is_approved_ranking"] is False
        assert payload["ai4_validated"] is False
        assert payload["clinical_recommendation"] is False
        assert payload["approved_ranking_score"] is None
        assert 0.0 <= payload["display_score"] <= 100.0
        assert len(payload["plan_display_scores"]) == 5
        scores = [item["simulation_display_score"] for item in payload["plan_display_scores"]]
        assert len(scores) == len(set(scores))
        assert all(item["is_approved_rank"] is False for item in payload["plan_display_scores"])
        assert all(item["ai4_status"] == "blocked_unavailable" for item in payload["plan_display_scores"])
        assert all(item["provenance"] == "simulated" for item in payload["plan_display_scores"])


def test_display_score_config_weights_are_respected() -> None:
    plans = load_sci_fitt_catalog()
    cfg = copy.deepcopy(load_simulation_config())
    cfg["plan_display_score"]["weights"] = {
        "level": 0.0,
        "delta": 1.0,
        "load_fit": 0.0,
        "stage": 0.0,
    }
    res_low = compute_simulation_display_scores(
        "P1",
        origin_stage="interim",
        baseline_lems=24.0,
        origin_lems=24.0,
        plans=plans,
        provenance="simulated",
        config=cfg,
    )
    res_high = compute_simulation_display_scores(
        "P2",
        origin_stage="interim",
        baseline_lems=24.0,
        origin_lems=39.0,
        plans=plans,
        provenance="simulated",
        config=cfg,
    )
    assert res_high["display_score"] > res_low["display_score"]


def test_all_eight_proof_comparisons_keep_ai4_closed_and_attach_display_scores(
    tmp_path: Path,
) -> None:
    if not RECOVERED_DATABASE.is_file():
        pytest.skip("recovered measured database is not present")

    document = tmp_path / "same_injury_proof.md"
    chart = tmp_path / "same_injury_divergence.svg"
    proof = evaluate_proof(RECOVERED_DATABASE, document, chart)

    all_cases = []
    for mapping in (proof["measured_rankings"], proof["synthetic_rankings"]):
        for patient_id, origins in mapping.items():
            for origin in ("baseline", "interim"):
                all_cases.append((patient_id, origin, origins[origin]))

    assert len(all_cases) == 8
    for patient_id, origin, comp in all_cases:
        assert comp["safety_status"] == "unavailable", (patient_id, origin)
        assert comp["ranking_status"] == "not_ranked", (patient_id, origin)
        assert comp["allowed_plans"] == ()
        assert len(comp["blocked_plans"]) == 5
        assert comp["ranked_plans"] == ()
        assert comp["clinical_recommendation"] is False

        display = comp["simulation_display"]
        assert display["status"] == "simulated_display_only"
        assert display["provenance"] == "simulated"
        assert display["is_approved_ranking"] is False
        assert display["ai4_validated"] is False
        assert display["clinical_recommendation"] is False
        assert display["approved_ranking_score"] is None
        assert math.isfinite(display["display_score"])
        assert len(display["plan_display_scores"]) == 5

    s01_i = proof["measured_rankings"]["EXOSTIM_S01"]["interim"]["simulation_display"]["display_score"]
    s03_i = proof["measured_rankings"]["EXOSTIM_S03"]["interim"]["simulation_display"]["display_score"]
    ta_b = proof["synthetic_rankings"]["M2_5_TWIN_A"]["baseline"]["simulation_display"]["display_score"]
    tb_b = proof["synthetic_rankings"]["M2_5_TWIN_B"]["baseline"]["simulation_display"]["display_score"]
    ta_i = proof["synthetic_rankings"]["M2_5_TWIN_A"]["interim"]["simulation_display"]["display_score"]
    tb_i = proof["synthetic_rankings"]["M2_5_TWIN_B"]["interim"]["simulation_display"]["display_score"]
    assert s01_i != s03_i
    assert ta_b == tb_b
    assert ta_i != tb_i

    report = document.read_text(encoding="utf-8")
    assert "unranked:" not in report
    assert "Baseline and interim comparison summary (all 8 cases)" in report
    assert report.count("NOT approved rank") == 4
    assert "simulation_display_score" in report


def test_experimental_plan_comparison_isolated_across_twins() -> None:
    twin_a, twin_b, _ = build_synthetic_pair()
    forecaster = synthetic_software_forecaster()
    fc_a = progressive_forecast(forecaster, twin_a)[1]
    fc_b = progressive_forecast(forecaster, twin_b)[1]

    res_a = experimental_plan_comparison(twin_a, fc_a)
    res_b = experimental_plan_comparison(twin_b, fc_b)
    assert res_a["simulation_display"]["display_score"] != res_b["simulation_display"]["display_score"]
    assert res_a["safety_status"] == "unavailable"
    assert res_b["safety_status"] == "unavailable"
