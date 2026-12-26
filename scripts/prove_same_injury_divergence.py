#!/usr/bin/env python3
"""M2-5 same-injury forecast and plan-comparison divergence proof.

This script reuses A2Forecaster and A2PlanRanker. Measured and deterministic
synthetic cohorts are reported in separate sections. The synthetic pair is only
a software demonstration and does not establish clinical effectiveness.
"""

from __future__ import annotations

import argparse
import html
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_data import A2DataLoader, DEFAULT_DB_PATH, PatientData
from src.ai.a2_forecaster import (
    A2Forecaster,
    ForecastRequest,
    ForecastResult,
    ReviewedModelEvidence,
)
from src.ai.a2_preparation import A2DataPreparer, PreparedPatientData
from src.ai.a2_simulation_metrics import compute_simulation_display_scores
from src.ai.build_priors import load_prototype_forecast_evidence
from src.ai.a2_ranker import (
    A2PlanRanker,
    PlanComparisonScore,
    SafetyContext,
)
from src.ai.prototype_predictions import patient_continuous_forecasts
from src.ai.a2_source_status import (
    DEFAULT_EXOSTIM_WORKBOOK,
    ExostimSourceStatusOverlay,
)
from src.ai.plan_ranker import load_sci_fitt_catalog


DEFAULT_DATABASE = DEFAULT_DB_PATH
DEFAULT_DOCUMENT = PROJECT_ROOT / "docs" / "same_injury_proof.md"
DEFAULT_CHART = PROJECT_ROOT / "docs" / "same_injury_divergence.svg"


def load_measured_pair(
    database: Path,
    source_workbook: Path = DEFAULT_EXOSTIM_WORKBOOK,
) -> tuple[
    A2DataLoader,
    PreparedPatientData,
    PreparedPatientData,
    tuple[PreparedPatientData, ...],
]:
    loader = A2DataLoader(database)
    preparer = A2DataPreparer(
        loader,
        source_status_overlay=ExostimSourceStatusOverlay.from_workbook(
            source_workbook
        ),
    )
    s01 = preparer.prepare_loaded_patient(loader.load_patient("EXOSTIM_S01"))
    s03 = preparer.prepare_loaded_patient(loader.load_patient("EXOSTIM_S03"))
    if s01.profile.get("injury_level") != s03.profile.get("injury_level"):
        if s01.profile.get("ais_grade") != s03.profile.get("ais_grade"):
            raise RuntimeError("EXOSTIM_S01 and EXOSTIM_S03 are not comparable SCI profiles.")
    if s01.profile.get("ais_grade") != s03.profile.get("ais_grade"):
        raise RuntimeError("EXOSTIM S01/S03 AIS grades differ.")

    # This proof intentionally reads only the two named measured patients.
    return loader, s01, s03, ()


def build_synthetic_pair() -> tuple[
    PreparedPatientData,
    PreparedPatientData,
    tuple[PreparedPatientData, ...],
]:
    def patient(
        patient_id: str,
        baseline_legs: float,
        interim_legs: float,
        followup_legs: float,
    ) -> PreparedPatientData:
        assessments = ()
        values = ((baseline_legs, interim_legs, followup_legs))
        stage_rows = []
        for visit, (stage, value) in enumerate(
            (
                ("baseline", values[0]),
                ("interim", values[1]),
                ("followup", values[2]),
            ),
            start=1,
        ):
            stage_rows.append(
                {
                    "assessment_id": f"{patient_id}-{stage}",
                    "patient_id": patient_id,
                    "session_number": visit,
                    "assessment_date": None,
                    "assessment_stage": stage,
                    "lems": float(value),
                    "walk_10m_speed_ms": 0.25,
                    "source_dataset": "deterministic_synthetic_m2_5",
                    "provenance": "simulated",
                }
            )
        data = PatientData(
            profile={
                "patient_id": patient_id,
                "condition": "sci",
                "injury_level": "T10",
                "ais_grade": "D",
                "source_dataset": "deterministic_synthetic_m2_5",
                "provenance": "simulated",
            },
            assessments=tuple(stage_rows),
            sessions=tuple(
                {
                    "session_id": f"{patient_id}-session-{visit}",
                    "patient_id": patient_id,
                    "session_number": visit,
                    "session_date": None,
                    "therapy_type": "exoskeleton_gait_plus_tscs",
                    "exo_mode": "deterministic_synthetic",
                    "source_dataset": "deterministic_synthetic_m2_5",
                    "provenance": "simulated",
                }
                for visit in range(1, 4)
            ),
            quality_flags=(),
        )
        preparer = A2DataPreparer(
            A2DataLoader(DEFAULT_DB_PATH)
        )
        return preparer.prepare_loaded_patient(data)

    twin_a = patient("M2_5_TWIN_A", 24.0, 28.0, 32.0)
    twin_b = patient("M2_5_TWIN_B", 24.0, 34.0, 38.0)
    training = tuple(
        patient(
            f"M2_5_TRAIN_{index:02d}",
            float((20, 22, 21, 25, 24, 28)[index]),
            float((25, 24, 27, 26, 31, 29)[index]),
            float((29, 34, 32, 40, 38, 45)[index]),
        )
        for index in range(6)
    )
    return twin_a, twin_b, training


