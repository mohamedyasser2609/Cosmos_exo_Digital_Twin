"""M6-2.5 immutable, time-bounded observations. One snapshot describes one session."""
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictFloat, StrictInt, model_validator

from .measurements import FEATURES
from .schemas import Contract, PatientID, Percent, Text

Identifier = PatientID  # Keep all routing keys as restrictive as the v1 patient selector.
Origin = Literal["measured", "simulated"]
NonNegative = Annotated[StrictFloat, Field(ge=0)]
Rating = Annotated[StrictInt, Field(ge=0, le=10)]


class Organization(Contract):
    organization_id: Identifier


class Clinician(Organization):
    clinician_id: Identifier


class AccessGrant(Clinician):
    """Trusted application scope. Never construct this from an untrusted request body."""
    patients: frozenset[Identifier] = Field(min_length=1)
    devices: frozenset[Identifier] = Field(min_length=1)
    expires_at: AwareDatetime
    actions: frozenset[Literal["read", "append"]] = frozenset({"read"})


class SessionContext(Clinician):
    patient_id: PatientID
    session_id: Identifier
    device_id: Identifier
    provenance: Origin


class AnalyticsWindow(Contract):
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def chronological(self):
        if self.start >= self.end:
            raise ValueError("Window end must follow its start")
        return self


class PatientState(Organization):
    patient_id: PatientID
    provenance: Origin
    condition: Identifier
    source: Identifier
    observed_at: AwareDatetime
    age_years: StrictInt | None = Field(None, ge=0)
    height_cm: StrictFloat | None = Field(None, gt=0)
    weight_kg: StrictFloat | None = Field(None, gt=0)
    injury_level: Identifier | None = None
    ais_grade: Literal["A", "B", "C", "D", "E"] | None = None
    days_since_injury: StrictInt | None = Field(None, ge=0)
    pain_0_10: Rating | None = None
    fatigue_0_10: Rating | None = None
    sleep_hours_last_24h: StrictFloat | None = Field(None, ge=0, le=24)
    adherence_pct: Percent | None = None
    condition_codes: tuple[Identifier, ...] = ()
    medication_codes: tuple[Identifier, ...] = ()
    # References keep questionnaire responses and sensitive notes out of prompts.
    questionnaire_refs: tuple[Identifier, ...] = ()
    clinical_assessment_refs: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def condition_specific(self):
        if self.ais_grade and self.condition.lower() != "sci":
            raise ValueError("AIS grade requires SCI context")
        return self


class Actuator(Contract):
    device_id: Identifier
    actuator_id: Identifier
    operating_hours: NonNegative | None = None
    health_pct: Percent | None = None
    efficiency_pct: Percent | None = None


class DeviceState(Organization):
    device_id: Identifier
    provenance: Origin
    observed_at: AwareDatetime
    source: Identifier
    calibration: Literal["verified", "expired", "unknown"] = "unknown"
    firmware_version: Text | None = None
    actuators: tuple[Actuator, ...] = ()
    fault_codes: tuple[Identifier, ...] = ()
    maintenance_refs: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def owned_actuators(self):
        if any(a.device_id != self.device_id for a in self.actuators):
            raise ValueError("Actuator belongs to another device")
        if len({a.actuator_id for a in self.actuators}) != len(self.actuators):
            raise ValueError("Duplicate actuator")
        return self


class TherapyDose(Contract):
    plan_id: Identifier
    exercise: Identifier
    duration_min: NonNegative
    assistance_pct: Percent | None = None
    intensity_protocol: Identifier | None = None


class TherapyContext(Contract):
    setting: Identifier
    prescribed: TherapyDose | None = None
    # A requested percentage or health score cannot establish delivered support.
    delivered: TherapyDose | None = None
    delivery_source: Identifier | None = None
    adverse_event_refs: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def trace_delivery(self):
        if self.delivered and not self.delivery_source:
            raise ValueError("Delivered therapy requires a source")
        return self


# Reuse M6-1's canonical names and units. Convert aliases before constructing a snapshot.
METRICS = {f.field: (f.protocol, f.unit) for f in FEATURES.values()}
METRICS.update({
    "cadence_steps_min": ("gait_trial", "steps/min"),
    "symmetry_index": ("gait_trial", "%"),
    "knee_rom_deg": ("gait_trial", "deg"),
    "heart_rate_bpm": ("vitals", "bpm"),
    "lems": ("LEMS", "points"),
    "motor_current_a": ("motor", "A"),
    "motor_temp_c": ("motor", "degC"),
    "torque_nm": ("motor", "Nm"),
})


class ExtractedFeature(Contract):
    observation_id: Identifier
    name: Identifier
    value: StrictFloat | None
    unit: Text
    protocol: Identifier
    method: Identifier
    source: Identifier
    observed_at: AwareDatetime
    provenance: Literal["measured", "simulated", "calculated"]
    actuator_id: Identifier | None = None
    quality: Literal["valid", "suspect", "missing"]
    missing_reason: Text | None = None

    @model_validator(mode="after")
    def measurement(self):
        if METRICS.get(self.name) != (self.protocol, self.unit):
            raise ValueError("Unregistered feature, protocol or unit")
        if (self.value is None) != (self.quality == "missing") or (
            (self.value is None) != (self.missing_reason is not None)
        ):
            raise ValueError("Missing values require missing quality and a reason")
        if self.value is not None:
            if self.protocol != "motor" and self.value < 0:
                raise ValueError("Expected a nonnegative measurement")
            if self.name == "lems" and self.value > 50:
                raise ValueError("LEMS exceeds 50")
        if self.actuator_id and self.protocol != "motor":
            raise ValueError("Only motor readings can be actuator-specific")
        return self


class ContextSnapshot(Contract):
    schema_version: Literal["2.5.1"] = "2.5.1"
    session: SessionContext
    window: AnalyticsWindow
    patient: PatientState
    device: DeviceState
    therapy: TherapyContext
    features: tuple[ExtractedFeature, ...] = Field(default=(), max_length=512)

    @model_validator(mode="after")
    def consistent(self):
        s = self.session
        for item in (self.patient, self.device):
            if item.organization_id != s.organization_id or item.provenance != s.provenance:
                raise ValueError("Organization or provenance mismatch")
            if item.observed_at > self.window.end:
                raise ValueError("Future state cannot inform a historical snapshot")
        if self.patient.patient_id != s.patient_id or self.device.device_id != s.device_id:
            raise ValueError("Patient or device mismatch")
        actuators = {a.actuator_id for a in self.device.actuators}
        ids, keys = set(), set()
        for f in self.features:
            if f.provenance not in (s.provenance, "calculated"):
                raise ValueError("Observation provenance mismatch")
            if f.actuator_id and f.actuator_id not in actuators:
                raise ValueError("Unknown actuator")
            if not self.window.start <= f.observed_at <= self.window.end:
                raise ValueError("Observation outside analysis window")
            # A device-wide stream has no actuator ID. Never copy it onto each joint.
            key = (f.name, f.actuator_id, f.observed_at)
            if f.observation_id in ids or key in keys:
                raise ValueError("Duplicate observation")
            ids.add(f.observation_id)
            keys.add(key)
        return self
