"""SCI-only evidence-gated, patient-local research forecasting primitives for A2."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
from statistics import NormalDist
from typing import Any, Mapping, Sequence

from src.ai.a2_data import PatientIsolationError
from src.ai.a2_preparation import (
    MEASUREMENT_RULES,
    STAGE_ORDER,
    MeasurementStatus,
    PreparedAssessment,
    PreparedPatientData,
)


MODEL_FAMILIES = {
    "lems": "normal_normal_change",
    "scim_iii": "normal_normal_change",
    "walk_6m_dist_m": "log_ratio_normal",
    "tug_sec": "log_ratio_normal",
    "walk_10m_speed_ms": "log_ratio_normal",
    "wisci_ii": "ordinal_transition",
    "mas_score": "ordinal_transition",
}

_IMPLEMENTED_FAMILIES = frozenset({"normal_normal_change", "log_ratio_normal"})
_ORDER_CONFLICTS = frozenset(
    {"assessment_stage_timestamp_conflict", "assessment_stage_visit_conflict"}
)
_Z_90 = NormalDist().inv_cdf(0.90)


@dataclass(frozen=True)
class ForecastRequest:
    """A forecast target without inferred calendar time."""

    horizon_kind: str
    weeks: int | None = None
    origin_stage: str | None = None

    def __post_init__(self) -> None:
        if self.origin_stage not in {None, "baseline", "interim", "followup"}:
            raise ValueError("origin_stage must be a documented assessment stage")
        if self.horizon_kind == "next_recorded_visit":
            if self.weeks is not None:
                raise ValueError("next-visit forecasts must not specify weeks")
            return
        if self.horizon_kind == "calendar_weeks":
            if self.weeks not in range(4, 9):
                raise ValueError("calendar forecasts require an explicit 4-8 week horizon")
            return
        raise ValueError("horizon_kind must be next_recorded_visit or calendar_weeks")

    @classmethod
    def next_visit(cls, origin_stage: str | None = None) -> ForecastRequest:
        return cls(horizon_kind="next_recorded_visit", origin_stage=origin_stage)

    @classmethod
    def calendar_weeks(
        cls, weeks: int, origin_stage: str | None = None
    ) -> ForecastRequest:
        return cls(
            horizon_kind="calendar_weeks",
            weeks=weeks,
            origin_stage=origin_stage,
        )


@dataclass(frozen=True)
class ReviewedModelEvidence:
    """Evidence parameters required to enable a research-only model.

    The application ships with no instances of this class: the evidence review
    did not identify a complete, independent prior/noise package for any target.
    """

    target_field: str
    model_family: str
    prior_mean: float
    prior_variance: float
    observation_noise_variance: float
    parameter_unit: str
    horizon_definition: str
    prior_source_ref: str
    noise_source_ref: str
    source_population: str
    protocol: str
    prior_sample_size: int
    noise_sample_size: int
    evidence_status: str
    independent_of_evaluation: bool
    noise_is_measurement_error: bool
    likelihood_justified: bool
    normal_approximation_justified: bool


@dataclass(frozen=True)
class ForecastResult:
    patient_id: str
    target_field: str
    horizon_kind: str
    horizon_weeks: int | None
    status: str
    reason_code: str | None
    point_estimate: float | None
    point_estimate_kind: str | None
    prediction_interval: dict[str, Any] | None
    predictive_distribution: dict[str, float] | None
    model_family: str | None
    model_version: str
    input_provenance: str
    evidence_refs: tuple[str, ...]
    calibration_status: str
    data_sufficiency: dict[str, Any]
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class _PatientObservation:
    assessment: PreparedAssessment
    measurement: MeasurementStatus

    @property
    def value(self) -> float:
        return float(self.measurement.value)


def _finite_number(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def ordered_eligible_assessments(
    patient: PreparedPatientData,
    target_field: str,
    assessments: Sequence[PreparedAssessment] | None = None,
    *,
    include_simulated_demo: bool = False,
) -> tuple[PreparedAssessment, ...]:
    """Return one patient's eligible target records in documented order."""
    rows = tuple(patient.assessments if assessments is None else assessments)
    patient_id = patient.patient_id
    if patient.profile.get("patient_id") != patient_id:
        raise PatientIsolationError("Prepared profile does not match patient scope.")

    eligible: list[PreparedAssessment] = []
    for row in rows:
        if row.record.get("patient_id") != patient_id:
            raise PatientIsolationError(
                "Prepared assessment history contains another patient's record."
            )
        measurement = row.measurements.get(target_field)
        if measurement is None:
            continue
        if (
            row.provenance_eligibility.provenance == "measured"
            and measurement.eligible_for_forecast
        ) or (
            include_simulated_demo
            and row.provenance_eligibility.provenance == "simulated"
            and measurement.eligible_for_pipeline_demo
        ):
            eligible.append(row)

    if any(
        {flag.code for flag in row.quality_flags} & _ORDER_CONFLICTS
        for row in eligible
    ):
        return ()

    session_numbers = [row.record.get("session_number") for row in eligible]
    valid_session_numbers = all(
        _finite_number(value) and float(value).is_integer()
        for value in session_numbers
    )
    if valid_session_numbers and len(set(session_numbers)) == len(session_numbers):
        return tuple(sorted(eligible, key=lambda row: row.record["session_number"]))

    stages = [row.record.get("assessment_stage") for row in eligible]
    if (
        all(stage in STAGE_ORDER for stage in stages)
        and len(set(stages)) == len(stages)
    ):
        return tuple(sorted(eligible, key=lambda row: STAGE_ORDER[row.record["assessment_stage"]]))
    return ()


