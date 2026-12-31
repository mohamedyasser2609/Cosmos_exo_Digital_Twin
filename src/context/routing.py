"""Local provider boundaries and deterministic feature selection for future consumers."""
from typing import Literal, Protocol

from src.contracts.analysis import (
    AnalysisRequest, ContextValue, Eligibility, HistoricalComparison, InvestigationRequest, ModelInput,
    ModelMetadata, ModelOutput, PreliminaryAnalyticsReport,
)
from src.contracts.context import ContextSnapshot
from src.contracts.schemas import Contract


class Deployment(Contract):
    # Future adapters must implement authorization and data transfer policy first.
    # No endpoint URL or network fallback is accepted by this local-only version.
    storage: Literal["sqlite"] = "sqlite"
    provider: Literal["disabled", "local"] = "disabled"
    external_transmission: Literal[False] = False


class ModelProvider(Protocol):
    def predict(self, inputs: ModelInput) -> ModelOutput: ...


class ModelRegistry:
    def __init__(self, models: tuple[ModelMetadata, ...]):
        self._models = {(m.model_id, m.version): m for m in models}
        if len(self._models) != len(models):
            raise ValueError("Duplicate model version")

    def resolve(self, model_id: str, version: str) -> ModelMetadata:
        # Never substitute the latest version when replaying a historical decision.
        return self._models[model_id, version]

    def validate_output(self, inputs: ModelInput, output: ModelOutput) -> None:
        m = inputs.metadata
        if (self.resolve(m.model_id, m.version) != m or output.metadata != m
                or inputs.request != output.request):
            raise ValueError("Model version or analysis scope mismatch")


def _assistance(dose):
    return dose.assistance_pct if dose else None


def _latest(snapshot):
    # A later missing/suspect reading must not revive an older valid value.
    return {(f.name, f.actuator_id): f for f in sorted(
        snapshot.features, key=lambda f: f.observed_at
    )}


def route(snapshot: ContextSnapshot, request: AnalysisRequest,
          model: ModelMetadata) -> tuple[Eligibility, ModelInput | None]:
    if request.session != snapshot.session or snapshot.window.end > request.as_of:
        raise ValueError("Wrong session or future snapshot")
    if request.task != model.task:
        raise ValueError("Wrong analysis task")
    selected = tuple(f for f in _latest(snapshot).values() if f.name in model.required_features)
    available = {f.name for f in selected if f.quality != "missing"}
    missing = set(model.required_features) - available
    # Only registered numerical patient fields are exposed. Never forward a whole
    # clinical profile or free-text hypotheses as if they were measured inputs.
    patient = snapshot.patient
    context = []
    for name in sorted(model.required_context):
        value = getattr(patient, name)
        if value is None:
            missing.add(name)
        else:
            context.append(ContextValue(name=name, value=value, observed_at=patient.observed_at,
                                        source=patient.source))
    reasons = ["missing:" + name for name in sorted(missing)]
    if missing:
        return Eligibility(status="partial" if available or context else "unavailable", reasons=reasons), None
    reasons.extend("quality:" + f.observation_id for f in selected if f.quality != "valid")
    delivered = _assistance(snapshot.therapy.delivered)
    if model.requires_assistance and delivered is None:
        reasons.append("delivery_unknown")
    if model.requires_calibration and snapshot.device.calibration != "verified":
        reasons.append("calibration_unverified")
    if reasons:
        return Eligibility(status="requires_review", reasons=reasons), None
    return Eligibility(status="eligible"), ModelInput(
        request=request, metadata=model, features=selected, context=context,
        delivered_assistance_pct=delivered if model.requires_assistance else None,
    )


def report(snapshot: ContextSnapshot, previous: ContextSnapshot | None = None):
    current = _latest(snapshot)
    limits, comparisons = [], []
    delivered = _assistance(snapshot.therapy.delivered)
    if delivered is None:
        limits.append("delivery_unknown")
    if snapshot.device.calibration != "verified":
        limits.append("calibration_unverified")
    if any(f.protocol == "motor" and f.actuator_id is None for f in current.values()):
        limits.append("device_level_only")
    if previous:
        a, b = previous.session, snapshot.session
        if ((a.organization_id, a.patient_id, a.provenance) !=
                (b.organization_id, b.patient_id, b.provenance)
                or previous.window.end >= snapshot.window.start or a.session_id == b.session_id):
            raise ValueError("Incompatible patient or historical window")
        prior = _latest(previous)
        if previous.device.calibration != "verified":
            limits.append("prior_calibration_unverified")
        if a.device_id != b.device_id:
            limits.append("device_changed")
        if delivered is None or delivered != _assistance(previous.therapy.delivered):
            limits.append("assistance_not_comparable")
        for key, f in current.items():
            old = prior.get(key)
            if not old or old.quality != "valid" or f.quality != "valid":
                continue
            if old.method != f.method or old.protocol != f.protocol:
                limits.append("method_changed:" + f.name)
                continue
            if f.protocol == "motor" and a.device_id != b.device_id:
                continue
            # Numeric differences describe observations only, even with changing support.
            comparisons.append(HistoricalComparison(
                observation_id=f.observation_id, previous_session_id=a.session_id,
                previous_observation_id=old.observation_id, previous_at=old.observed_at,
                previous_value=old.value, delta=f.value - old.value))
    return PreliminaryAnalyticsReport(
        provenance=snapshot.session.provenance, window=snapshot.window,
        condition=snapshot.patient.condition, fatigue_0_10=snapshot.patient.fatigue_0_10,
        pain_0_10=snapshot.patient.pain_0_10,
        requested_assistance_pct=_assistance(snapshot.therapy.prescribed),
        delivered_assistance_pct=delivered, features=tuple(current.values()),
        comparisons=comparisons, limitations=limits)


def validate_investigation(report: PreliminaryAnalyticsReport, request: InvestigationRequest):
    if not set(request.observation_ids) <= {f.observation_id for f in report.features}:
        raise ValueError("Investigation refers to an unknown observation")
    return request  # A proposal only. No SQL, model invocation or device action.
