"""Fold-local Bayesian outcome models built only from measured training patients."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real
from typing import Any, Sequence

from src.ai.a2_data import PatientIsolationError
from src.ai.a2_forecaster import ordered_eligible_assessments
from src.ai.a2_preparation import MEASUREMENT_RULES, PreparedPatientData

EXOSTIM_SOURCE_REFERENCES = (
    "doi:10.1186/s12984-025-01545-8",
    "zenodo:10995944",
    "data/processed/sci_active/sci_exostim_priors_by_arm.json",
)

_CONTINUOUS_FAMILIES = {
    "lems": "rounded_bayesian_linear_student_t",
    "scim_iii": "rounded_bayesian_linear_student_t",
    "walk_6m_dist_m": "truncated_bayesian_linear_student_t",
    "tug_sec": "log_bayesian_linear_student_t",
    "walk_10m_speed_ms": "positive_only_log_bayesian_linear_student_t",
}
_ORDINAL_FAMILY = "ordinal_transition_dirichlet"
_EXPECTED_STAGES = ("baseline", "interim", "followup")
_PREDICTOR_COUNT = 3


@dataclass(frozen=True)
class FoldPrediction:
    status: str
    reason_code: str | None
    model_family: str | None
    point_estimate: float | None
    point_estimate_kind: str | None
    prediction_interval: dict[str, Any] | None
    predictive_distribution: dict[str, float] | None
    training_patient_count: int
    contextual_training_count: int
    treatment_arm: str | None
    evidence_refs: tuple[str, ...]
    limitations: tuple[str, ...]


def _finite(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _arm(patient: PreparedPatientData) -> str | None:
    therapies = {
        str(session.record.get("therapy_type", "")).strip().lower()
        for session in patient.sessions
        if session.provenance_eligibility.provenance == "measured"
        and session.record.get("therapy_type")
    }
    if len(therapies) != 1:
        return None
    therapy = next(iter(therapies))
    if "tscs" in therapy:
        return "tscs"
    if "sham" in therapy:
        return "sham"
    return None


def _triplet(
    patient: PreparedPatientData,
    target_field: str,
) -> tuple[float, float, float] | None:
    if (
        patient.profile.get("condition") != "sci"
        or patient.profile.get("provenance") != "measured"
    ):
        return None
    ordered = ordered_eligible_assessments(patient, target_field)
    if len(ordered) != 3:
        return None
    if tuple(row.record.get("assessment_stage") for row in ordered) != _EXPECTED_STAGES:
        return None
    values = tuple(row.measurements[target_field].value for row in ordered)
    if any(not _finite(value) for value in values):
        return None
    return tuple(float(value) for value in values)


def _student_t_cdf(value: float, degrees_freedom: int) -> float:
    if degrees_freedom <= 0:
        raise ValueError("Student-t predictive distribution needs positive degrees of freedom")
    if value == 0:
        return 0.5
    x = degrees_freedom / (degrees_freedom + value * value)
    ibeta = _regularized_incomplete_beta(
        x, degrees_freedom / 2.0, 0.5
    )
    return 1.0 - 0.5 * ibeta if value > 0 else 0.5 * ibeta


def _student_t_quantile(probability: float, degrees_freedom: int) -> float:
    if not 0 < probability < 1:
        raise ValueError("quantile probability must be between zero and one")
    low, high = -1.0, 1.0
    while _student_t_cdf(low, degrees_freedom) > probability:
        low *= 2.0
    while _student_t_cdf(high, degrees_freedom) < probability:
        high *= 2.0
    for _ in range(100):
        middle = (low + high) / 2.0
        if _student_t_cdf(middle, degrees_freedom) < probability:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def _regularized_incomplete_beta(x: float, a: float, b: float) -> float:
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    log_term = (
        math.lgamma(a + b)
        - math.lgamma(a)
        - math.lgamma(b)
        + a * math.log(x)
        + b * math.log1p(-x)
    )
    term = math.exp(log_term)
    if x < (a + 1.0) / (a + b + 2.0):
        return term * _beta_continued_fraction(a, b, x) / a
    return 1.0 - term * _beta_continued_fraction(b, a, 1.0 - x) / b


def _beta_continued_fraction(a: float, b: float, x: float) -> float:
    maximum_iterations = 200
    epsilon = 3.0e-14
    floor = 1.0e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < floor:
        d = floor
    d = 1.0 / d
    result = d
    for iteration in range(1, maximum_iterations + 1):
        doubled = 2 * iteration
        numerator = (
            iteration * (b - iteration) * x
            / ((qam + doubled) * (a + doubled))
        )
        d = 1.0 + numerator * d
        if abs(d) < floor:
            d = floor
        c = 1.0 + numerator / c
        if abs(c) < floor:
            c = floor
        d = 1.0 / d
        result *= d * c
        numerator = (
            -(a + iteration) * (qab + iteration) * x
            / ((a + doubled) * (qap + doubled))
        )
        d = 1.0 + numerator * d
        if abs(d) < floor:
            d = floor
        c = 1.0 + numerator / c
        if abs(c) < floor:
            c = floor
        d = 1.0 / d
        delta = d * c
        result *= delta
        if abs(delta - 1.0) < epsilon:
            return result
    raise ArithmeticError("incomplete beta continued fraction did not converge")


def _invert(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    size = len(matrix)
    augmented = [
        [float(value) for value in row]
        + [1.0 if row_index == column else 0.0 for column in range(size)]
        for row_index, row in enumerate(matrix)
    ]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1.0e-12:
            raise ArithmeticError("training design matrix is rank deficient")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            multiplier = augmented[row][column]
            augmented[row] = [
                value - multiplier * pivot_value
                for value, pivot_value in zip(augmented[row], augmented[column])
            ]
    return [row[size:] for row in augmented]


def _linear_predictive_parameters(
    training: Sequence[tuple[float, float, float]],
    baseline: float,
    interim: float,
    *,
    log_outcome: bool,
) -> tuple[float, float, int] | None:
    if len(training) < _PREDICTOR_COUNT + 2:
        return None
    predictors = [(row[0], row[1]) for row in training]
    means = [
        sum(row[index] for row in predictors) / len(predictors)
        for index in range(2)
    ]
    scales = []
    for index in range(2):
        variance = sum(
            (row[index] - means[index]) ** 2 for row in predictors
        ) / max(1, len(predictors) - 1)
        scales.append(math.sqrt(variance))
    if any(scale <= 0 for scale in scales):
        return None

    design = [
        [
            1.0,
            (before - means[0]) / scales[0],
            (current - means[1]) / scales[1],
        ]
        for before, current, _ in training
    ]
    target = [
        math.log(after) if log_outcome else after
        for _, _, after in training
    ]
    if any(not math.isfinite(value) for value in target):
        return None

    xtx = [
        [
            sum(row[left] * row[right] for row in design)
            for right in range(_PREDICTOR_COUNT)
        ]
        for left in range(_PREDICTOR_COUNT)
    ]
    try:
        inverse = _invert(xtx)
    except ArithmeticError:
        return None
    xty = [
        sum(row[column] * response for row, response in zip(design, target))
        for column in range(_PREDICTOR_COUNT)
    ]
    coefficients = [
        sum(inverse[row][column] * xty[column] for column in range(_PREDICTOR_COUNT))
        for row in range(_PREDICTOR_COUNT)
    ]
    forecast_vector = [
        1.0,
        (baseline - means[0]) / scales[0],
        (interim - means[1]) / scales[1],
    ]
    predictive_mean = sum(
        coefficient * value for coefficient, value in zip(coefficients, forecast_vector)
    )
    leverage = sum(
        forecast_vector[left]
        * inverse[left][right]
        * forecast_vector[right]
        for left in range(_PREDICTOR_COUNT)
        for right in range(_PREDICTOR_COUNT)
    )
    residuals = [
        response - sum(
            coefficient * value for coefficient, value in zip(coefficients, row)
        )
        for row, response in zip(design, target)
    ]
    degrees_freedom = len(training) - _PREDICTOR_COUNT
    residual_variance = sum(value * value for value in residuals) / degrees_freedom
    if not math.isfinite(residual_variance) or residual_variance <= 0 or leverage < 0:
        return None
    predictive_scale = math.sqrt(residual_variance * (1.0 + leverage))
    return predictive_mean, predictive_scale, degrees_freedom


def _continuous_interval(
    mean: float,
    scale: float,
    degrees_freedom: int,
    *,
    minimum: float | None = None,
) -> tuple[float, float, float]:
    lower_cdf = (
        _student_t_cdf((minimum - mean) / scale, degrees_freedom)
        if minimum is not None
        else 0.0
    )
    upper_cdf = 1.0
    if not lower_cdf < upper_cdf:
        raise ArithmeticError("predictive distribution has no mass in the valid range")

    def quantile(probability: float) -> float:
        adjusted = lower_cdf + probability * (upper_cdf - lower_cdf)
        return mean + scale * _student_t_quantile(adjusted, degrees_freedom)

    return quantile(0.5), quantile(0.1), quantile(0.9)


def _rounded_score_distribution(
    mean: float,
    scale: float,
    degrees_freedom: int,
    maximum: int,
) -> tuple[float, float, float, dict[str, float]]:
    boundaries = [-math.inf]
    boundaries.extend(value + 0.5 for value in range(maximum))
    boundaries.append(math.inf)
    category_probabilities = []
    for lower, upper in zip(boundaries, boundaries[1:]):
        lower_cdf = (
            0.0
            if lower == -math.inf
            else _student_t_cdf((lower - mean) / scale, degrees_freedom)
        )
        upper_cdf = (
            1.0
            if upper == math.inf
            else _student_t_cdf((upper - mean) / scale, degrees_freedom)
        )
        category_probabilities.append(max(0.0, upper_cdf - lower_cdf))
    total = sum(category_probabilities)
    if total <= 0:
        raise ArithmeticError("rounded predictive distribution has no mass")
    probabilities = [value / total for value in category_probabilities]
    category_values = list(range(maximum + 1))
    distribution = {
        str(category): probability
        for category, probability in zip(category_values, probabilities)
    }
    median = _discrete_quantile(category_values, probabilities, 0.5)
    lower = _discrete_quantile(category_values, probabilities, 0.1)
    upper = _discrete_quantile(category_values, probabilities, 0.9)
    return float(median), float(lower), float(upper), distribution


def _discrete_quantile(
    categories: Sequence[float],
    probabilities: Sequence[float],
    quantile: float,
) -> float:
    cumulative = 0.0
    for category, probability in zip(categories, probabilities):
        cumulative += probability
        if cumulative >= quantile:
            return float(category)
    return float(categories[-1])


def _ordinal_prediction(
    patient: PreparedPatientData,
    target_field: str,
    baseline: float,
    interim: float,
    training: Sequence[tuple[float, float, float]],
) -> FoldPrediction:
    rule = MEASUREMENT_RULES[target_field]
    if rule.allowed_values is not None:
        categories = sorted(float(value) for value in rule.allowed_values)
    else:
        if rule.minimum is None or rule.maximum is None:
            return _unavailable("ordinal_scale_not_documented")
        categories = [
            float(value)
            for value in range(int(rule.minimum), int(rule.maximum) + 1)
        ]
    favorable_direction = -1.0 if target_field == "mas_score" else 1.0
    change = (interim - baseline) * favorable_direction
    direction = 1 if change > 0 else -1 if change < 0 else 0
    matches = [
        after
        for before, current, after in training
        if current == interim
        and (1 if (current - before) * favorable_direction > 0 else
             -1 if (current - before) * favorable_direction < 0 else 0) == direction
    ]
    counts = {category: 0.5 for category in categories}
    for outcome in matches:
        counts[float(outcome)] += 1.0
    total = sum(counts.values())
    probabilities = [counts[category] / total for category in categories]
    distribution = {
        str(category): probability
        for category, probability in zip(categories, probabilities)
    }
    mode_index = max(range(len(categories)), key=lambda index: probabilities[index])
    point = categories[mode_index]
    lower = _discrete_quantile(categories, probabilities, 0.1)
    upper = _discrete_quantile(categories, probabilities, 0.9)
    return FoldPrediction(
        status="available_research_only",
        reason_code=None,
        model_family=_ORDINAL_FAMILY,
        point_estimate=point,
        point_estimate_kind="predictive_mode",
        prediction_interval={
            "lower": lower,
            "upper": upper,
            "nominal_level": 0.80,
            "interval_type": "posterior_predictive",
            "quantile_method": "equal_tailed_discrete",
            "calibration_status": "not_empirically_validated",
        },
        predictive_distribution=distribution,
        training_patient_count=len(training),
        contextual_training_count=len(matches),
        treatment_arm=_arm(patient),
        evidence_refs=EXOSTIM_SOURCE_REFERENCES,
        limitations=(
            "Jeffreys Dirichlet prior over documented ordinal categories.",
            "Exact current-level and prior-direction matching may leave a diffuse prior-dominated forecast.",
            "Nominal 80% intervals are not empirically calibrated.",
            "Research-only; no clinical validity or treatment recommendation is established.",
        ),
    )


def _unavailable(
    reason_code: str,
    *,
    model_family: str | None = None,
    training_count: int = 0,
    treatment_arm: str | None = None,
) -> FoldPrediction:
    return FoldPrediction(
        status="unavailable",
        reason_code=reason_code,
        model_family=model_family,
        point_estimate=None,
        point_estimate_kind=None,
        prediction_interval=None,
        predictive_distribution=None,
        training_patient_count=training_count,
        contextual_training_count=0,
        treatment_arm=treatment_arm,
        evidence_refs=(),
        limitations=(
            "No fabricated parameter, date, or patient measurement is used.",
            "No clinical-validity or treatment-benefit claim is made.",
        ),
    )


def predict_from_exostim_training_fold(
    patient: PreparedPatientData,
    target_field: str,
    history: Sequence[Any],
    training_patients: Sequence[PreparedPatientData],
) -> FoldPrediction:
    """Fit a fold-local posterior predictive model, excluding the target patient."""
    model_family = _CONTINUOUS_FAMILIES.get(target_field)
    if target_field == "walk_10m_speed_ms":
        model_family = _CONTINUOUS_FAMILIES[target_field]
    elif target_field in {"wisci_ii", "mas_score"}:
        model_family = _ORDINAL_FAMILY
    elif model_family is None:
        return _unavailable("unsupported_outcome")

    if (
        patient.profile.get("condition") != "sci"
        or patient.profile.get("provenance") != "measured"
    ):
        return _unavailable("measured_sci_patient_required", model_family=model_family)
    if any(row.record.get("patient_id") != patient.patient_id for row in history):
        raise PatientIsolationError("Forecast history is not patient-scoped.")
    if len(history) != 2 or tuple(
        row.record.get("assessment_stage") for row in history
    ) != ("baseline", "interim"):
        return _unavailable(
            "supported_next_visit_origin_is_baseline_and_interim",
            model_family=model_family,
        )
    if any(
        row.provenance_eligibility.provenance != "measured"
        or not row.measurements[target_field].eligible_for_forecast
        for row in history
    ):
        return _unavailable(
            "history_contains_ineligible_or_non_measured_observations",
            model_family=model_family,
        )
    baseline = history[0].measurements[target_field].value
    interim = history[1].measurements[target_field].value
    if not _finite(baseline) or not _finite(interim):
        return _unavailable("invalid_or_missing_patient_history", model_family=model_family)

    arm = _arm(patient)
    if arm is None:
        return _unavailable(
            "randomized_exostim_arm_unavailable",
            model_family=model_family,
        )
    seen_ids: set[str] = set()
    training_rows: list[tuple[float, float, float]] = []
    for candidate in training_patients:
        if candidate.patient_id == patient.patient_id:
            raise PatientIsolationError(
                "The held-out patient must not appear in its training cohort."
            )
        if candidate.patient_id in seen_ids:
            raise ValueError("training cohort contains duplicate patient IDs")
        seen_ids.add(candidate.patient_id)
        if (
            candidate.profile.get("condition") != "sci"
            or candidate.profile.get("provenance") != "measured"
            or _arm(candidate) != arm
        ):
            continue
        if (
            target_field == "walk_10m_speed_ms"
            and any(
                row.measurements[target_field].status
                == "interpretation_unknown_requires_confirmation"
                for row in candidate.assessments
                if target_field in row.measurements
            )
        ):
            continue
        triplet = _triplet(candidate, target_field)
        if triplet is not None:
            training_rows.append(triplet)

    if len(training_rows) < _PREDICTOR_COUNT + 2:
        return _unavailable(
            "insufficient_same_arm_training_patients",
            model_family=model_family,
            training_count=len(training_rows),
            treatment_arm=arm,
        )
    if target_field == "walk_10m_speed_ms" and any(
        row.measurements[target_field].status
        == "interpretation_unknown_requires_confirmation"
        for row in history
    ):
        return _unavailable(
            "10mwt_zero_requires_status_aware_model",
            model_family=model_family,
            training_count=len(training_rows),
            treatment_arm=arm,
        )

    if target_field in {"wisci_ii", "mas_score"}:
        return _ordinal_prediction(
            patient,
            target_field,
            float(baseline),
            float(interim),
            training_rows,
        )

    use_log = target_field in {"tug_sec", "walk_10m_speed_ms"}
    if use_log and (
        float(baseline) <= 0
        or float(interim) <= 0
        or any(any(value <= 0 for value in row) for row in training_rows)
    ):
        return _unavailable(
            "positive_values_required_for_log_outcome",
            model_family=model_family,
            training_count=len(training_rows),
            treatment_arm=arm,
        )
    parameters = _linear_predictive_parameters(
        training_rows,
        float(baseline),
        float(interim),
        log_outcome=use_log,
    )
    if parameters is None:
        return _unavailable(
            "posterior_predictive_parameters_not_estimable",
            model_family=model_family,
            training_count=len(training_rows),
            treatment_arm=arm,
        )
    predictive_mean, predictive_scale, degrees_freedom = parameters

    if target_field in {"lems", "scim_iii"}:
        maximum = int(MEASUREMENT_RULES[target_field].maximum or 0)
        point, lower, upper, distribution = _rounded_score_distribution(
            predictive_mean,
            predictive_scale,
            degrees_freedom,
            maximum,
        )
        interval = {
            "lower": lower,
            "upper": upper,
            "nominal_level": 0.80,
            "interval_type": "posterior_predictive",
            "quantile_method": "equal_tailed_rounded_student_t",
            "calibration_status": "not_empirically_validated",
        }
        point_kind = "predictive_median_category"
    elif use_log:
        log_point, log_lower, log_upper = _continuous_interval(
            predictive_mean, predictive_scale, degrees_freedom
        )
        point, lower, upper = (
            math.exp(log_point),
            math.exp(log_lower),
            math.exp(log_upper),
        )
        distribution = None
        interval = {
            "lower": lower,
            "upper": upper,
            "nominal_level": 0.80,
            "interval_type": "posterior_predictive",
            "quantile_method": "equal_tailed_student_t_on_log_outcome",
            "calibration_status": "not_empirically_validated",
        }
        point_kind = "predictive_median"
    else:
        point, lower, upper = _continuous_interval(
            predictive_mean,
            predictive_scale,
            degrees_freedom,
            minimum=0.0,
        )
        distribution = None
        interval = {
            "lower": lower,
            "upper": upper,
            "nominal_level": 0.80,
            "interval_type": "posterior_predictive",
            "quantile_method": "equal_tailed_truncated_student_t",
            "calibration_status": "not_empirically_validated",
        }
        point_kind = "predictive_median"

    approximate_range_review = (
        target_field == "walk_6m_dist_m" and upper > 700
    )
    limitations = [
        "Arm-specific training-fold Bayesian regression; the fitted residual variance is predictive dispersion, not measurement error.",
        "Reference prior p(beta, variance) is proportional to 1/variance; no fixed clinical parameters are hardcoded.",
        "Nominal 80% posterior predictive intervals are not empirically calibrated.",
        "Research-only prognostic association; no treatment-effect or clinical-validity claim.",
    ]
    if target_field == "walk_10m_speed_ms":
        limitations.append(
            "Conditional on three positive recorded speeds; zero/status observations are excluded and not interpreted."
        )
    if target_field == "walk_6m_dist_m" and (
        float(baseline) == 0
        or float(interim) == 0
        or any(0.0 in row for row in training_rows)
    ):
        limitations.append(
            "Recorded 6MWT zeros are retained under Step 2 eligibility; their functional-status meaning has not been independently confirmed."
        )
    if approximate_range_review:
        limitations.append(
            "Upper interval exceeds the documented approximate 6MWT range and requires review."
        )
    return FoldPrediction(
        status="available_research_only",
        reason_code=None,
        model_family=model_family,
        point_estimate=float(point),
        point_estimate_kind=point_kind,
        prediction_interval=interval,
        predictive_distribution=distribution,
        training_patient_count=len(training_rows),
        contextual_training_count=len(training_rows),
        treatment_arm=arm,
        evidence_refs=EXOSTIM_SOURCE_REFERENCES,
        limitations=tuple(limitations),
    )
