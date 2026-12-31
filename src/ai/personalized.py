"""AI 2 research model. Fit one history per call. No patient state survives the call."""
from math import log, sqrt
from typing import Literal

from pydantic import Field, StrictFloat, StrictInt

from src.contracts.context import Identifier
from src.contracts.schemas import Contract, ForecastResult, OUTCOME_UNITS

VERSION = "a2-local-nig-2"
MIN_VISITS = 6
MIN_ERRORS = 8
Target = Literal["mean_speed_ms", "cadence_steps_min"]


class Visit(Contract):
    patient_id: Identifier
    session_id: Identifier
    number: StrictInt = Field(gt=0)
    outcome: StrictFloat = Field(ge=0)
    # Only the two simulation adapters may supply observations to this model.
    provenance: Literal["simulated"]
    factors: dict[Identifier, StrictFloat]


class Projection(Contract):
    forecast: ForecastResult
    origin: StrictInt
    target_visit: StrictInt
    used_sessions: tuple[Identifier, ...]
    active_factors: tuple[str, ...] = ()
    omitted_factors: tuple[str, ...] = ()
    last_value: StrictFloat | None = None
    change_from_last: StrictFloat | None = None
    calibration_count: StrictInt = Field(0, ge=0)
    interval_multiplier: StrictFloat = Field(1., ge=1)
    clinical_recommendation: Literal[False] = False
    requires_clinician_signoff: Literal[True] = True


def unavailable(pid, metric, origin, reason, provenance, *, blocked=False, horizon=1):
    return Projection(origin=origin, target_visit=origin+horizon, used_sessions=(),
        forecast=ForecastResult(patient_id=pid, target_metric=metric, unit=OUTCOME_UNITS[metric], horizon_visits=horizon,
            status="blocked" if blocked else "unavailable", reason_code=reason,
            input_provenance=provenance, provenance="calculated", model_version=VERSION))


def _fit(rows: list[Visit], metric: Target, *, horizon, contextual, extended) -> Projection:
    """Predict at the last observed context. Multi-step projections require explicit visit labels."""
    import numpy as np
    from scipy.stats import t

    if not rows or type(horizon) is not int or not 1 <= horizon <= 8:
        raise ValueError("Expected history and a 1–8 visit horizon")
    latest = rows[-1]
    pid = latest.patient_id
    if (any(r.patient_id != pid for r in rows)
            or len({r.session_id for r in rows}) != len(rows)
            or any(a.number >= b.number for a,b in zip(rows, rows[1:]))):
        raise ValueError("Expected ordered, distinct visits for one patient")
    if len(rows) < MIN_VISITS:
        return unavailable(pid, metric, latest.number, "insufficient_comparable_visits", "simulated", horizon=horizon)
    # Restrict features by endpoint. No notes, future planned dose, target-derived
    # step counts or values from a different patient enter this matrix.
    allowed = {
        "mean_speed_ms": ("assistance_setting_pct", "duration_min", "adaptive_mode"),
        "cadence_steps_min": ("delivered_pct", "requested_pct", "fatigue", "pain",
                              "sleep_hours", "peak_current_a", "peak_temperature_c"),
    }[metric]
    if metric == "cadence_steps_min" and extended:
        allowed += ("heart_rate_bpm", "respiratory_rate_bpm")
    columns = [np.ones(len(rows)), np.log([r.number for r in rows])]
    future = [1., log(latest.number+horizon)]
    active, omitted = [], []
    standardized = {}
    for name in allowed:
        if not contextual or any(name not in r.factors for r in rows):
            omitted.append(name)
            continue
        x = np.array([r.factors[name] for r in rows])
        if np.ptp(x) < 1e-8:
            omitted.append(name)
            continue
        z = (x-x.mean()) / x.std()
        standardized[name] = z
        columns.append(z)
        future.append(z[-1])
        active.append(name)

    # Center before multiplying. Missing or constant inputs cannot establish
    # how the association with assistance varies across intake states.
    if metric == "cadence_steps_min" and extended:
        for state in ("fatigue", "heart_rate_bpm", "respiratory_rate_bpm"):
            name = state + "_x_delivered_pct"
            if state not in standardized or "delivered_pct" not in standardized:
                omitted.append(name)
                continue
            product = standardized[state] * standardized["delivered_pct"]
            if product.std() < 1e-8:
                omitted.append(name)
                continue
            interaction = (product - product.mean()) / product.std()
            columns.append(interaction)
            future.append(interaction[-1])
            active.append(name)

    # Normal-inverse-gamma Bayesian regression, y = intercept + slope*log(visit)
    # + regularized context terms. Strong shrinkage limits swings on short histories.
    # These assumptions are for simulation only. No fitted population coefficients.
    design = np.column_stack(columns)
    y = np.array([r.outcome for r in rows])
    prior_precision = np.diag([1e-6, .05] + [16.] * len(active))
    precision = design.T @ design + prior_precision
    beta = np.linalg.solve(precision, design.T @ y)
    residual = y - design @ beta
    noise_scale = {"mean_speed_ms": .012, "cadence_steps_min": 3.0}[metric]
    shape = 2. + len(rows)/2
    rate = noise_scale**2 + .5*(residual @ residual + beta @ prior_precision @ beta)
    # Include future observation noise as well as uncertainty in the fitted mean.
    target = np.array(future)
    mean = float(target @ beta)
    scale = sqrt(rate / shape * (1 + target @ np.linalg.solve(precision, target)))
    radius = float(t.ppf(.90, 2*shape)) * scale
    if not np.isfinite([mean, radius]).all() or mean-radius < 0:
        return unavailable(pid, metric, latest.number, "outside_model_domain", "simulated", horizon=horizon)
    variant = "trend" if not contextual else "context"
    if contextual and extended and metric == "cadence_steps_min":
        variant = "interaction"
    result = ForecastResult(
        patient_id=pid, target_metric=metric, unit=OUTCOME_UNITS[metric], horizon_visits=horizon,
        input_provenance="simulated", provenance="calculated", model_version=VERSION+"-"+variant,
        status="available_simulated_demo_only", calibration_status="uncalibrated_simulation",
        predicted_mean=mean, ci_lower_80=mean-radius, ci_upper_80=mean+radius,
        limitations=("Assumes latest observed conditions persist.",
                     "Assisted performance only. Cannot estimate neurological recovery or treatment effects.",
                     "Nominal interval excludes future changes in context."))
    return Projection(forecast=result, origin=latest.number, target_visit=latest.number+horizon,
        used_sessions=tuple(r.session_id for r in rows), active_factors=active, omitted_factors=omitted,
        last_value=latest.outcome, change_from_last=mean-latest.outcome)


