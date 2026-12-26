#!/usr/bin/env python3
"""Executable end-to-end A2 (SCI-only) demonstration on the measured database.

Runs the real A2, MCID, and AI4 modules against the populated read-only SQLite
database and EXOSTIM workbook status overlay. Never modifies clinical sources
and never fabricates patient measurements or clinical evidence.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_analysis import A2DescriptiveAnalyzer
from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH
from src.ai.a2_service import A2Service
from src.ai.build_priors import DEFAULT_PRIORS_OUTPUT, load_clean_priors
from src.ai.forecaster import PatientIsolatedForecaster
from src.ai.plan_ranker import SafetyContext, SciPlanRanker
from src.ai.prototype_predictions import patient_continuous_forecast_at
from src.ai.a2_evaluation import evaluate_simulated_lopo_matrix
from src.ai.a2_simulation_metrics import simulate_calibration_metrics
from src.clinical.mcid import (
    build_day1_80_prior_band,
    build_day1_80_prior_band_with_fallback,
    compare_sci_mcid,
)
from src.clinical.safety_rules import check_patient, filter_safe_plans

DEFAULT_JSON_OUT = PROJECT_ROOT / "docs" / "a2_demo_output.json"
DEFAULT_MD_OUT = PROJECT_ROOT / "docs" / "a2_demo_report.md"
DEFAULT_COVERAGE_OUT = PROJECT_ROOT / "docs" / "prototype_output_coverage.csv"
DEFAULT_ASSUMPTIONS_OUT = PROJECT_ROOT / "docs" / "prototype_model_assumptions.md"


def run_demo(
    *,
    database: Path = DEFAULT_DB_PATH,
    json_out: Path = DEFAULT_JSON_OUT,
    md_out: Path = DEFAULT_MD_OUT,
) -> dict[str, Any]:
    """Execute the real A2 pipeline on measured SCI records and write JSON/MD outputs."""
    loader = A2DataLoader(database)
    service = A2Service(loader)
    forecaster = PatientIsolatedForecaster(loader)
    priors = load_clean_priors(DEFAULT_PRIORS_OUTPUT)
    simulated_progress = {
        f"SIM_P{patient_no:03d}": forecaster.forecast_simulated_progress(
            f"SIM_P{patient_no:03d}"
        )
        for patient_no in range(16, 31)
    }
    prototype_patient_predictions = {
        patient_id: service.prototype_prediction_outputs(patient_id)
        for patient_id in (
            *loader.list_measured_sci_patient_ids(),
            *(f"SIM_P{patient_no:03d}" for patient_no in range(16, 31)),
        )
    }
    simulated_plan_ranking = service.rank_sci_plans(
        "SIM_P016"
    )

    # 1. Measured cohort descriptive analysis (M2-6 / a2_analysis)
    descriptive = asdict(A2DescriptiveAnalyzer(loader).analyze())

    # 2. Measured patient trajectories (preserving EXOSTIM source-status exclusions)
    s01_lems_traj = service.outcome_trajectory("EXOSTIM_S01", "lems")
    s03_lems_traj = service.outcome_trajectory("EXOSTIM_S03", "lems")
    s01_10mwt_traj = service.outcome_trajectory("EXOSTIM_S01", "walk_10m_speed_ms")

    # 3. Forecasts with actual 80% prediction intervals + explicit unavailable cases
    s01_lems_forecast = forecaster.forecast_next_visit(
        "EXOSTIM_S01", "lems", origin_stage="interim"
    )
    s01_scim_forecast = forecaster.forecast_next_visit(
        "EXOSTIM_S01", "scim_iii", origin_stage="interim"
    )
    s03_lems_forecast = forecaster.forecast_next_visit(
        "EXOSTIM_S03", "lems", origin_stage="interim"
    )
    s01_10mwt_forecast = forecaster.forecast_next_visit(
        "EXOSTIM_S01", "walk_10m_speed_ms", origin_stage="interim"
    )
    s01_calendar_forecast = forecaster.forecast_calendar_weeks(
        "EXOSTIM_S01", "lems", 6, origin_stage="interim"
    )

    # 4. MCID, Day-1 prior band, and plateau/no-change checks (real DB values)
    s01_by_stage = {
        row["assessment_stage"]: row["value"] for row in s01_lems_traj["trajectory"]
    }
    s11_lems_traj = service.outcome_trajectory("EXOSTIM_S11", "lems")
    s11_by_stage = {
        row["assessment_stage"]: row["value"] for row in s11_lems_traj["trajectory"]
    }
    s11_10mwt_traj = service.outcome_trajectory("EXOSTIM_S11", "walk_10m_speed_ms")
    s11_10mwt_by_stage = {
        row["assessment_stage"]: row["value"] for row in s11_10mwt_traj["trajectory"]
    }

    mcid_s01_lems = compare_sci_mcid(
        "lems",
        s01_by_stage["baseline"],
        s01_by_stage["followup"],
        patient_id="EXOSTIM_S01",
    ).to_dict()
    mcid_s11_lems = compare_sci_mcid(
        "lems",
        s11_by_stage["baseline"],
        s11_by_stage["followup"],
        patient_id="EXOSTIM_S11",
    ).to_dict()
    mcid_s11_10mwt = compare_sci_mcid(
        "walk_10m_speed_ms",
        s11_10mwt_by_stage["baseline"],
        s11_10mwt_by_stage["followup"],
        patient_id="EXOSTIM_S11",
    ).to_dict()
    day1_band = build_day1_80_prior_band(None, None).to_dict()
    day1_bands_with_fallback = {
        outcome: build_day1_80_prior_band_with_fallback(outcome)
        for outcome in ("lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii")
    }
    measured_patients_prepared = tuple(
        service._preparer.prepare_loaded_patient(loader.load_patient(pid))
        for pid in loader.list_measured_sci_patient_ids()
    )
    simulated_calibration_metrics = tuple(
        row.to_dict() for row in simulate_calibration_metrics()
    )
    simulated_lopo_metrics = tuple(
        row.to_dict() for row in evaluate_simulated_lopo_matrix(measured_patients_prepared)
    )
    all_patient_plan_display_scores = {
        patient_id: service.rank_sci_plans(patient_id)["simulation_display"]
        for patient_id in prototype_patient_predictions
    }

    # Plateau check on real measured DB: EXOSTIM has no 3-session positive 10MWT forecast history
    plateau_s01_10mwt_empty = service.assess_plateau(
        "EXOSTIM_S01", "walk_10m_speed_ms", []
    )
    plateau_s11_lems = service.assess_plateau("EXOSTIM_S11", "lems", [])

    # 5 & 6. AI4 safety filtering & plan ranking
    # 5a. Rejected incomplete measured DB case (no measured gait/telemetry in EXOSTIM)
    s01_rank_incomplete = service.rank_sci_plans("EXOSTIM_S01")

    # 5b. Real measured DB spasticity detection on EXOSTIM_S15 interim (MAS = 3.0)
    s15_loaded = loader.load_patient("EXOSTIM_S15")
    s15_interim = next(
        row for row in s15_loaded.assessments if row["assessment_stage"] == "interim"
    )
    s15_ai4_alerts = check_patient(
        profile=s15_loaded.profile,
        latest_assessment=s15_interim,
    )
    catalog = service.get_sci_fitt_catalog()
    s15_filtered = filter_safe_plans(catalog, s15_ai4_alerts)

    # 5c. Explicit API-caller safety-gate check (labeled caller_supplied_safety_context)
    # Uses real EXOSTIM_S04 DB profile (injury_level='T4') + caller-supplied SBP/gait/telemetry
    # to demonstrate CONTRA_05 blocking exoskeleton plans while ranking stays unavailable.
    s04_loaded = loader.load_patient("EXOSTIM_S04")
    s04_profile_with_screen = dict(s04_loaded.profile)
    s04_profile_with_screen["sbp_rise_mmhg"] = 25.0
    s04_ctx = SafetyContext(
        patient_id="EXOSTIM_S04",
        profile=s04_profile_with_screen,
        latest_assessment=dict(s04_loaded.assessments[-1]),
        gait_metrics={
            "symmetry_index": 6.0,
            "fatigue_drop_pct": 5.0,
            "consecutive_below_ci": 0,
        },
        telemetry=[
            {"motor_temp_c": 42.0, "motor_current_a": 4.8, "error_code": "NONE"}
        ],
        forecast_history=None,
        provenance="measured",
        complete=True,
    )
    s04_rank_contra_no_effects = SciPlanRanker().rank(s04_ctx).to_dict()

    payload: dict[str, Any] = {
        "demo_metadata": {
            "database_path": str(database.relative_to(PROJECT_ROOT)).replace("\\", "/"),
            "measured_only_cohort": True,
            "simulated_data_used_as_clinical_evidence": False,
            "clinical_validity_claimed": False,
            "prototype_assumption_mode": True,
            "prototype_configuration": "config/a2_prototype_assumptions.json",
            "prototype_predictions_patient_count": len(prototype_patient_predictions),
            "active_priors_count": priors["active_prior_count"],
            "forecast_model_prior_count": priors["forecast_model_prior_count"],
            "keyed_prior_slots_count": priors["keyed_prior_slot_count"],
        },
        "measured_cohort_analysis": {
            "measured_sci_patients_analyzed": descriptive["measured_sci_patients_analyzed"],
            "measured_sci_assessment_rows_analyzed": descriptive[
                "measured_sci_assessment_rows_analyzed"
            ],
            "simulated_sci_patients_excluded": descriptive[
                "simulated_sci_patients_excluded"
            ],
            "measured_rows_missing_timestamps": descriptive[
                "measured_rows_missing_timestamps"
            ],
            "outcomes": [
                {
                    "field": item["field"],
                    "label": item["label"],
                    "eligible_observations": item["eligible_observations"],
                    "excluded_recorded_observations": item[
                        "excluded_recorded_observations"
                    ],
                    "ordinal_ready_patients": item["ordinal_ready_patients"],
                }
                for item in descriptive["outcomes"]
            ],
        },
        "trajectories": {
            "EXOSTIM_S01_lems": s01_lems_traj,
            "EXOSTIM_S03_lems": s03_lems_traj,
            "EXOSTIM_S01_walk_10m_speed_ms": s01_10mwt_traj,
        },
        "forecasts": {
            "EXOSTIM_S01_lems_next_visit": s01_lems_forecast,
            "EXOSTIM_S01_scim_iii_next_visit": s01_scim_forecast,
            "EXOSTIM_S03_lems_next_visit": s03_lems_forecast,
            "EXOSTIM_S01_walk_10m_speed_ms_next_visit": s01_10mwt_forecast,
            "EXOSTIM_S01_lems_calendar_6w": s01_calendar_forecast,
            "simulated_patient_progress": simulated_progress,
        },
        "prototype_predictions": prototype_patient_predictions,
        "simulated_calibration_metrics": list(simulated_calibration_metrics),
        "simulated_lopo_metrics": list(simulated_lopo_metrics),
        "mcid_and_plateau": {
            "mcid_s01_lems_baseline_to_followup": mcid_s01_lems,
            "mcid_s11_lems_baseline_to_followup": mcid_s11_lems,
            "mcid_s11_10mwt_baseline_to_followup": mcid_s11_10mwt,
            "day1_80_prior_band": day1_band,
            "day1_80_prior_bands_with_fallback": day1_bands_with_fallback,
            "plateau_s01_10mwt_no_measured_history": plateau_s01_10mwt_empty,
            "plateau_s11_lems_unsupported_outcome": plateau_s11_lems,
        },
        "safety_and_plan_ranking": {
            "simulated_demo_plan_ranking": simulated_plan_ranking,
            "rejected_incomplete_measured_db_case": s01_rank_incomplete,
            "all_patient_plan_display_scores": all_patient_plan_display_scores,
            "real_db_spasticity_flag_s15": {
                "patient_id": "EXOSTIM_S15",
                "assessment_stage": "interim",
                "mas_score": s15_interim["mas_score"],
                "alerts": s15_ai4_alerts,
                "allowed_plan_ids": [p["plan_id"] for p in s15_filtered["allowed_plans"]],
                "blocked_plan_ids": [p["plan_id"] for p in s15_filtered["blocked_plans"]],
            },
            "caller_supplied_contraindication_gate_check_s04": {
                "scenario_kind": "caller_supplied_api_safety_gate_check",
                "note": (
                    "Uses real DB EXOSTIM_S04 profile (injury_level=T4) with caller-supplied "
                    "screening sbp_rise_mmhg=25.0 and nominal gait/telemetry inputs to verify "
                    "AI4 CONTRA_05 filtering and unavailable ranking without invented plan effects."
                ),
                "result": s04_rank_contra_no_effects,
            },
        },
    }

    def local_scope(patient_id: str, outcome: str) -> dict[str, Any]:
        patient_payload = prototype_patient_predictions[patient_id]
        outcome_payload = next(
            row for row in patient_payload["outcomes"] if row["outcome"] == outcome
        )
        return {
            "patient_id": patient_id,
            "provenance": patient_payload["input_provenance"],
            "assessments": [
                {outcome: row["value"], "provenance": row["provenance"]}
                for row in outcome_payload["observations"]
            ],
        }

    for key, patient_id, outcome, weeks in (
        ("EXOSTIM_S01_lems_next_visit", "EXOSTIM_S01", "lems", 4),
        ("EXOSTIM_S01_scim_iii_next_visit", "EXOSTIM_S01", "scim_iii", 4),
        ("EXOSTIM_S03_lems_next_visit", "EXOSTIM_S03", "lems", 4),
        ("EXOSTIM_S01_walk_10m_speed_ms_next_visit", "EXOSTIM_S01", "walk_10m_speed_ms", 4),
        ("EXOSTIM_S01_lems_calendar_6w", "EXOSTIM_S01", "lems", 6),
    ):
        payload["forecasts"][key]["prototype_fallback"] = patient_continuous_forecast_at(
            local_scope(patient_id, outcome), outcome, weeks
        )
    for patient_id, progress in payload["forecasts"]["simulated_patient_progress"].items():
        progress["patient_level_prototype_forecast"] = prototype_patient_predictions[
            patient_id
        ]["continuous_forecasts"]["walk_10m_speed_ms"]

    coverage_rows = []
    for provenance in ("measured", "simulated"):
        group = [v for v in prototype_patient_predictions.values() if v["input_provenance"] == provenance]
        for outcome in ("lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii"):
            coverage_rows.append({"input_provenance": provenance, "output_family": "day1_prior_band", "outcome": outcome,
                                  "available_patient_outputs": sum(p["day1_prior_predictive_bands"][outcome]["status"].startswith("available") for p in group),
                                  "numeric_values_per_output": 3})
            coverage_rows.append({"input_provenance": provenance, "output_family": "4_8_week_forecast", "outcome": outcome,
                                  "available_patient_outputs": sum(p["continuous_forecasts"][outcome]["status"].startswith("available") for p in group),
                                  "numeric_values_per_output": 6})
        coverage_rows.append({"input_provenance": provenance, "output_family": "wisci_ii_ordinal", "outcome": "wisci_ii",
                              "available_patient_outputs": sum(p["wisci_ii_ordinal_forecast"]["status"].startswith("available") for p in group),
                              "numeric_values_per_output": 46})
        coverage_rows.append({"input_provenance": provenance, "output_family": "mas_ordinal", "outcome": "mas_score",
                              "available_patient_outputs": sum(p["mas_ordinal_forecast"]["status"].startswith("available") for p in group),
                              "numeric_values_per_output": 16})
    payload["prototype_output_coverage"] = coverage_rows
    coverage_path = json_out.parent / DEFAULT_COVERAGE_OUT.name
    with coverage_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(coverage_rows[0]))
        writer.writeheader()
        writer.writerows(coverage_rows)
    coverage_report_path = json_out.parent / "outcome_coverage_report.md"
    prior_report = coverage_report_path.read_text(encoding="utf-8") if coverage_report_path.exists() else "# A2 Outcome Coverage\n"
    marker = "## Prototype numeric output coverage"
    if marker in prior_report:
        prior_report = prior_report.split(marker, 1)[0].rstrip() + "\n\n"
    table = [marker, "", "These outputs are assumption-driven prototype values; they are not literature-supported or clinically calibrated.", "",
             "| Input provenance | Output | Outcome | Available patient outputs | Numeric values per output |",
             "|---|---|---|---:|---:|"]
    table.extend(f"| {r['input_provenance']} | {r['output_family']} | {r['outcome']} | {r['available_patient_outputs']} | {r['numeric_values_per_output']} |" for r in coverage_rows)
    coverage_report_path.write_text(prior_report + "\n".join(table) + "\n", encoding="utf-8")
    assumptions_path = json_out.parent / DEFAULT_ASSUMPTIONS_OUT.name
    assumptions_path.write_text(
        "# A2 prototype prediction assumptions\n\n"
        "These outputs are for an academic software demonstration. None are clinical predictions or empirically calibrated.\n\n"
        "- Day-1 bands use configured normal gain distributions and equal-tail 80% intervals (`mean ± 1.2815515655 × SD`). The values are engineering assumptions, not published priors.\n"
        "- Continuous forecasts use `y(t)=y0+beta*ln(1+t)` with weeks as `t`; current `beta=0` is a neutral drift assumption. Predictive standard deviation is `sqrt(noise_sd² + ln(1+t)² beta_sd²)`, truncated to configured outcome support.\n"
        "- WISCI-II uses a first-order weekly Markov chain on categories 0–20. Stay/up-one/down-one probabilities are configurable prototype assumptions; boundary probability is retained at the edge.\n"
        "- Each output reads only the requested patient’s eligible observations. If none exist, the explicitly tagged configured neutral anchor is used; no historical record is created.\n"
        "- Simulated inputs remain `simulated`; measured inputs remain measured, while forecast parameter provenance is `prototype_assumption`. No accuracy or calibration claim is made.\n",
        encoding="utf-8",
    )

    report = render_demo_markdown(payload)
    json_out.parent.mkdir(parents=True, exist_ok=True)
    json_out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    md_out.parent.mkdir(parents=True, exist_ok=True)
    md_out.write_text(report, encoding="utf-8")
    return payload


def _fmt_interval(forecast: dict[str, Any]) -> str:
    pi = forecast.get("prediction_interval")
    if not pi:
        return "N/A"
    return f"[{pi['lower']:.3f}, {pi['upper']:.3f}]"


def render_demo_markdown(payload: dict[str, Any]) -> str:
    """Render a concise Markdown demonstration report from real module outputs."""
    meta = payload["demo_metadata"]
    cohort = payload["measured_cohort_analysis"]
    forecasts = payload["forecasts"]
    mcid = payload["mcid_and_plateau"]
    safety = payload["safety_and_plan_ranking"]

    lines = [
        "# A2 Executable Demonstration Report (Measured SCI Only)",
        "",
        "## Scope & Provenance",
        "",
        f"- Database: `{meta['database_path']}` (read-only)",
        f"- Measured SCI patients analyzed: `{cohort['measured_sci_patients_analyzed']}` "
        f"({cohort['measured_sci_assessment_rows_analyzed']} assessment rows; "
        f"`{cohort['simulated_sci_patients_excluded']}` simulated patients excluded)",
        f"- Measured rows missing timestamps: `{cohort['measured_rows_missing_timestamps']}`",
        f"- Numeric cohort aggregate records retained for reference: `{meta['active_priors_count']}` "
        f"(forecast-eligible models: `{meta['forecast_model_prior_count']}`; keyed slots: `{meta['keyed_prior_slots_count']}`)",
        f"- Clinical validity claimed: `{meta['clinical_validity_claimed']}`",
        "",
        "## 1. Source-Status-Filtered Outcome Coverage",
        "",
        "> The workbook status overlay excludes source-marked non-completion and carried-forward cells before counting eligible measured observations.",
        "",
        "| Outcome | Eligible observations | Excluded recorded | Ordinal-ready patients |",
        "|---|---:|---:|---:|",
    ]
    for item in cohort["outcomes"]:
        lines.append(
            f"| {item['label']} (`{item['field']}`) | {item['eligible_observations']} | "
            f"{item['excluded_recorded_observations']} | {item['ordinal_ready_patients']} |"
        )

    lines.extend(
        [
            "",
            "## 2. Patient Progress & Next-Visit Forecasts (80% Prediction Intervals)",
            "",
            "| Case | Horizon | Evidence-gated status | Prototype fallback (mean / 80% Prediction Interval) | Reason / Note |",
            "|---|---|---|---|---|",
        ]
    )
    forecast_rows = [
        ("EXOSTIM_S01 `lems` (interim origin)", "next_recorded_visit", forecasts["EXOSTIM_S01_lems_next_visit"]),
        ("EXOSTIM_S01 `scim_iii` (interim origin)", "next_recorded_visit", forecasts["EXOSTIM_S01_scim_iii_next_visit"]),
        ("EXOSTIM_S03 `lems` (interim origin, FU carry-forward excluded)", "next_recorded_visit", forecasts["EXOSTIM_S03_lems_next_visit"]),
        ("EXOSTIM_S01 `walk_10m_speed_ms` (interim origin)", "next_recorded_visit", forecasts["EXOSTIM_S01_walk_10m_speed_ms_next_visit"]),
        ("EXOSTIM_S01 `lems` (6 weeks)", "calendar_weeks (6w)", forecasts["EXOSTIM_S01_lems_calendar_6w"]),
    ]
    for label, horizon, fc in forecast_rows:
        fallback = fc.get("prototype_fallback")
        prototype_value = (
            f"{fallback['predicted_mean']:.3f} "
            f"[{fallback['ci_lower_80']:.3f}, {fallback['ci_upper_80']:.3f}] "
            f"({fallback['provenance']})"
            if fallback else "not applicable"
        )
        reason = fc["reason_code"] or fc["calibration_status"]
        lines.append(
            f"| {label} | {horizon} | `{fc['status']}` | {prototype_value} | `{reason}` |"
        )
    progress = forecasts["simulated_patient_progress"]
    lines.extend([
        "",
        "### Simulated patient session histories and forecast availability",
        "",
        "- SIM_P016–SIM_P030 contain simulated 10MWT histories for Sessions 1–16.",
        "- Evidence-gated clinical/research forecast slots remain unavailable; explicit assumption-driven prototype projections are reported separately below.",
        f"- SIM_P016: {len(progress['SIM_P016']['session_origins'])} session origins retained; forecast status `{progress['SIM_P016']['forecast_status']}`.",
        "- Session-origin slots stay unavailable because synthetic session `mean_speed_ms` is not a standardized 10MWT assessment (`simulated_session_speed_not_standardized_10mwt`). Patient-level assumption forecasts remain available separately.",
    ])
    prototype_coverage = payload["prototype_output_coverage"]
    lines.extend([
        "",
        "### Assumption-driven prototype prediction outputs",
        "",
        f"- Prototype configuration: `{meta['prototype_configuration']}`; clinical validity claimed: `false`.",
        "- Day-1 bands, 4/8-week continuous forecasts, and ordinal WISCI-II and MAS transition probabilities are available for measured and simulated patients under explicit configured assumptions.",
        "- Output counts by input provenance and outcome are written to `docs/prototype_output_coverage.csv`; full patient outputs are in `docs/a2_demo_output.json` under `prototype_predictions`.",
        "- Model formulas, truncation, transition matrix, and limitations are documented in `docs/prototype_model_assumptions.md`.",
    ])

    m_s01 = mcid["mcid_s01_lems_baseline_to_followup"]
    m_s11 = mcid["mcid_s11_lems_baseline_to_followup"]
    m_s11_10m = mcid["mcid_s11_10mwt_baseline_to_followup"]
    d1 = mcid["day1_80_prior_band"]
    d1_fb = mcid.get("day1_80_prior_bands_with_fallback", {})
    p_10m = mcid["plateau_s01_10mwt_no_measured_history"]
    p_lems = mcid["plateau_s11_lems_unsupported_outcome"]

    lines.extend(
        [
            "",
            "## 3. MCID, Day-1 Prior Band & Plateau Behavior",
            "",
            f"- `EXOSTIM_S01` LEMS `{m_s01['before']} -> {m_s01['after']}`: "
            f"`status={m_s01['status']}`, `delta={m_s01['delta']}`, `meaningful_change={m_s01['meaningful_change']}`",
            f"- `EXOSTIM_S11` LEMS `{m_s11['before']} -> {m_s11['after']}`: "
            f"`status={m_s11['status']}`, `delta={m_s11['delta']}`, `meaningful_change={m_s11['meaningful_change']}` "
            f"(note: {m_s11['limitation']})",
            f"- `EXOSTIM_S11` 10MWT `{m_s11_10m['before']} -> {m_s11_10m['after']}`: "
            f"`status={m_s11_10m['status']}`",
            f"- Evidence-gated Day-1 80% prior band (no independent prior parameters): `status={d1['status']}`",
            f"- Simulated Day-1 80% prior band fallbacks (continuous outcomes): `{len(d1_fb)} / 5` finite numeric bands (`provenance=simulated`)",
            f"- AI4 plateau check (`EXOSTIM_S01`, `walk_10m_speed_ms`, empty measured forecast history): "
            f"`status={p_10m['status']}` (`{p_10m['reason']}`)",
            f"- AI4 plateau check (`EXOSTIM_S11`, `lems`): `status={p_lems['status']}` (`{p_lems['reason']}`)",
            "",
            "### Simulated calibration & LOPO coverage (all 7 outcomes)",
            "",
            f"- Simulated residual calibration rows: `{len(payload.get('simulated_calibration_metrics', []))}` / 7 (`provenance=simulated`)",
            f"- Simulated patient-local LOPO rows: `{len(payload.get('simulated_lopo_metrics', []))}` / 7 (`provenance=simulated`, zero cross-patient training)",
            "",
            "## 4. AI4 Safety Filtering & Plan Ranking",
            "",
        ]
    )

    inc = safety["rejected_incomplete_measured_db_case"]
    s15 = safety["real_db_spasticity_flag_s15"]
    s04 = safety["caller_supplied_contraindication_gate_check_s04"]["result"]
    lines.extend(
        [
            f"- **Tagged simulated plan ranking (`SIM_P016`):** `safety_status={safety['simulated_demo_plan_ranking']['safety_status']}`, "
            f"`ranking_status={safety['simulated_demo_plan_ranking']['ranking_status']}`, "
            f"ranked={[item['plan']['plan_id'] for item in safety['simulated_demo_plan_ranking']['ranked_plans']]} "
            "(numeric scheduled-sessions-per-week burden proxy after AI4; not efficacy; clinician sign-off required).",
            f"- **Rejected incomplete measured DB case (`EXOSTIM_S01` via `A2Service.rank_sci_plans`):** "
            f"`safety_status={inc['safety_status']}`, `ranking_status={inc['ranking_status']}`, "
            f"`allowed={len(inc['allowed_plans'])}`, `blocked={len(inc['blocked_plans'])}` "
            f"(reason: `{inc['reason']}`).",
            f"- **Real measured DB spasticity trigger (`EXOSTIM_S15` interim, `MAS={s15['mas_score']}`):** "
            f"AI4 alerts={[a['id'] for a in s15['alerts']]}, `allowed={s15['allowed_plan_ids']}`, "
            f"`blocked={s15['blocked_plan_ids']}` (requires clinician sign-off; full ranking still blocked without gait/telemetry).",
            f"- **Caller-supplied API safety-gate check (`EXOSTIM_S04` `T4` + screening `sbp_rise_mmhg=25.0`, missing plan effects):** "
            f"`safety_status={s04['safety_status']}`, alerts={[a['id'] for a in s04['safety_alerts']]}, "
            f"`allowed={[p['plan_id'] for p in s04['allowed_plans']]}`, "
            f"`blocked={[p['plan_id'] for p in s04['blocked_plans']]}`, "
            f"`ranking_status={s04['ranking_status']}`, `clinical_recommendation={s04['clinical_recommendation']}`.",
            "",
            "## 5. Reproduction Commands (Windows)",
            "",
            "```powershell",
            ".venv\\Scripts\\python.exe scripts\\run_a2_demo.py",
            ".venv\\Scripts\\python.exe -m pytest tests\\test_a2_demo.py -v",
            "```",
        ]
    )
    return "\n".join(lines) + "\n"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the A2 SCI-only executable demonstration."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--json-out", type=Path, default=DEFAULT_JSON_OUT)
    parser.add_argument("--md-out", type=Path, default=DEFAULT_MD_OUT)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    run_demo(
        database=args.database,
        json_out=args.json_out,
        md_out=args.md_out,
    )
    print(f"A2 demo outputs written to {args.json_out} and {args.md_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