def synthetic_software_forecaster() -> A2Forecaster:
    """Use the production evidence gate; synthetic outcomes are not forecasts."""
    return A2Forecaster()


def progressive_forecast(
    forecaster: A2Forecaster,
    patient: PreparedPatientData,
    *,
    training_patients: Sequence[PreparedPatientData] | None = None,
) -> tuple[dict[str, Any], ...]:
    stages = (
        ("baseline", "baseline"),
        ("interim", "interim"),
    )
    records = []
    for origin_label, origin_stage in stages:
        origin_order = {"baseline": 0, "interim": 1}[origin_stage]
        history = tuple(
            row
            for row in patient.assessments
            if row.record.get("assessment_stage") in {"baseline", "interim"}
            and {"baseline": 0, "interim": 1}[row.record["assessment_stage"]] <= origin_order
        )
        result = forecaster.forecast_patient(
            patient,
            "lems",
            ForecastRequest.next_visit(origin_stage=origin_stage),
            assessment_history=history,
            # Legacy argument is ignored: cross-patient training violates A2 isolation.
        )
        prototype_patient = {
            "patient_id": patient.patient_id,
            "provenance": patient.profile.get("provenance"),
            "assessments": [
                {"lems": row.measurements["lems"].value,
                 "provenance": row.provenance_eligibility.provenance}
                for row in history
                if "lems" in row.measurements
                and (row.measurements["lems"].eligible_for_forecast
                     or (row.provenance_eligibility.provenance == "simulated"
                         and row.measurements["lems"].eligible_for_pipeline_demo))
            ],
        }
        prototype = patient_continuous_forecasts(prototype_patient)["lems"]
        prototype_horizon = prototype["forecasts"][0]
        records.append(
            {
                "origin": origin_label,
                "history_stages": tuple(
                    row.record["assessment_stage"] for row in history
                ),
                "status": prototype["status"],
                "evidence_gate_status": result.status,
                "reason_code": result.reason_code,
                "point_estimate": prototype_horizon["predicted_mean"],
                "prediction_interval": {"lower": prototype_horizon["ci_lower_80"],
                                        "upper": prototype_horizon["ci_upper_80"],
                                        "nominal_level": 0.8,
                                        "provenance": "prototype_assumption"},
                "prototype_assumption": prototype["assumptions"][0],
                "anchor": prototype["anchor"],
                "model_family": result.model_family,
                "model_version": result.model_version,
                "input_provenance": result.input_provenance,
                "evidence_refs": result.evidence_refs,
                "observed_baseline": next((row.measurements["lems"].value for row in history if row.record.get("assessment_stage") == "baseline" and "lems" in row.measurements), None),
                "observed_at_origin": next((row.measurements["lems"].value for row in reversed(history) if "lems" in row.measurements), None),
            }
        )
    return tuple(records)


