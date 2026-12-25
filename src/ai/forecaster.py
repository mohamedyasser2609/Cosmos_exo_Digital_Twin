"""M2-3: SCI-only, patient-isolated forecasting interface.

Provides:
1. Next-recorded-visit forecasting with 80% posterior predictive intervals where
   measured SCI evidence / fold-local data permits, via ``A2Service`` and
   ``A2Forecaster``.
2. Explicit blocking of unsupported 4-8 week calendar forecasts (missing dates).
3. A single-patient Bayesian log-time model ``y(t) = y0 + beta * ln(1 + t)``
   with zero cross-patient reads, strictly gated so simulated sessions remain
   labeled ``available_simulated_demo_only`` and never count as clinical evidence.
"""

from __future__ import annotations

import math
from datetime import date
from dataclasses import asdict, dataclass
from numbers import Real
from statistics import NormalDist
from typing import Any, Mapping, Sequence

from src.ai.a2_data import A2DataLoader, PatientIsolationError
from src.ai.a2_forecaster import (
    A2Forecaster,
    ForecastRequest,
    ForecastResult,
    ReviewedModelEvidence,
)
from src.ai.a2_preparation import PreparedPatientData
from src.ai.a2_service import A2Service
from src.ai.a2_source_status import ExostimSourceStatusOverlay
from src.ai.build_priors import load_active_reviewed_evidence, load_clean_priors, load_prototype_forecast_evidence

_Z_90 = NormalDist().inv_cdf(0.90)