def _normal_normal_update(
    prior_mean: float,
    prior_variance: float,
    observation_variance: float,
    observations: Sequence[float],
) -> tuple[float, float]:
    """Conjugate update for a normal mean with externally specified variances."""
    if not observations:
        raise ValueError("at least one observation is required")
    if (
        not _finite_number(prior_mean)
        or not _finite_number(prior_variance)
        or float(prior_variance) <= 0
        or not _finite_number(observation_variance)
        or float(observation_variance) <= 0
        or any(not _finite_number(value) for value in observations)
    ):
        raise ValueError("normal model parameters and observations must be finite")

    prior_precision = 1.0 / float(prior_variance)
    observation_precision = 1.0 / float(observation_variance)
    posterior_variance = 1.0 / (
        prior_precision + len(observations) * observation_precision
    )
    posterior_mean = posterior_variance * (
        float(prior_mean) * prior_precision
        + sum(float(value) for value in observations) * observation_precision
    )
    return posterior_mean, posterior_variance


class A2Forecaster:
    """Forecast one prepared patient through an evidence or training-fold model.

    The default path requires independently reviewed evidence. The optional
    measured-SCI fold path is research-only and receives its training cohort
    explicitly so the held-out patient's own history cannot enter model fitting.
    """

    def __init__(
        self,
        evidence_registry: Mapping[str, ReviewedModelEvidence] | None = None,
    ) -> None:
        self._evidence_registry = dict(evidence_registry or {})

    def forecast_patient(
        self,
        patient: PreparedPatientData,
        target_field: str,
        request: ForecastRequest | None = None,
        *,
        assessment_history: Sequence[PreparedAssessment] | None = None,
        training_patients: Sequence[PreparedPatientData] | None = None,
    ) -> ForecastResult:
        request = request or ForecastRequest.next_visit()
        limitations = (
            "Research-only output; no clinical validity is established.",
            "Nominal 80% predictive intervals are not empirically calibrated.",
        )
        provenance = str(patient.profile.get("provenance") or "unknown")
        evidence = self._evidence_registry.get(target_field)
        synthetic_demo = (
            provenance == "simulated"
            and evidence is not None
            and evidence.evidence_status == "synthetic_software_demo"
        )
        if patient.profile.get("patient_id") != patient.patient_id:
            raise PatientIsolationError("Prepared profile does not match patient scope.")
        if any(
            row.record.get("patient_id") != patient.patient_id
            for row in patient.assessments
        ):
            raise PatientIsolationError(
                "Prepared patient contains cross-patient assessment records."
            )
        if patient.profile.get("condition") != "sci":
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "clinical_forecasting_requires_measured_sci",
                input_provenance=provenance,
                limitations=limitations,
            )
        if provenance == "measured" and evidence is not None and (
            evidence.evidence_status == "synthetic_software_demo"
        ):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "synthetic_evidence_cannot_forecast_measured_patient",
                input_provenance=provenance,
                limitations=limitations,
            )
        if provenance != "measured" and not synthetic_demo:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "clinical_forecasting_requires_measured_sci",
                input_provenance=provenance,
                limitations=limitations,
            )
        if synthetic_demo and (
            any(
                assessment.provenance_eligibility.provenance != "simulated"
                for assessment in patient.assessments
            )
            or any(
                session.provenance_eligibility.provenance != "simulated"
                for session in patient.sessions
            )
        ):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "synthetic_demo_requires_simulated_records",
                input_provenance=provenance,
                limitations=limitations,
            )
        if synthetic_demo and training_patients is not None:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "synthetic_demo_cross_patient_training_not_supported",
                input_provenance=provenance,
                limitations=limitations,
            )
        if target_field not in MODEL_FAMILIES:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "unsupported_outcome",
                input_provenance=provenance,
                limitations=limitations,
            )
        if request.horizon_kind == "calendar_weeks":
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "calendar_time_model_or_dates_unavailable",
                input_provenance=provenance,
                limitations=limitations,
            )

        model_family = MODEL_FAMILIES[target_field]
        source_rows = tuple(
            patient.assessments if assessment_history is None else assessment_history
        )
        if any(
            row.record.get("patient_id") != patient.patient_id for row in source_rows
        ):
            raise PatientIsolationError(
                "Forecast history contains another patient's record."
            )
        if request.origin_stage is not None:
            origin_order = STAGE_ORDER[request.origin_stage]
            source_rows = tuple(
                row
                for row in source_rows
                if row.record.get("assessment_stage") in STAGE_ORDER
                and STAGE_ORDER[row.record["assessment_stage"]] <= origin_order
            )

        if training_patients is not None:
            from src.ai.a2_empirical_models import predict_from_exostim_training_fold

            ordered_history = ordered_eligible_assessments(
                patient, target_field, source_rows
            )
            prediction = predict_from_exostim_training_fold(
                patient,
                target_field,
                ordered_history,
                training_patients,
            )
            return ForecastResult(
                patient_id=patient.patient_id,
                target_field=target_field,
                horizon_kind=request.horizon_kind,
                horizon_weeks=None,
                status=prediction.status,
                reason_code=prediction.reason_code,
                point_estimate=prediction.point_estimate,
                point_estimate_kind=prediction.point_estimate_kind,
                prediction_interval=prediction.prediction_interval,
                predictive_distribution=prediction.predictive_distribution,
                model_family=prediction.model_family,
                model_version="a2-exostim-fold-bayesian-v1",
                input_provenance="measured",
                evidence_refs=prediction.evidence_refs,
                calibration_status=(
                    prediction.prediction_interval.get(
                        "calibration_status", "not_empirically_validated"
                    )
                    if prediction.prediction_interval
                    else "not_evaluated"
                ),
                data_sufficiency={
                    "eligible_history_observations": len(ordered_history),
                    "same_arm_training_patients": prediction.training_patient_count,
                    "matched_context_training_patients": prediction.contextual_training_count,
                    "treatment_arm": prediction.treatment_arm,
                },
                limitations=prediction.limitations,
            )

        if model_family not in _IMPLEMENTED_FAMILIES:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "ordinal_model_not_implemented",
                model_family=model_family,
                input_provenance=provenance,
                limitations=limitations,
            )

        if (
            target_field == "walk_10m_speed_ms"
            and any(
                row.measurements[target_field].status
                == "interpretation_unknown_requires_confirmation"
                for row in source_rows
                if target_field in row.measurements
            )
        ):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "10mwt_zero_requires_status_aware_model",
                model_family=model_family,
                input_provenance=provenance,
                limitations=limitations,
            )

        observations = ordered_eligible_assessments(
            patient,
            target_field,
            source_rows,
            include_simulated_demo=synthetic_demo,
        )
        if len(observations) < 2:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                (
                    "insufficient_ordered_simulated_demo_observations"
                    if synthetic_demo
                    else "insufficient_ordered_measured_observations"
                ),
                model_family=model_family,
                data_sufficiency={"eligible_observations": len(observations)},
                input_provenance=provenance,
                limitations=limitations,
            )

        evidence_reason = self._evidence_block_reason(
            target_field, model_family, evidence
        )
        if evidence_reason is not None:
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                evidence_reason,
                model_family=model_family,
                data_sufficiency={"eligible_observations": len(observations)},
                input_provenance=provenance,
                limitations=limitations,
            )
        assert evidence is not None

        values = [row.measurements[target_field].value for row in observations]
        if any(not _finite_number(value) for value in values):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "invalid_or_missing_measurement",
                model_family=model_family,
                limitations=limitations,
                input_provenance=provenance,
            )
        values = [float(value) for value in values]
        if model_family == "log_ratio_normal" and any(value <= 0 for value in values):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "positive_observations_required_for_log_ratio_model",
                model_family=model_family,
                limitations=limitations,
                input_provenance=provenance,
            )

        changes = (
            [right - left for left, right in zip(values, values[1:])]
            if model_family == "normal_normal_change"
            else [math.log(right / left) for left, right in zip(values, values[1:])]
        )
        posterior_mean, posterior_variance = _normal_normal_update(
            evidence.prior_mean,
            evidence.prior_variance,
            evidence.observation_noise_variance,
            changes,
        )
        predictive_sd = math.sqrt(
            posterior_variance + evidence.observation_noise_variance
        )
        latest_value = values[-1]
        lower_delta = posterior_mean - _Z_90 * predictive_sd
        upper_delta = posterior_mean + _Z_90 * predictive_sd
        if model_family == "normal_normal_change":
            point_estimate = latest_value + posterior_mean
            interval = {
                "lower": latest_value + lower_delta,
                "upper": latest_value + upper_delta,
                "nominal_level": 0.80,
                "interval_type": "posterior_predictive",
                "calibration_status": "not_empirically_validated",
            }
            point_kind = "predictive_mean"
        else:
            point_estimate = latest_value * math.exp(posterior_mean)
            interval = {
                "lower": latest_value * math.exp(lower_delta),
                "upper": latest_value * math.exp(upper_delta),
                "nominal_level": 0.80,
                "interval_type": "posterior_predictive",
                "calibration_status": "not_empirically_validated",
            }
            point_kind = "predictive_median"

        rule = MEASUREMENT_RULES[target_field]
        minimum = rule.minimum
        maximum = rule.maximum
        if (
            minimum is not None
            and (
                interval["lower"] <= minimum
                if rule.minimum_exclusive
                else interval["lower"] < minimum
            )
        ) or (maximum is not None and interval["upper"] > maximum):
            return self._unavailable(
                patient.patient_id,
                target_field,
                request,
                "prediction_interval_outside_documented_scale",
                model_family=model_family,
                data_sufficiency={"eligible_observations": len(observations)},
                input_provenance=provenance,
                limitations=limitations,
            )

        result_limitations = (
            limitations
            + (
                "Synthetic software demonstration only; not clinical evidence.",
            )
            if synthetic_demo
            else limitations
        )
        return ForecastResult(
            patient_id=patient.patient_id,
            target_field=target_field,
            horizon_kind=request.horizon_kind,
            horizon_weeks=None,
            status=(
                "available_simulated_demo_only"
                if synthetic_demo
                else "available_research_only"
            ),
            reason_code=None,
            point_estimate=point_estimate,
            point_estimate_kind=point_kind,
            prediction_interval=interval,
            predictive_distribution=None,
            model_family=model_family,
            model_version=(
                "a2-synthetic-demo-v1" if synthetic_demo else "a2-evidence-gated-v1"
            ),
            input_provenance=provenance,
            evidence_refs=(evidence.prior_source_ref, evidence.noise_source_ref),
            calibration_status="not_empirically_validated",
            data_sufficiency={
                "eligible_observations": len(observations),
                "observed_change_count": len(changes),
            },
            limitations=result_limitations,
        )

    @staticmethod
    def _evidence_block_reason(
        target_field: str,
        model_family: str,
        evidence: ReviewedModelEvidence | None,
    ) -> str | None:
        if evidence is None:
            return "no_independent_prior_and_noise_evidence_configured"
        if evidence.target_field != target_field or evidence.model_family != model_family:
            return "evidence_target_or_model_family_mismatch"
        if evidence.evidence_status == "synthetic_software_demo":
            if evidence.horizon_definition != "next_recorded_visit":
                return "evidence_horizon_mismatch"
            if not (
                _finite_number(evidence.prior_mean)
                and _finite_number(evidence.prior_variance)
                and float(evidence.prior_variance) > 0
                and _finite_number(evidence.observation_noise_variance)
                and float(evidence.observation_noise_variance) > 0
            ):
                return "invalid_or_missing_synthetic_demo_parameter"
            if (
                not evidence.prior_source_ref.strip()
                or not evidence.noise_source_ref.strip()
                or evidence.parameter_unit != MEASUREMENT_RULES[target_field].unit
            ):
                return "incomplete_synthetic_demo_provenance"
            return None
        if evidence.evidence_status != "reviewed":
            return "evidence_not_reviewed"
        if evidence.horizon_definition != "next_recorded_visit":
            return "evidence_horizon_mismatch"
        if not (
            _finite_number(evidence.prior_mean)
            and _finite_number(evidence.prior_variance)
            and float(evidence.prior_variance) > 0
            and _finite_number(evidence.observation_noise_variance)
            and float(evidence.observation_noise_variance) > 0
        ):
            return "invalid_or_missing_prior_or_noise_parameter"
        if (
            not evidence.prior_source_ref.strip()
            or not evidence.noise_source_ref.strip()
            or not evidence.source_population.strip()
            or not evidence.protocol.strip()
            or evidence.prior_sample_size <= 0
            or evidence.noise_sample_size <= 0
        ):
            return "incomplete_evidence_provenance"
        if not evidence.independent_of_evaluation:
            return "evidence_overlaps_evaluation_cohort"
        if not evidence.noise_is_measurement_error:
            return "noise_parameter_is_not_measurement_error"
        if not evidence.likelihood_justified:
            return "likelihood_not_justified"
        if model_family == "normal_normal_change":
            if not evidence.normal_approximation_justified:
                return "normal_approximation_not_justified"
            if evidence.parameter_unit != MEASUREMENT_RULES[target_field].unit:
                return "prior_or_noise_unit_mismatch"
        elif evidence.parameter_unit != "log_ratio":
            return "prior_or_noise_unit_mismatch"
        return None

    @staticmethod
    def _unavailable(
        patient_id: str,
        target_field: str,
        request: ForecastRequest,
        reason_code: str,
        *,
        model_family: str | None = None,
        data_sufficiency: dict[str, Any] | None = None,
        limitations: tuple[str, ...] = (
            "Research-only output; no clinical validity is established.",
            "No empirical predictive-interval calibration is established.",
        ),
        input_provenance: str = "measured",
    ) -> ForecastResult:
        return ForecastResult(
            patient_id=patient_id,
            target_field=target_field,
            horizon_kind=request.horizon_kind,
            horizon_weeks=request.weeks,
            status="unavailable",
            reason_code=reason_code,
            point_estimate=None,
            point_estimate_kind=None,
            prediction_interval=None,
            predictive_distribution=None,
            model_family=model_family,
            model_version="a2-evidence-gated-v1",
            input_provenance=input_provenance,
            evidence_refs=(),
            calibration_status="not_evaluated",
            data_sufficiency=data_sufficiency or {},
            limitations=limitations,
        )