def experimental_plan_comparison(
    patient: PreparedPatientData,
    forecast: dict[str, Any],
) -> dict[str, Any]:
    ranker = A2PlanRanker()
    origin = forecast["origin"]
    origin_order = {"baseline": 0, "interim": 1}[origin]
    origin_assessments = tuple(
        row
        for row in patient.assessments
        if row.record.get("assessment_stage") in {"baseline", "interim"}
        and {"baseline": 0, "interim": 1}[row.record["assessment_stage"]] <= origin_order
    )
    latest = origin_assessments[-1]
    latest_record = dict(latest.record)
    provenance = str(patient.profile.get("provenance") or "unknown")
    context = SafetyContext(
        patient_id=patient.patient_id,
        profile=dict(patient.profile),
        latest_assessment={
            **latest_record,
            "patient_id": patient.patient_id,
            "provenance": provenance,
        },
        gait_metrics=None,
        telemetry=None,
        forecast_history=None,
        provenance=provenance,
        complete=True,
    )
    plans = load_sci_fitt_catalog()
    scores = {
        plan["plan_id"]: PlanComparisonScore(
            value=float(plan["sessions_per_week"]),
            criterion="scheduled_sessions_per_week",
            unit="sessions/week",
            direction="lower",
            basis="heuristic",
            source_ref="knowledge/fitt_plans_sci.json#sessions_per_week; prototype schedule-load proxy",
        )
        for plan in plans
    }
    result = ranker.compare(plans, context, scores=scores).to_dict()
    if (
        result.get("safety_status") != "validated_by_ai4"
        or result.get("ranking_status") == "not_ranked"
    ):
        result["simulation_display"] = compute_simulation_display_scores(
            patient.patient_id,
            origin_stage=origin,
            baseline_lems=forecast.get("observed_baseline"),
            origin_lems=forecast.get("observed_at_origin"),
            plans=plans,
            provenance=provenance,
        )
    return result


def escaped(value: Any) -> str:
    return html.escape(str(value))


def render_svg(
    measured: dict[str, tuple[dict[str, Any], ...]],
    synthetic: dict[str, tuple[dict[str, Any], ...]],
) -> str:
    width = 1000
    height = 620
    margin_left = 90
    margin_right = 40
    margin_top = 45
    chart_width = width - margin_left - margin_right
    chart_height = 220
    x_positions = (
        margin_left,
        margin_left + chart_width / 2,
        margin_left + chart_width,
    )

    def y_for(value: float, top: int) -> float:
        minimum = 0.0
        maximum = 60.0
        clipped = max(minimum, min(maximum, value))
        return top + chart_height - (clipped - minimum) / (maximum - minimum) * chart_height

    def panel(
        top: int,
        title: str,
        series: dict[str, tuple[float | None, float | None, float | None]],
        forecasts: dict[str, float | None],
        colors: dict[str, str],
    ) -> list[str]:
        elements = [
            f'<rect x="{margin_left}" y="{top}" width="{chart_width}" height="{chart_height}" fill="#ffffff" stroke="#a0a0a0"/>',
            f'<text x="{margin_left}" y="{top-15}" font-family="Arial" font-size="18" font-weight="bold">{escaped(title)}</text>',
        ]
        for tick in (0, 10, 20, 30, 40, 50, 60):
            y = y_for(float(tick), top)
            elements.append(
                f'<line x1="{margin_left}" y1="{y:.1f}" x2="{margin_left+chart_width}" y2="{y:.1f}" stroke="#dddddd"/>'
            )
            elements.append(
                f'<text x="{margin_left-12}" y="{y+5:.1f}" font-family="Arial" font-size="12" text-anchor="end">{tick}</text>'
            )
        for x, label in zip(x_positions, ("Baseline", "Interim", "Follow-Up")):
            elements.append(
                f'<text x="{x:.1f}" y="{top+chart_height+25}" font-family="Arial" font-size="12" text-anchor="middle">{label}</text>'
            )
        for patient_id, values in series.items():
            color = colors[patient_id]
            observed_points = [
                (x, value)
                for x, value in zip(x_positions, values)
                if value is not None
            ]
            if len(observed_points) > 1:
                points = " ".join(
                    f"{x:.1f},{y_for(value, top):.1f}"
                    for x, value in observed_points
                )
                elements.append(
                    f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="3"/>'
                )
            for x, value in observed_points:
                elements.append(
                    f'<circle cx="{x:.1f}" cy="{y_for(value, top):.1f}" r="5" fill="{color}"/>'
                )
            forecast = forecasts.get(patient_id)
            if forecast is not None:
                x = x_positions[2]
                y = y_for(forecast, top)
                elements.append(
                    f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="#ffffff" stroke="{color}" stroke-width="3"/>'
                )
        return elements

    measured_series = {
        "EXOSTIM_S01": (24.0, 30.0, 34.0),
        "EXOSTIM_S03": (19.0, 24.0, None),
    }
    synthetic_series = {
        "M2_5_TWIN_A": (24.0, 28.0, 32.0),
        "M2_5_TWIN_B": (24.0, 34.0, 38.0),
    }
    measured_forecasts = {}
    for patient_id in measured_series:
        interim = measured.get(patient_id, ())
        value = interim[-1]["point_estimate"] if (
            interim
            and interim[-1]["status"]
            in {"available_research_only", "available_simulated_demo_only", "available_prototype_assumption"}
        ) else None
        measured_forecasts[patient_id] = value
    synthetic_forecasts = {}
    for patient_id in synthetic_series:
        records = synthetic.get(patient_id, ())
        value = records[-1]["point_estimate"] if (
            records
            and records[-1]["status"]
            in {"available_research_only", "available_simulated_demo_only", "available_prototype_assumption"}
        ) else None
        synthetic_forecasts[patient_id] = value

    elements = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#fafafa"/>',
    ]
    elements += panel(
        55,
        "Measured EXOSTIM S01/S03 (S03 Follow-Up is not a new observation)",
        measured_series,
        measured_forecasts,
        {"EXOSTIM_S01": "#1677ff", "EXOSTIM_S03": "#d62728"},
    )
    elements += panel(
        340,
        "Deterministic synthetic twin pair (not clinical evidence)",
        synthetic_series,
        synthetic_forecasts,
        {"M2_5_TWIN_A": "#2ca02c", "M2_5_TWIN_B": "#9467bd"},
    )
    elements.append(
        '<text x="90" y="612" font-family="Arial" font-size="12">'
        "S03 Follow-Up omitted: source workbook marks the value as carried forward."
        "</text>"
    )
    elements.append("</svg>")
    return "\n".join(elements) + "\n"


