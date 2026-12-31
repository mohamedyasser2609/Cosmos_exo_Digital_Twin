"""All device samples are synchronized by sequence within a single session."""
import math
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, StrictFloat, StrictInt, TypeAdapter, model_validator

from src.ai.personalized import Projection
from src.contracts.context import Identifier, Rating
from src.contracts.schemas import Contract, GaitSummary, Percent, SafetyAlert
from src.contracts.analysis import PreliminaryAnalyticsReport

Joint = Literal["hip_l", "hip_r", "knee_l", "knee_r", "ankle_l", "ankle_r"]
Exercise = Literal["walking", "hip_flexion", "knee_flexion_extension", "ankle_mobility", "rest"]
Note = Annotated[str, Field(max_length=500)]
BILATERAL = ("hip_l", "hip_r", "knee_l", "knee_r")


def angle_key(joint):
    return f"robot_{joint[:-2]}_angle_{joint[-1]}_deg"


class Device(Contract):
    device_id: Identifier
    transport: Literal["simulator", "mqtt"]
    hz: StrictInt = Field(ge=20, le=100)
    joints: tuple[Joint, ...] = Field(min_length=1, max_length=6)

    @model_validator(mode="after")
    def unique_channels(self):
        if len(set(self.joints)) != len(self.joints):
            raise ValueError("Duplicate joint")
        return self

    def exercises(self):
        # A capability match is a suggestion for review, never a therapy prescription.
        choices = ["walking"]
        for name in ("hip_flexion", "knee_flexion_extension", "ankle_mobility"):
            if any(j.startswith(name.split("_")[0]) for j in self.joints):
                choices.append(name)
        return choices + ["rest"]


def profiles(path=None):
    path = Path(path or Path(__file__).resolve().parents[2] / "config/session_devices.json")
    devices = TypeAdapter(list[Device]).validate_json(path.read_bytes())
    result = {d.device_id: d for d in devices}
    if not result or len(result) != len(devices):
        raise ValueError("Provide unique exoskeleton IDs")
    return result


class Observation(Contract):
    # Optional manual observations. Input bounds do not determine clearance.
    heart_rate_bpm: StrictFloat | None = Field(None, gt=0, le=400)
    respiratory_rate_bpm: StrictFloat | None = Field(None, gt=0, le=200)
    fatigue: Rating | None = None
    pain: Rating | None = None
    sleep_hours: StrictFloat | None = Field(None, ge=0, le=24)
    medication_changes: Note | None = None
    note: Note | None = None
    adverse_event: Note | None = None


class Selection(Contract):
    exercise: Exercise
    requested_pct: Percent | None = None


class Create(Selection):
    device_id: Identifier
    intake: Observation
    goal: Literal["walking", "hip", "knee", "ankle"] = "walking"


class Event(Contract):
    action: Literal["prepare", "start", "pause", "resume", "change", "observe", "complete", "abort"]
    selection: Selection | None = None
    observation: Observation | None = None

    @model_validator(mode="after")
    def check_action(self):
        if (self.action == "change") != bool(self.selection):
            raise ValueError("Only a change event requires an exercise selection")
        if self.action == "observe" and not self.observation:
            raise ValueError("Missing observation")
        return self


Series = Annotated[tuple[StrictFloat, ...], Field(min_length=1, max_length=100)]


class Batch(Contract):
    """Columnar payload keeps one second at 50 Hz below the protected body limit."""
    session_id: Identifier
    device_id: Identifier
    provenance: Literal["simulated"]
    first: StrictInt = Field(ge=0, le=100_000_000)
    elapsed_ms: StrictInt = Field(ge=0, le=86_400_000)
    angles: dict[Joint, Series]
    current_a: Series | None = None
    temperature_c: Series | None = None
    delivered_pct: tuple[Percent, ...] | None = Field(None, min_length=1, max_length=100)
    error_code: Identifier | None = None

    @property
    def size(self):
        return len(next(iter(self.angles.values())))

    @model_validator(mode="after")
    def aligned(self):
        if not self.angles:
            raise ValueError("Expected joint channels")
        for values in (*self.angles.values(), self.current_a, self.temperature_c, self.delivered_pct):
            if values is not None and len(values) != self.size:
                raise ValueError("All channels must have equal sample counts")
            if values is not None and any(abs(x) > 1e6 for x in values):
                raise ValueError("Outside numerical processing range")
        return self

    def rows(self, hz):
        for i in range(self.size):
            row = {"sequence": self.first+i, "timestamp_sec": self.elapsed_ms/1000+i/hz,
                   "session_id": self.session_id, "provenance": self.provenance,
                   "error_code": self.error_code}
            row.update({angle_key(key): v[i] for key, v in self.angles.items()})
            for name, values in (("motor_current_a", self.current_a), ("motor_temp_c", self.temperature_c),
                                 ("delivered_pct", self.delivered_pct)):
                if values is not None:
                    row[name] = values[i]
            yield row


def synthetic(device: Device, sid: str, first: int, elapsed_ms: int, exercise: str, requested):
    """Reproducible bench signals. No device commands or assumed clinical outcomes."""
    def angle(joint, i):
        t = (first+i)/device.hz
        moving = exercise == "walking" or exercise.startswith(joint.split("_")[0])
        sign = 1 if joint.endswith("_l") else -1
        return round(25 + (18*sign*math.sin(2*math.pi*t) if moving else 0), 3)

    return Batch(session_id=sid, device_id=device.device_id, first=first, elapsed_ms=elapsed_ms,
                 provenance="simulated", angles={j: [angle(j,i) for i in range(device.hz)] for j in device.joints},
                 current_a=[4.0]*device.hz, temperature_c=[38.0]*device.hz,
                 delivered_pct=None if requested is None else [requested*0.94]*device.hz)


class Analysis(Contract):
    patient_id: Identifier
    session_id: Identifier
    provenance: Literal["simulated", "measured"]
    state: str
    analysis_status: Literal["complete", "partial", "unavailable"]
    frames: int
    missing_frames: int = 0
    mcid_deltas: list[dict]
    safety_alerts: list[SafetyAlert]
    warnings: list[str]
    gait_summary: GaitSummary | None = None
    telemetry: list[dict] = Field(max_length=100)
    windows: list[dict] = Field(default_factory=list, max_length=50)
    cadence_projection: Projection | None = None
    preliminary: PreliminaryAnalyticsReport | None = None
    session: dict | None = None
    requires_clinician_signoff: Literal[True] = True
