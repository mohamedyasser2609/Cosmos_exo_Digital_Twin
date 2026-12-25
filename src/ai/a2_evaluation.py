"""SCI-only patient-level next-recorded-visit evaluation.

A2 does not execute Stroke calibration or forecasting. Shared Stroke datasets
remain outside this module and are not substituted for clinical evidence.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import asdict, dataclass, replace
from numbers import Real
from statistics import NormalDist
from typing import Any, Sequence

from src.ai.a2_forecaster import (
    A2Forecaster,
    ForecastRequest,
    ordered_eligible_assessments,
)
from src.ai.a2_preparation import MEASUREMENT_RULES, PreparedPatientData

SCI_OUTCOMES = (
    "lems",
    "scim_iii",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "mas_score",
    "walk_10m_speed_ms",
)


@dataclass(frozen=True)
class EvaluationResult:
    disease: str
    target_field: str
    protocol: str
    horizon_kind: str
    nominal_interval_level: float
    status: str
    calibration_status: str
    measured_patients_available: int
    measured_patients_held_out: int
    simulated_patients_excluded: int
    eligible_holdout_cases: int
    forecast_count: int
    unique_patients_with_forecasts: int
    unavailable_count: int
    unavailable_reason_counts: dict[str, int]
    model_mae: float | None
    model_rmse: float | None
    no_change_baseline_mae: float | None
    no_change_baseline_rmse: float | None
    model_minus_baseline_mae: float | None
    predictive_interval_coverage: float | None
    interval_coverage_count: int
    unique_patients_with_intervals: int
    intervals_inside: int
    intervals_outside: int
    coverage_uncertainty_method: str
    mean_interval_width: float | None
    mean_interval_score: float | None
    interval_score_count: int
    interval_width_quantiles: dict[str, float] | None
    calibration_plot_point: dict[str, float] | None
    coverage_wilson_95_lower: float | None
    coverage_wilson_95_upper: float | None
    ordinal_accuracy: float | None
    ordinal_ranked_probability_score: float | None
    no_change_baseline_ordinal_accuracy: float | None
    no_change_baseline_ranked_probability_score: float | None
    patient_level_isolation: bool
    cross_patient_training_used: bool
    clinical_validity_claimed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _finite(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _ranked_probability_score(
    distribution: dict[str, float],
    actual: float,
) -> float | None:
    categories = sorted(float(category) for category in distribution)
    if len(categories) < 2 or actual not in categories:
        return None
    cumulative = 0.0
    squared_errors = []
    for category in categories[:-1]:
        cumulative += distribution[str(category)]
        observed_cdf = 1.0 if actual <= category else 0.0
        squared_errors.append((cumulative - observed_cdf) ** 2)
    return sum(squared_errors) / len(squared_errors)


def _wilson_interval(successes: int, trials: int) -> tuple[float, float] | None:
    if trials <= 0:
        return None
    z = NormalDist().inv_cdf(0.975)
    proportion = successes / trials
    denominator = 1.0 + z * z / trials
    center = (
        proportion + z * z / (2.0 * trials)
    ) / denominator
    half_width = (
        z
        * math.sqrt(
            proportion * (1.0 - proportion) / trials
            + z * z / (4.0 * trials * trials)
        )
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def _interval_score(
    actual: float,
    lower: float,
    upper: float,
    nominal_level: float,
) -> float:
    alpha = 1.0 - nominal_level
    score = upper - lower
    if actual < lower:
        score += (2.0 / alpha) * (lower - actual)
    elif actual > upper:
        score += (2.0 / alpha) * (actual - upper)
    return score


def _empirical_quantile(values: Sequence[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(quantile * len(ordered)) - 1)
    return ordered[index]


def evaluate_leave_one_patient_out(
    patients: Sequence[PreparedPatientData],
    target_field: str,
    forecaster: A2Forecaster,
    *,
    disease: str = "sci",
) -> EvaluationResult:
    """Evaluate held-out patients using only their pre-origin history.

    The outcome interval metrics are descriptive estimates, not evidence that
    nominal coverage is calibrated. The no-change baseline is scored on point
    error (or ordinal accuracy/RPS); it does not claim an interval.
    """
    if disease != "sci":
        raise ValueError("A2 is SCI-only; disease must be 'sci'")
    if target_field not in MEASUREMENT_RULES:
        raise ValueError(f"Undocumented outcome target: {target_field}")
    patient_ids = [patient.patient_id for patient in patients]
    if len(patient_ids) != len(set(patient_ids)):
        raise ValueError("evaluation input must contain one entry per patient")

    measured = [
        patient
        for patient in patients
        if patient.profile.get("condition") == disease
        and patient.profile.get("provenance") == "measured"
    ]
    simulated_count = sum(
        patient.profile.get("condition") == disease
        and patient.profile.get("provenance") == "simulated"
        for patient in patients
    )
    ordinal_target = target_field in {"wisci_ii", "mas_score"}
    absolute_errors: list[float] = []
    model_signed_errors: list[float] = []
    baseline_errors: list[float] = []
    baseline_signed_errors: list[float] = []
    interval_covered: list[bool] = []
    interval_widths: list[float] = []
    interval_scores: list[float] = []
    ordinal_correct: list[bool] = []
    baseline_ordinal_correct: list[bool] = []
    ordinal_rps: list[float] = []
    baseline_ordinal_rps: list[float] = []
    reasons: Counter[str] = Counter()
    eligible_cases = 0

    outcome_applicable = disease in MEASUREMENT_RULES[target_field].applicable_conditions
    for patient in (measured if outcome_applicable else ()):
        ordered = ordered_eligible_assessments(patient, target_field)
        followup_rows = tuple(
            row
            for row in patient.assessments
            if row.record.get("assessment_stage") == "followup"
        )
        held_out = next(
            (
                row
                for row in ordered
                if row.record.get("assessment_stage") == "followup"
            ),
            None,
        )
        if held_out is None:
            if followup_rows:
                status = followup_rows[-1].measurements[target_field].status
                reasons[f"followup_target_{status}"] += 1
            else:
                reasons["followup_target_missing"] += 1
            continue

        history = tuple(
            row
            for row in ordered
            if row.record.get("assessment_stage") in {"baseline", "interim"}
        )
        if len(history) < 2:
            reasons["insufficient_history_for_holdout"] += 1
            continue

        eligible_cases += 1
        history_patient = replace(patient, assessments=history)
        result = forecaster.forecast_patient(
            history_patient,
            target_field,
            ForecastRequest.next_visit(),
            assessment_history=history,
        )
        if result.status != "available_research_only":
            reasons[result.reason_code or "forecast_unavailable"] += 1
            continue
        if result.point_estimate is None or not _finite(result.point_estimate):
            reasons["invalid_forecast_result"] += 1
            continue

        interval = result.prediction_interval
        lower = interval.get("lower") if interval is not None else None
        upper = interval.get("upper") if interval is not None else None
        nominal_level = interval.get("nominal_level") if interval is not None else None
        actual = held_out.measurements[target_field].value
        if not _finite(actual):
            reasons["invalid_held_out_measurement"] += 1
            continue

        baseline_value = history[-1].measurements[target_field].value
        if ordinal_target:
            distribution = result.predictive_distribution
            if distribution is None:
                reasons["ordinal_predictive_distribution_missing"] += 1
                continue
            model_rps = _ranked_probability_score(distribution, float(actual))
            baseline_distribution = {
                str(category): float(category == float(baseline_value))
                for category in distribution
            }
            baseline_rps = _ranked_probability_score(
                baseline_distribution, float(actual)
            )
            if model_rps is not None and baseline_rps is not None:
                ordinal_rps.append(model_rps)
                baseline_ordinal_rps.append(baseline_rps)
                ordinal_correct.append(float(result.point_estimate) == float(actual))
                baseline_ordinal_correct.append(
                    float(baseline_value) == float(actual)
                )
        else:
            error = float(result.point_estimate) - float(actual)
            absolute_errors.append(abs(error))
            model_signed_errors.append(error)
            if _finite(baseline_value):
                baseline_error = float(baseline_value) - float(actual)
                baseline_errors.append(abs(baseline_error))
                baseline_signed_errors.append(baseline_error)
        if _finite(lower) and _finite(upper) and float(lower) <= float(upper):
            if (
                _finite(nominal_level)
                and math.isclose(
                    float(nominal_level), 0.80, rel_tol=0.0, abs_tol=1.0e-12
                )
            ):
                interval_covered.append(
                    float(lower) <= float(actual) <= float(upper)
                )
                interval_widths.append(float(upper) - float(lower))
                interval_scores.append(
                    _interval_score(
                        float(actual),
                        float(lower),
                        float(upper),
                        float(nominal_level),
                    )
                )
            elif _finite(nominal_level):
                reasons["non_80_percent_interval_not_scored"] += 1

    model_mae = (
        sum(absolute_errors) / len(absolute_errors) if absolute_errors else None
    )
    model_rmse = (
        math.sqrt(
            sum(error * error for error in model_signed_errors)
            / len(model_signed_errors)
        )
        if model_signed_errors
        else None
    )
    baseline_mae = (
        sum(baseline_errors) / len(baseline_errors) if baseline_errors else None
    )
    baseline_rmse = (
        math.sqrt(
            sum(error * error for error in baseline_signed_errors)
            / len(baseline_signed_errors)
        )
        if baseline_signed_errors
        else None
    )
    coverage = (
        sum(interval_covered) / len(interval_covered) if interval_covered else None
    )
    coverage_interval = _wilson_interval(
        sum(interval_covered), len(interval_covered)
    )
    mean_width = (
        sum(interval_widths) / len(interval_widths) if interval_widths else None
    )
    scored_count = len(ordinal_rps) if ordinal_target else len(absolute_errors)
    if not outcome_applicable:
        status = "outcome_not_applicable"
    elif not eligible_cases:
        status = "insufficient_measured_longitudinal_data"
    elif not interval_covered:
        status = "no_predictive_intervals_evaluated"
    else:
        status = "descriptive_evaluation"
    if not interval_covered:
        calibration_status = "not_estimable"
    elif coverage_interval is not None and (
        coverage_interval[1] - coverage_interval[0]
    ) > 0.20:
        calibration_status = "insufficient_precision_for_10_percentage_point_margin"
    else:
        calibration_status = "descriptive_only_not_independently_validated"
    width_quantiles = (
        {
            "minimum": min(interval_widths),
            "p25": _empirical_quantile(interval_widths, 0.25),
            "median": _empirical_quantile(interval_widths, 0.50),
            "p75": _empirical_quantile(interval_widths, 0.75),
            "maximum": max(interval_widths),
        }
        if interval_widths
        else None
    )
    calibration_plot_point = (
        {
            "nominal_coverage": 0.80,
            "observed_coverage": coverage,
            "wilson_95_lower": coverage_interval[0],
            "wilson_95_upper": coverage_interval[1],
            "patient_count": float(len(interval_covered)),
        }
        if coverage is not None and coverage_interval is not None
        else None
    )
    return EvaluationResult(
        disease=disease,
        target_field=target_field,
        protocol="patient-local evidence gate; no cross-patient training; prior plus noise required",
        horizon_kind="next_recorded_visit",
        nominal_interval_level=0.80,
        status=status,
        calibration_status=calibration_status,
        measured_patients_available=len(measured),
        measured_patients_held_out=len(measured) if outcome_applicable else 0,
        simulated_patients_excluded=simulated_count,
        eligible_holdout_cases=eligible_cases,
        forecast_count=scored_count,
        unique_patients_with_forecasts=scored_count,
        unavailable_count=eligible_cases - scored_count,
        unavailable_reason_counts=dict(sorted(reasons.items())),
        model_mae=None if ordinal_target else model_mae,
        model_rmse=None if ordinal_target else model_rmse,
        no_change_baseline_mae=None if ordinal_target else baseline_mae,
        no_change_baseline_rmse=None if ordinal_target else baseline_rmse,
        model_minus_baseline_mae=(
            model_mae - baseline_mae
            if not ordinal_target and model_mae is not None and baseline_mae is not None
            else None
        ),
        predictive_interval_coverage=coverage,
        interval_coverage_count=len(interval_covered),
        unique_patients_with_intervals=len(interval_covered),
        intervals_inside=sum(interval_covered),
        intervals_outside=len(interval_covered) - sum(interval_covered),
        coverage_uncertainty_method=(
            "95% Wilson score interval; one held-out forecast per patient"
        ),
        mean_interval_width=mean_width,
        mean_interval_score=(
            sum(interval_scores) / len(interval_scores)
            if interval_scores
            else None
        ),
        interval_score_count=len(interval_scores),
        interval_width_quantiles=width_quantiles,
        calibration_plot_point=calibration_plot_point,
        coverage_wilson_95_lower=(
            coverage_interval[0] if coverage_interval is not None else None
        ),
        coverage_wilson_95_upper=(
            coverage_interval[1] if coverage_interval is not None else None
        ),
        ordinal_accuracy=(
            sum(ordinal_correct) / len(ordinal_correct)
            if ordinal_correct
            else None
        ),
        ordinal_ranked_probability_score=(
            sum(ordinal_rps) / len(ordinal_rps) if ordinal_rps else None
        ),
        no_change_baseline_ordinal_accuracy=(
            sum(baseline_ordinal_correct) / len(baseline_ordinal_correct)
            if baseline_ordinal_correct
            else None
        ),
        no_change_baseline_ranked_probability_score=(
            sum(baseline_ordinal_rps) / len(baseline_ordinal_rps)
            if baseline_ordinal_rps
            else None
        ),
        patient_level_isolation=True,
        cross_patient_training_used=False,
        clinical_validity_claimed=False,
    )


def evaluate_calibration_matrix(
    patients: Sequence[PreparedPatientData],
    forecaster: A2Forecaster,
    *,
    diseases: Sequence[str] = ("sci",),
) -> tuple[EvaluationResult, ...]:
    """Reuse the LOPO evaluator for SCI outcome-specific next-visit results."""
    results = []
    for disease in diseases:
        if disease != "sci":
            raise ValueError("A2 calibration is SCI-only")
        for target_field in SCI_OUTCOMES:
            results.append(
                evaluate_leave_one_patient_out(
                    patients,
                    target_field,
                    forecaster,
                    disease=disease,
                )
            )
    return tuple(results)


def evaluate_simulated_lopo_matrix(
    patients: Sequence[PreparedPatientData],
    *,
    config: dict[str, Any] | None = None,
) -> tuple[Any, ...]:
    """Run patient-local simulated LOPO across all 7 SCI outcomes.

    Uses each patient's eligible measured anchors and Follow-Up targets
    whenever present, falling back deterministically to configured synthetic
    residuals otherwise. Never trains across patients or claims clinical
    validity.
    """
    from src.ai.a2_simulation_metrics import simulate_lopo_matrix

    return simulate_lopo_matrix(patients, config=config)