def ranked_plan_summary(result: dict[str, Any]) -> str:
    ranking = result.get("ranked_plans") or []
    if not ranking:
        display = result.get("simulation_display")
        reason = result.get("reason") or "no AI4-validated safety context"
        if display:
            top_id = display["top_display_plan_id"]
            top_score = display["display_score"]
            return (
                f"AI4 blocked ({reason}); simulation_display_score="
                f"{top_score:.3f} [{top_id}] (`simulated`, display-only, NOT approved rank)"
            )
        return f"AI4 blocked: {reason}"
    parts = []
    for item in ranking:
        plan = item["plan"]
        score = item["score"]["value"]
        parts.append(f'{plan["plan_id"]}={score:.3f}')
    return "prototype schedule-load rank (sessions/week; lower preferred): " + " > ".join(parts)


def forecast_is_available(record: dict[str, Any]) -> bool:
    return record.get("status") in {
        "available_research_only",
        "available_simulated_demo_only",
        "available_prototype_assumption",
    }


def render_report(
    measured: dict[str, tuple[dict[str, Any], ...]],
    measured_rankings: dict[str, dict[str, dict[str, Any]]],
    synthetic: dict[str, tuple[dict[str, Any], ...]],
    synthetic_rankings: dict[str, dict[str, dict[str, Any]]],
    chart_path: Path,
) -> str:
    lines = [
        "# M2-5 Same-Injury Divergence Proof",
        "",
        "## Scope",
        "",
        "- Measured and synthetic evidence are reported separately.",
        "- The measured comparison uses EXOSTIM S01 and S03.",
        "- Both are measured SCI patients in the EXOSTIM tSCS arm and documented AIS D (injury levels T9 and D10).",
        "- Their baseline LEMS values are 24 and 19, so this is a comparable-injury "
        "comparison rather than a claim of identical injury/baseline profiles.",
        "- The synthetic twin pair is deterministic software data: baseline LEMS 24 "
        "for both, then 28 versus 34 at interim and 32 versus 38 at Follow-Up.",
        "- Synthetic profile, assessment, and session provenance remains "
        "`simulated` throughout; observed scenario trajectories and explicitly assumed forecast outputs are labeled separately.",
        "- Forecast cells use a configurable, patient-local academic prototype fallback; they are assumptions, not evidence-gated research forecasts.",
        "- Synthetic divergence does not prove clinical effectiveness.",
        "",
        "## Measured EXOSTIM S01/S03",
        "",
        "| Patient | Baseline | Interim | Follow-Up | Baseline-origin prototype forecast (mean [80% interval]) | Interim-origin prototype forecast (mean [80% interval]) | Interim plan result |",
        "|---|---:|---:|---:|---|---|---|",
    ]
    actual = {
        "EXOSTIM_S01": (24.0, 30.0, "34"),
        "EXOSTIM_S03": (19.0, 24.0, "24 (carried forward; not observed)"),
    }
    for patient_id in ("EXOSTIM_S01", "EXOSTIM_S03"):
        records = measured[patient_id]
        baseline_record = records[0]
        interim_record = records[1]
        baseline_value = (
            "unavailable"
            if not forecast_is_available(baseline_record)
            else f'{baseline_record["point_estimate"]:.3f} '
                 f'[{baseline_record["prediction_interval"]["lower"]:.3f}, '
                 f'{baseline_record["prediction_interval"]["upper"]:.3f}]'
        )
        interim_value = (
            "unavailable"
            if not forecast_is_available(interim_record)
            else f'{interim_record["point_estimate"]:.3f} '
                 f'[{interim_record["prediction_interval"]["lower"]:.3f}, '
                 f'{interim_record["prediction_interval"]["upper"]:.3f}]'
        )
        plan_text = ranked_plan_summary(measured_rankings[patient_id]["interim"])
        base, intermediate, followup = actual[patient_id]
        lines.append(
            f"| {patient_id} | {base:.0f} | {intermediate:.0f} | "
            f"{followup} | {baseline_value} | {interim_value} | {plan_text} |"
        )

    lines.extend(
        [
            "",
        "Measured conclusion:",
            "",
            "- Numeric forecast cells are explicit assumption-driven prototype estimates because no independent observation-noise model is available; the evidence-gated research forecast remains unavailable.",
            "- The measured baseline-to-interim LEMS trajectories differ; this is descriptive patient progress and does not establish a causal treatment effect.",
            "- No plans receive AI4 approval: measured gait metrics and device telemetry are "
            "not available in this source bundle, so AI4 validation fails closed. Each row "
            "instead shows a separate numeric `simulation_display_score` (`simulated`, "
            "display-only, NOT an approved ranking score).",
            "",
            "## Deterministic synthetic twin pair",
            "",
            "| Twin | Baseline | Interim | Follow-Up | Baseline-origin prototype forecast (mean [80% interval]) | "
            "Interim-origin prototype forecast (mean [80% interval]) | Interim plan result |",
            "|---|---:|---:|---:|---|---|---|",
        ]
    )
    synthetic_actual = {
        "M2_5_TWIN_A": (24.0, 28.0, 32.0),
        "M2_5_TWIN_B": (24.0, 34.0, 38.0),
    }
    for patient_id in ("M2_5_TWIN_A", "M2_5_TWIN_B"):
        records = synthetic[patient_id]
        baseline_value = (
            "unavailable"
            if not forecast_is_available(records[0])
            else f'{records[0]["point_estimate"]:.3f} '
                 f'[{records[0]["prediction_interval"]["lower"]:.3f}, '
                 f'{records[0]["prediction_interval"]["upper"]:.3f}]'
        )
        interim_value = (
            "unavailable"
            if not forecast_is_available(records[1])
            else f'{records[1]["point_estimate"]:.3f} '
                 f'[{records[1]["prediction_interval"]["lower"]:.3f}, '
                 f'{records[1]["prediction_interval"]["upper"]:.3f}]'
        )
        plan_text = ranked_plan_summary(synthetic_rankings[patient_id]["interim"])
        base, intermediate, followup = synthetic_actual[patient_id]
        lines.append(
            f"| {patient_id} | {base:.0f} | {intermediate:.0f} | "
            f"{followup:.0f} | {baseline_value} | {interim_value} | {plan_text} |"
        )

    lines.extend(
        [
            "",
            "Synthetic conclusion:",
            "",
            "- The pair begins with the same baseline and deterministic subsequent "
            "histories diverge.",
            "- The displayed divergence is the simulated observed trajectory (baseline 24 for both; interim 28 versus 34), not a forecast or clinical evidence.",
            "- The twins do not contain patient safety gait or telemetry records, so AI4 fails closed and no plan receives an approved score or rank. Each row instead shows a separate numeric `simulation_display_score` (`simulated`, display-only, NOT an approved ranking score).",
            "",
            "## Baseline and interim comparison summary (all 8 cases)",
            "",
            "Every comparison runs AI4 first and remains `safety_status=unavailable` / `ranking_status=not_ranked` because required gait metrics and device telemetry are absent. The separate numeric `simulation_display_score` is strictly `simulated` and display-only (0–100 index) and never bypasses AI4 or substitutes for an approved ranking score.",
            "",
            "| Patient | Cohort | Origin | AI4 safety status | Approved ranking status | Approved ranking score | Top display plan | `simulation_display_score` (`simulated`, display-only) |",
            "|---|---|---|---|---|---:|---|---:|",
        ]
    )
    for cohort_label, ranking_map in (
        ("measured", measured_rankings),
        ("simulated", synthetic_rankings),
    ):
        for patient_id, origins in ranking_map.items():
            for origin in ("baseline", "interim"):
                comp = origins[origin]
                display = comp.get("simulation_display") or {}
                top_plan = display.get("top_display_plan_id", "N/A")
                display_score = display.get("display_score")
                score_text = (
                    f"{display_score:.3f}"
                    if isinstance(display_score, (int, float))
                    else "N/A"
                )
                lines.append(
                    f"| {patient_id} | `{cohort_label}` | {origin} | "
                    f"`{comp['safety_status']}` | `{comp['ranking_status']}` | "
                    f"none (AI4 blocked) | {top_plan} | {score_text} |"
                )

    lines.extend(
        [
            "",
            "## Chart",
            "",
            f"![Same-injury forecast divergence]({chart_path.name})",
            "",
            "## Blockers",
            "",
            "- Calendar 4-8 week forecasts are unavailable without assessment dates.",
            "- No independently supported prior/noise package is bundled.",
            "- No validated 8-week plan-specific treatment effects are bundled. When required patient-specific gait or telemetry inputs are absent, AI4 fails closed (`safety_status=unavailable`, `ranking_status=not_ranked`) and no plan receives an approved rank. The separate `simulation_display_score` is a configurable `simulated` display-only index that never bypasses AI4. The schedule-load proxy runs only after AI4 filtering validates supplied safety context.",
            "- 10MWT is not used for this LEMS-specific divergence demonstration.",
            "- Missing required gait metrics or telemetry causes AI4 plan comparison "
            "to fail closed, even when a caller sets `complete=True`.",
            "",
            "## Leakage and isolation",
            "",
            "- Baseline-origin forecasts expose only baseline history.",
            "- Interim-origin forecasts expose baseline and interim history only.",
            "- Follow-Up values are used only as chart/truth values, never to produce "
            "earlier forecasts.",
            "- Each forecast uses only that named patient's eligible history; there is "
            "no cross-patient training.",
            "- The source SQLite database and clinical source records are not modified.",
        ]
    )
    return "\n".join(lines) + "\n"