def _finite(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _invert_2x2(matrix: Sequence[Sequence[float]]) -> tuple[tuple[float, float], tuple[float, float]]:
    if len(matrix) != 2 or any(len(row) != 2 for row in matrix):
        raise ValueError("expected a 2x2 matrix")
    a, b = float(matrix[0][0]), float(matrix[0][1])
    c, d = float(matrix[1][0]), float(matrix[1][1])
    det = a * d - b * c
    if not math.isfinite(det) or det <= 0.0:
        raise ValueError("2x2 covariance/precision matrix must be positive definite")
    return (
        (d / det, -b / det),
        (-c / det, a / det),
    )


@dataclass(frozen=True)
class LogTimeForecastResult:
    """Single-patient ``y(t) = y0 + beta * ln(1 + t)`` Bayesian forecast output."""

    patient_id: str
    target_field: str
    target_session: int | None
    sessions_observed: int
    status: str
    reason_code: str | None
    point_estimate: float | None
    prediction_interval: dict[str, Any] | None
    posterior_mean: tuple[float, float] | None
    posterior_covariance: tuple[tuple[float, float], tuple[float, float]] | None
    model_family: str
    input_provenance: str
    simulated_only: bool
    cross_patient_reads: int
    clinical_validity_claimed: bool
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def fit_single_patient_log_time(
    patient: PreparedPatientData,
    target_field: str,
    *,
    observations: Sequence[tuple[int, float]] | None = None,
    target_session: int | None = None,
    prior_mean: Sequence[float] | None = None,
    prior_covariance: Sequence[Sequence[float]] | None = None,
    observation_noise_variance: float | None = None,
    allow_simulated_demo: bool = False,
) -> LogTimeForecastResult:
    """Fit ``y(t) = y0 + beta * ln(1 + t)`` using ONLY one patient's sessions.

    No other patient's data is read. Measured patients require verified
    longitudinal session outcomes and independently reviewed parameters;
    simulated patients are permitted only when ``allow_simulated_demo=True`` and
    are explicitly marked ``available_simulated_demo_only``.
    """
    patient_id = patient.patient_id
    if patient.profile.get("patient_id") != patient_id:
        raise PatientIsolationError("Prepared profile does not match patient scope.")
    if any(row.record.get("patient_id") != patient_id for row in patient.assessments):
        raise PatientIsolationError("Prepared assessments violate single-patient scope.")
    if any(row.record.get("patient_id") != patient_id for row in patient.sessions):
        raise PatientIsolationError("Prepared sessions violate single-patient scope.")

    condition = patient.profile.get("condition")
    provenance = str(patient.profile.get("provenance") or "unknown")
    base_limitations = (
        "Single-patient fit only; zero cross-patient reads.",
        "Nominal 80% predictive intervals are not empirically clinically validated.",
    )

    def blocked(reason_code: str, *, simulated_only: bool = False) -> LogTimeForecastResult:
        return LogTimeForecastResult(
            patient_id=patient_id,
            target_field=target_field,
            target_session=target_session,
            sessions_observed=len(observations or ()),
            status="unavailable",
            reason_code=reason_code,
            point_estimate=None,
            prediction_interval=None,
            posterior_mean=None,
            posterior_covariance=None,
            model_family="bayesian_log_time_linear",
            input_provenance=provenance,
            simulated_only=simulated_only,
            cross_patient_reads=0,
            clinical_validity_claimed=False,
            limitations=base_limitations,
        )

    if condition != "sci":
        return blocked("clinical_forecasting_requires_sci")

    if provenance == "simulated":
        if not allow_simulated_demo:
            return blocked("clinical_forecasting_requires_measured_sci")
    elif provenance == "measured":
        if observations is None:
            return blocked("no_longitudinal_session_outcome_history")
        if prior_mean is None or prior_covariance is None or observation_noise_variance is None:
            return blocked("no_independent_prior_and_noise_evidence_configured")
    else:
        return blocked("clinical_forecasting_requires_measured_sci")

    if observations is None or not observations:
        return blocked("no_session_observations_supplied", simulated_only=(provenance == "simulated"))

    clean_obs: list[tuple[int, float]] = []
    seen_sessions: set[int] = set()
    for t_val, y_val in observations:
        if (
            not _finite(t_val)
            or float(t_val) < 0
            or not _finite(y_val)
        ):
            return blocked("invalid_session_observation", simulated_only=(provenance == "simulated"))
        if t_val in seen_sessions:
            return blocked("duplicate_session_number", simulated_only=(provenance == "simulated"))
        seen_sessions.add(t_val)
        clean_obs.append((t_val, float(y_val)))

    clean_obs.sort(key=lambda item: item[0])
    actual_target_session = (
        target_session if target_session is not None else clean_obs[-1][0] + 1
    )
    if (
        not _finite(actual_target_session)
        or float(actual_target_session) < 0
    ):
        return blocked("invalid_target_session", simulated_only=(provenance == "simulated"))

    if prior_mean is None or prior_covariance is None or observation_noise_variance is None:
        return blocked("missing_prior_or_noise_parameters", simulated_only=(provenance == "simulated"))
    if (
        len(prior_mean) != 2
        or not all(_finite(v) for v in prior_mean)
        or not _finite(observation_noise_variance)
        or float(observation_noise_variance) <= 0.0
    ):
        return blocked("invalid_prior_or_noise_parameters", simulated_only=(provenance == "simulated"))

    sigma2 = float(observation_noise_variance)
    inv_sigma2 = 1.0 / sigma2
    inv_cov0 = _invert_2x2(prior_covariance)
    mu0 = (float(prior_mean[0]), float(prior_mean[1]))

    # Compute precision_n = Sigma0^-1 + sigma^-2 * Phi^T Phi
    s00 = inv_cov0[0][0]
    s01 = inv_cov0[0][1]
    s10 = inv_cov0[1][0]
    s11 = inv_cov0[1][1]
    rhs0 = inv_cov0[0][0] * mu0[0] + inv_cov0[0][1] * mu0[1]
    rhs1 = inv_cov0[1][0] * mu0[0] + inv_cov0[1][1] * mu0[1]

    for t_val, y_val in clean_obs:
        x1 = math.log1p(float(t_val))
        s00 += inv_sigma2
        s01 += inv_sigma2 * x1
        s10 += inv_sigma2 * x1
        s11 += inv_sigma2 * x1 * x1
        rhs0 += inv_sigma2 * y_val
        rhs1 += inv_sigma2 * x1 * y_val

    post_cov = _invert_2x2(((s00, s01), (s10, s11)))
    post_mean = (
        post_cov[0][0] * rhs0 + post_cov[0][1] * rhs1,
        post_cov[1][0] * rhs0 + post_cov[1][1] * rhs1,
    )

    x_target = math.log1p(float(actual_target_session))
    point = post_mean[0] + post_mean[1] * x_target
    epistemic_var = (
        post_cov[0][0]
        + 2.0 * x_target * post_cov[0][1]
        + x_target * x_target * post_cov[1][1]
    )
    pred_var = sigma2 + max(0.0, epistemic_var)
    pred_sd = math.sqrt(pred_var)
    lower = point - _Z_90 * pred_sd
    upper = point + _Z_90 * pred_sd

    simulated_only = provenance == "simulated"
    limitations = base_limitations + (
        ("Synthetic software demonstration only; not clinical evidence.",)
        if simulated_only
        else ()
    )
    return LogTimeForecastResult(
        patient_id=patient_id,
        target_field=target_field,
        target_session=actual_target_session,
        sessions_observed=len(clean_obs),
        status="available_simulated_demo_only" if simulated_only else "available_research_only",
        reason_code=None,
        point_estimate=point,
        prediction_interval={
            "lower": lower,
            "upper": upper,
            "width": upper - lower,
            "nominal_level": 0.80,
            "interval_type": "posterior_predictive",
            "calibration_status": "not_empirically_validated",
        },
        posterior_mean=post_mean,
        posterior_covariance=post_cov,
        model_family="bayesian_log_time_linear",
        input_provenance=provenance,
        simulated_only=simulated_only,
        cross_patient_reads=0,
        clinical_validity_claimed=False,
        limitations=limitations,
    )


class PatientIsolatedForecaster:
    """High-level M2-3 SCI-only, patient-isolated forecasting interface."""

    def __init__(
        self,
        loader: A2DataLoader | None = None,
        *,
        evidence_registry: Mapping[str, ReviewedModelEvidence] | None = None,
        source_status_overlay: ExostimSourceStatusOverlay | None = None,
        use_source_status_overlay: bool = True,
    ) -> None:
        actual_loader = loader or A2DataLoader()
        registry = (
            dict(evidence_registry)
            if evidence_registry is not None
            else {
                **load_active_reviewed_evidence(),
                **load_prototype_forecast_evidence(),
            }
        )
        self._forecaster = A2Forecaster(evidence_registry=registry)
        self._service = A2Service(
            actual_loader,
            forecaster=self._forecaster,
            source_status_overlay=source_status_overlay,
            use_source_status_overlay=use_source_status_overlay,
        )

    def forecast_next_visit(
        self,
        patient_id: str,
        target_field: str,
        *,
        origin_stage: str | None = None,
    ) -> dict[str, Any]:
        """Forecast next recorded visit with 80% uncertainty interval where evidence permits."""
        request = ForecastRequest.next_visit(origin_stage=origin_stage)
        return self._service.forecast(patient_id, target_field, request)

    def forecast_calendar_weeks(
        self,
        patient_id: str,
        target_field: str,
        weeks: int,
        *,
        origin_stage: str | None = None,
    ) -> dict[str, Any]:
        """Block unsupported 4-8 week calendar forecasts without fabricating dates."""
        request = ForecastRequest.calendar_weeks(weeks, origin_stage=origin_stage)
        return self._service.forecast(patient_id, target_field, request)

    def forecast_single_patient_log_time(
        self,
        patient_id: str,
        target_field: str,
        *,
        observations: Sequence[tuple[int, float]] | None = None,
        target_session: int | None = None,
        prior_mean: Sequence[float] | None = None,
        prior_covariance: Sequence[Sequence[float]] | None = None,
        observation_noise_variance: float | None = None,
        allow_simulated_demo: bool = False,
    ) -> dict[str, Any]:
        """Run single-patient ``y(t) = y0 + beta * ln(1 + t)`` with zero cross-patient reads."""
        patient = self._service._preparer.prepare_patient(patient_id)
        return fit_single_patient_log_time(
            patient,
            target_field,
            observations=observations,
            target_session=target_session,
            prior_mean=prior_mean,
            prior_covariance=prior_covariance,
            observation_noise_variance=observation_noise_variance,
            allow_simulated_demo=allow_simulated_demo,
        ).to_dict()

    def forecast_simulated_progress(
        self, patient_id: str, target_field: str = "walk_10m_speed_ms"
    ) -> dict[str, Any]:
        """Audit simulated session speed without treating it as a standardized 10MWT."""
        patient = self._service._preparer.prepare_patient(patient_id)
        if patient.profile.get("provenance") != "simulated":
            raise ValueError("This demo endpoint only accepts explicitly simulated patients.")
        if target_field != "walk_10m_speed_ms":
            raise ValueError("Per-session simulated outcome currently supports 10MWT speed only.")
        sessions = sorted(
            (row.record for row in patient.sessions
             if row.provenance_eligibility.provenance == "simulated"
             and _finite(row.record.get("mean_speed_ms"))
             and row.record.get("session_date")),
            key=lambda row: int(row["session_number"]),
        )
        if not sessions:
            raise ValueError("No provenance-validated simulated gait sessions are available.")
        from src.ai.prototype_predictions import load_config as load_proto_config, _truncated_normal_summary

        proto_cfg = load_proto_config()
        speed_params = proto_cfg["forecast"]["parameters"]["walk_10m_speed_ms"]
        speed_bounds = proto_cfg["day1_interval"]["parameters"]["walk_10m_speed_ms"]
        origins = []
        for session in sessions:
            session_no = int(session["session_number"])
            anchor_speed = float(session["mean_speed_ms"])
            forecasts = []
            for weeks in range(4, 9):
                x = math.log1p(weeks)
                mu = anchor_speed + float(speed_params["beta"]) * x
                sd = math.sqrt(
                    float(speed_params["observation_noise_sd"]) ** 2
                    + (x * float(speed_params["beta_sd"])) ** 2
                )
                pred_mean, lo, hi = _truncated_normal_summary(
                    mu, sd, float(speed_bounds["lower"]), float(speed_bounds["upper"])
                )
                forecasts.append({
                    "weeks_ahead": weeks,
                    "ci_lower_80": None,
                    "predicted_mean": None,
                    "ci_upper_80": None,
                    "interval_width": None,
                    "status": "unavailable",
                    "reason_code": "simulated_session_speed_not_standardized_10mwt",
                    "simulation_fallback": {
                        "status": "simulated_display_only",
                        "provenance": "simulated",
                        "parameter_provenance": "prototype_assumption",
                        "basis": "synthetic_session_speed_log_time_projection_not_standardized_10mwt",
                        "weeks_ahead": weeks,
                        "anchor_speed_ms": anchor_speed,
                        "predicted_mean": pred_mean,
                        "ci_lower_80": lo,
                        "ci_upper_80": hi,
                        "interval_width": hi - lo,
                        "clinical_validity_claimed": False,
                    },
                })
            origins.append({
                "origin_session": session_no,
                "origin_date": session["session_date"],
                "observations_used": session_no,
                "provenance": "simulated",
                "cross_patient_reads": 0,
                "forecasts": forecasts,
            })
        return {
            "patient_id": patient_id, "target_field": target_field,
            "provenance": "simulated", "model_family": "bayesian_log_time_linear",
            "forecast_status": "unavailable",
            "reason_code": "simulated_session_speed_not_standardized_10mwt",
            "clinical_validity_claimed": False, "session_origins": origins,
        }


__all__ = [
    "A2Forecaster",
    "ForecastRequest",
    "ForecastResult",
    "LogTimeForecastResult",
    "PatientIsolatedForecaster",
    "ReviewedModelEvidence",
    "fit_single_patient_log_time",
]
