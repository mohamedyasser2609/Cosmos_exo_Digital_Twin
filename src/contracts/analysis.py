"""Architecture C boundaries. Questions and hypotheses never become numeric inputs."""
from typing import Literal

from pydantic import AwareDatetime, Field, StrictBool, StrictFloat, model_validator

from .context import AnalyticsWindow, ExtractedFeature, Identifier, METRICS, Origin, Rating, SessionContext
from .schemas import Contract, EvidenceChunk, Percent, SafetyAlert, Text

Task = Literal["gait", "hardware", "clinical_progress", "forecast"]


class AnalysisRequest(Contract):
    session: SessionContext
    task: Task
    as_of: AwareDatetime


class Eligibility(Contract):
    status: Literal["eligible", "partial", "requires_review", "unavailable"]
    reasons: tuple[Text, ...] = ()


ContextKey = Literal["age_years", "days_since_injury", "pain_0_10", "fatigue_0_10",
                     "sleep_hours_last_24h", "adherence_pct"]


class ContextValue(Contract):
    name: ContextKey
    value: StrictFloat
    observed_at: AwareDatetime
    source: Identifier


class ModelMetadata(Contract):
    model_id: Identifier
    version: Text
    task: Task
    required_features: tuple[Identifier, ...] = Field(min_length=1)
    schema_version: Literal["2.5.1"] = "2.5.1"
    required_context: frozenset[ContextKey] = frozenset()
    requires_assistance: StrictBool = False
    requires_calibration: StrictBool = False

    @model_validator(mode="after")
    def known_features(self):
        if len(set(self.required_features)) != len(self.required_features) or not all(
            name in METRICS for name in self.required_features
        ):
            raise ValueError("Expected unique registered features")
        return self


class ModelInput(Contract):
    request: AnalysisRequest
    metadata: ModelMetadata
    context: tuple[ContextValue, ...] = ()
    features: tuple[ExtractedFeature, ...]
    delivered_assistance_pct: Percent | None = None

    @model_validator(mode="after")
    def ready(self):
        if self.metadata.task != self.request.task:
            raise ValueError("Model task mismatch")
        if ({c.name for c in self.context} != self.metadata.required_context
                or len(self.context) != len(self.metadata.required_context)
                or any(c.observed_at > self.request.as_of for c in self.context)):
            raise ValueError("Context does not match model or cutoff")
        if self.metadata.requires_assistance and self.delivered_assistance_pct is None:
            raise ValueError("Missing delivered assistance")
        if {f.name for f in self.features} != set(self.metadata.required_features):
            raise ValueError("Feature set does not match model")
        for f in self.features:
            if (f.quality != "valid" or f.observed_at > self.request.as_of or
                    f.provenance not in ("calculated", self.request.session.provenance)):
                raise ValueError("Ineligible feature")
        return self


class ModelOutput(Contract):
    request: AnalysisRequest
    metadata: ModelMetadata
    outcome: Identifier
    unit: Text
    estimate: StrictFloat
    interval: tuple[StrictFloat, StrictFloat] | None = None
    coverage: StrictFloat | None = Field(None, gt=0, lt=1)

    @model_validator(mode="after")
    def coherent(self):
        if self.metadata.task != self.request.task or METRICS.get(self.outcome, (None, None))[1] != self.unit:
            raise ValueError("Invalid model task or outcome unit")
        if (self.interval is None) != (self.coverage is None) or (
            self.interval and not self.interval[0] <= self.estimate <= self.interval[1]
        ):
            raise ValueError("Expected ordered interval with coverage")
        if self.request.task == "forecast" and not self.interval:
            raise ValueError("Forecast requires uncertainty")
        return self


class HistoricalComparison(Contract):
    observation_id: Identifier
    previous_session_id: Identifier
    previous_observation_id: Identifier
    previous_at: AwareDatetime
    previous_value: StrictFloat
    delta: StrictFloat


class AnomalyFinding(Contract):
    code: Identifier
    observation_ids: tuple[Identifier, ...] = Field(min_length=1)
    detector: Text


class CrossDomainObservation(Contract):
    # Co-occurrence does not imply a mechanism or causal direction.
    patient_observation_id: Identifier
    device_observation_id: Identifier


class PreliminaryAnalyticsReport(Contract):
    """Bounded Role 1 input. Retain record identifiers and notes in the local store."""
    schema_version: Literal["2.5.1"] = "2.5.1"
    provenance: Origin
    window: AnalyticsWindow
    condition: Identifier
    fatigue_0_10: Rating | None = None
    pain_0_10: Rating | None = None
    requested_assistance_pct: Percent | None = None
    delivered_assistance_pct: Percent | None = None
    features: tuple[ExtractedFeature, ...] = Field(max_length=64)
    comparisons: tuple[HistoricalComparison, ...] = ()
    anomalies: tuple[AnomalyFinding, ...] = ()
    associations: tuple[CrossDomainObservation, ...] = ()
    limitations: tuple[Text, ...]
    safety_alerts: tuple[SafetyAlert, ...] | None = None  # None means unevaluated.

    @model_validator(mode="after")
    def traceable(self):
        by_id = {f.observation_id: f for f in self.features}
        if len(by_id) != len(self.features):
            raise ValueError("Duplicate feature ID")
        for f in self.features:
            if not self.window.start <= f.observed_at <= self.window.end or (
                f.provenance not in (self.provenance, "calculated")
            ):
                raise ValueError("Feature outside report context")
        for a in self.anomalies:
            if not set(a.observation_ids) <= by_id.keys():
                raise ValueError("Unresolved anomaly observation")
        for pair in self.associations:
            p, d = by_id.get(pair.patient_observation_id), by_id.get(pair.device_observation_id)
            if not p or not d or p.protocol == "motor" or d.protocol != "motor":
                raise ValueError("Expected patient and device observations")
        for c in self.comparisons:
            f = by_id.get(c.observation_id)
            if (not f or f.quality != "valid" or c.previous_at >= self.window.start
                    or c.delta != f.value - c.previous_value):
                raise ValueError("Invalid historical comparison")
        return self


class InvestigationRequest(Contract):
    question: Text = Field(max_length=512)
    observation_ids: tuple[Identifier, ...] = Field(min_length=1, max_length=64)
    operation: Literal["search_research", "compare_assistance", "compare_cadence", "compare_current"]


class EvidenceResult(Contract):
    query: Text
    passages: tuple[EvidenceChunk, ...] = Field(max_length=12)


class InvestigationResult(Contract):
    request: InvestigationRequest
    hypotheses: tuple[Text, ...]
    evidence: tuple[EvidenceResult, ...]
    limitations: tuple[Text, ...]


class ClinicalSynthesis(Contract):
    session: SessionContext
    findings: tuple[Text, ...]
    hypotheses: tuple[Text, ...]
    options_for_review: tuple[Text, ...]
    evidence_ids: tuple[Text, ...]
    limitations: tuple[Text, ...]
    requires_clinician_signoff: Literal[True] = True


class ClinicianFeedback(Contract):
    session: SessionContext
    report_id: Identifier
    reviewed_at: AwareDatetime
    decision: Literal["approved", "modified", "rejected"]
    rationale: Text