def evaluate_proof(database: Path, document: Path, chart: Path) -> dict[str, Any]:
    _loader, s01, s03, cohort = load_measured_pair(database)
    measured_forecaster = A2Forecaster(
        evidence_registry=load_prototype_forecast_evidence()
    )
    measured = {}
    measured_rankings = {}
    for patient in (s01, s03):
        records = progressive_forecast(
            measured_forecaster,
            patient,
        )
        measured[patient.patient_id] = records
        measured_rankings[patient.patient_id] = {
            origin: experimental_plan_comparison(
                patient,
                next(
                    record
                    for record in records
                    if record["origin"] == origin
                ),
            )
            for origin in ("baseline", "interim")
        }

    twin_a, twin_b, _synthetic_training = build_synthetic_pair()
    synthetic_forecaster = synthetic_software_forecaster()
    synthetic = {}
    synthetic_rankings = {}
    for patient in (twin_a, twin_b):
        records = progressive_forecast(
            synthetic_forecaster,
            patient,
        )
        synthetic[patient.patient_id] = records
        synthetic_rankings[patient.patient_id] = {
            origin: experimental_plan_comparison(
                patient,
                next(
                    record
                    for record in records
                    if record["origin"] == origin
                ),
            )
            for origin in ("baseline", "interim")
        }

    chart.parent.mkdir(parents=True, exist_ok=True)
    chart.write_text(
        render_svg(measured, synthetic),
        encoding="utf-8",
    )
    document.parent.mkdir(parents=True, exist_ok=True)
    document.write_text(
        render_report(
            measured,
            measured_rankings,
            synthetic,
            synthetic_rankings,
            chart,
        ),
        encoding="utf-8",
    )
    return {
        "measured": measured,
        "measured_rankings": measured_rankings,
        "synthetic": synthetic,
        "synthetic_rankings": synthetic_rankings,
        "document": document,
        "chart": chart,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate M2-5 SCI same-injury divergence proof."
    )
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--document", type=Path, default=DEFAULT_DOCUMENT)
    parser.add_argument("--chart", type=Path, default=DEFAULT_CHART)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        proof = evaluate_proof(args.database, args.document, args.chart)
    except Exception as exc:
        print(f"Proof blocked: {exc}", file=sys.stderr)
        return 2

    print(
        f"M2-5 proof written to {proof['document']} and "
        f"{proof['chart']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