def project(rows: list[Visit], metric: Target, *, horizon=1, contextual=True, extended=True) -> Projection:
    """Widen intervals using earlier errors for this patient and horizon only."""
    options = dict(horizon=horizon, contextual=contextual, extended=extended)
    projection = _fit(rows, metric, **options)
    forecast = projection.forecast
    if forecast.predicted_mean is None:
        return projection

    # Refit each historical prefix, including feature selection and scaling.
    # Visit labels can skip excluded recordings, so positional offsets are unsafe.
    observed = {r.number: r.outcome for r in rows}
    scores = []
    for end in range(MIN_VISITS, len(rows)):
        target = rows[end-1].number + horizon
        if target not in observed:
            continue
        prior = _fit(rows[:end], metric, **options).forecast
        if prior.predicted_mean is None:
            continue
        radius = prior.ci_upper_80 - prior.predicted_mean
        if radius > 0:
            scores.append(abs(observed[target] - prior.predicted_mean) / radius)

    count = len(scores)
    if count < MIN_ERRORS:
        return projection.model_copy(update={"calibration_count": count})

    # Use the finite-sample 80% rank. Serial dependence prevents a coverage
    # guarantee, and a run of easy observations must not narrow the base interval.
    rank = (4 * (count + 1) + 4) // 5
    multiplier = max(1., sorted(scores)[rank-1])
    mean = forecast.predicted_mean
    radius = (forecast.ci_upper_80 - mean) * multiplier
    if mean < radius:
        return unavailable(forecast.patient_id, metric, projection.origin,
                           "outside_model_domain", "simulated", horizon=horizon)
    adjusted = ForecastResult.model_validate({
        **forecast.model_dump(), "ci_lower_80": mean-radius, "ci_upper_80": mean+radius,
        "calibration_status": "rolling_simulation",
        "limitations": (*forecast.limitations, "Historical adjustment cannot guarantee 80% coverage."),
    })
    return projection.model_copy(update={"forecast": adjusted, "calibration_count": count,
                                         "interval_multiplier": multiplier})
