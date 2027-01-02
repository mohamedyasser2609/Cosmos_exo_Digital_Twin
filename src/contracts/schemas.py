"""Track 6 v1 wire contracts. Preserve SQLite names and explicit measurement units."""

from datetime import date
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import (
    AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, model_validator,
)

PatientID = Annotated[str, Field(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")]
Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Percent = Annotated[StrictFloat, Field(ge=0, le=100, description="Percent, 0–100")]
Speed = Annotated[StrictFloat, Field(ge=0, description="Metres per second (m/s)")]
Degrees = Annotated[StrictFloat, Field(ge=0, description="Range of motion (deg)")]
Seconds = Annotated[StrictFloat, Field(ge=0, description="Seconds (s)")]
Status = Literal["pending_review", "approved", "modified", "rejected"]
# EXOSTIM supplies ordered checkpoints without calendar dates.
VisitDate = date | Literal[""] | None


class Provenance(str, Enum):
    MEASURED = "measured"
    CALCULATED = "calculated"
    SIMULATED = "simulated"
    PUBLISHED_AGGREGATE = "published_aggregate"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class PatientRecord(Contract):
    patient_id: PatientID
    source_dataset: Text
    provenance: Provenance


class PatientSummary(PatientRecord):
    """Directory projection used by the patient picker."""

    condition: Literal["sci", "stroke"]
    age: StrictInt | None = None
    sex: str | None = None
    injury_level: str | None = None
    ais_grade: str | None = None


class PatientProfile(PatientSummary):
    height_cm: StrictFloat | None = None
    weight_kg: StrictFloat | None = None
    stroke_type: str | None = None
    affected_side: str | None = None
    time_since_onset_days: StrictInt | None = None
    license: str | None = None
    notes: str | None = None


AssessmentStage = Literal["baseline", "interim", "followup", "single_visit"]


class ClinicalAssessment(PatientRecord):
    assessment_id: Text
    session_number: StrictInt | None = None
    assessment_date: VisitDate = None
    assessment_stage: AssessmentStage | None = None
    fma_le: StrictFloat | None = Field(None, ge=0, le=34)
    bbs: StrictFloat | None = Field(None, ge=0, le=56)
    mas_score: StrictFloat | None = Field(None, ge=0, le=4)
    fac: StrictInt | None = Field(None, ge=0, le=5)
    lems: StrictFloat | None = Field(None, ge=0, le=50)
    scim_iii: StrictFloat | None = Field(None, ge=0, le=100, description="SCIM III points, 0–100")
    wisci_ii: StrictInt | None = Field(None, ge=0, le=20)
    sensory_score: StrictFloat | None = None
    walk_10m_speed_ms: Speed | None = None
    walk_6m_dist_m: StrictFloat | None = Field(None, ge=0, description="Six-minute distance (m)")
    tug_sec: Seconds | None = None
    assistance_level: str | None = None


class RehabilitationSession(PatientRecord):
    session_id: Text
    session_number: StrictInt
    session_date: VisitDate = None
    duration_min: StrictFloat | None = Field(None, ge=0)
    therapy_type: str | None = None
    dosage_intensity: str | None = None
    exo_mode: str | None = None
    exo_assist_pct: Percent | None = None
    step_count: StrictInt | None = Field(None, ge=0)
    mean_speed_ms: Speed | None = None
    adverse_events: str | None = None
    clinician_notes: str | None = None


class GaitMeasurement(PatientRecord):
    gait_id: Text
    session_id: Text | None = None
    trial_name: str | None = None
    activity: str | None = None
    sensor_type: str | None = None
    sampling_hz: StrictFloat | None = Field(None, gt=0)
    walking_speed_ms: Speed | None = None
    cadence_steps_min: StrictFloat | None = None
    step_length_l_m: StrictFloat | None = None
    step_length_r_m: StrictFloat | None = None
    stance_pct_l: Percent | None = None
    stance_pct_r: Percent | None = None
    symmetry_index: StrictFloat | None = None
    hip_rom_deg: Degrees | None = None
    knee_rom_deg: Degrees | None = None
    ankle_rom_deg: Degrees | None = None
    peak_knee_ang_vel_deg_s: StrictFloat | None = None
    peak_knee_ang_acc_deg_s2: StrictFloat | None = None
    raw_file_path: str | None = None
    measurement_protocol: str | None = None
    license: str | None = None


class TelemetryFrame(PatientRecord):
    telemetry_id: Text
    session_id: Text | None
    timestamp_sec: Seconds
    robot_hip_angle_l_deg: StrictFloat | None = None
    robot_hip_angle_r_deg: StrictFloat | None = None
    robot_knee_angle_l_deg: StrictFloat | None = None
    robot_knee_angle_r_deg: StrictFloat | None = None
    calc_knee_ang_vel_deg_s: StrictFloat | None = None
    calc_knee_ang_acc_deg_s2: StrictFloat | None = None
    motor_current_a: StrictFloat | None = Field(None, description="Motor current (A)")
    motor_temp_c: StrictFloat | None = Field(None, description="Motor temperature (°C)")
    measured_motor_torque_nm: StrictFloat | None = Field(None, description="Motor torque (Nm)")
    encoder_ticks: StrictInt | None = None
    foot_pressure_l_n: StrictFloat | None = None
    foot_pressure_r_n: StrictFloat | None = None
    imu_acc_z_g: StrictFloat | None = None
    imu_gyro_y_dps: StrictFloat | None = None
    battery_voltage_v: StrictFloat | None = None
    operating_hours: StrictFloat | None = None
    error_code: str | None = None


class DoctorReport(Contract):
    report_id: Text
    patient_id: PatientID
    session_id: Text | None
    created_at: AwareDatetime
    summary_text: str | None
    recommended_plan: str | None
    clinician_status: Status | None
    clinician_notes: str | None


class DoctorReportCreate(Contract):
    patient_id: PatientID
    session_id: Text | None = None
    summary_text: Text
    recommended_plan: Text
    clinician_status: Status = "pending_review"
    clinician_notes: str | None = None


class PatientOverview(Contract):
    patient_id: PatientID
    profile: PatientProfile
    assessments: tuple[ClinicalAssessment, ...]
    sessions: tuple[RehabilitationSession, ...]
    gait_measurements: tuple[GaitMeasurement, ...]
    patient_telemetry: tuple[TelemetryFrame, ...]
    doctor_reports: tuple[DoctorReport, ...]

    @model_validator(mode="after")
    def verify_ownership(self):
        if self.profile.patient_id != self.patient_id:
            raise ValueError("Profile does not match the requested patient")
        for group in (self.assessments, self.sessions, self.gait_measurements,
                      self.patient_telemetry, self.doctor_reports):
            if any(row.patient_id != self.patient_id for row in group):
                raise ValueError("Mixed patient records")
        owned = {session.session_id for session in self.sessions}
        for group in (self.gait_measurements, self.patient_telemetry, self.doctor_reports):
            if any(row.session_id is not None and row.session_id not in owned for row in group):
                raise ValueError("Session does not belong to the requested patient")
        return self


class GaitSummary(Contract):
    """AI 1 analyze_session result. Raw uploads can lack source metadata."""

    patient_id: PatientID | None
    session_id: Text | None
    sampling_hz: StrictFloat = Field(gt=0)
    filter_order: StrictInt = Field(gt=0)
    filter_cutoff_hz: StrictFloat = Field(gt=0)
    segmentation_method: Text
    stride_count_l: StrictInt = Field(ge=0)
    stride_count_r: StrictInt = Field(ge=0)
    cadence_steps_min: StrictFloat | None = Field(ge=0)
    stance_pct_l: Percent | None
    stance_pct_r: Percent | None
    symmetry_index: StrictFloat | None = Field(ge=0, description="Bilateral difference (%)")
    angle_domain: Literal["robot_actuator", "anatomical"]
    hip_rom_deg: Degrees
    knee_rom_deg: Degrees
    robot_hip_rom_deg: Degrees | None
    robot_knee_rom_deg: Degrees | None
    anatomical_hip_rom_deg: Degrees | None
    anatomical_knee_rom_deg: Degrees | None
    peak_knee_ang_vel_deg_s: StrictFloat
    fatigue_drop_pct: StrictFloat
    asymmetry_flag: StrictBool
    fatigue_flag: StrictBool
    provenance: Literal["calculated"]
    source_provenance: Provenance | Literal["unknown"]
    biomechanical_note: str

    @model_validator(mode="after")
    def verify_angles(self):
        robot = (self.robot_hip_rom_deg, self.robot_knee_rom_deg)
        anatomical = (self.anatomical_hip_rom_deg, self.anatomical_knee_rom_deg)
        active, other = (robot, anatomical) if self.angle_domain == "robot_actuator" else (anatomical, robot)
        if active != (self.hip_rom_deg, self.knee_rom_deg) or other != (None, None):
            raise ValueError("Range of motion must match the selected angle domain")
        return self


class SafetyAlert(Contract):
    id: Text
    severity: Literal["warning", "critical", "block"]
    blocks_exoskeleton: StrictBool
    title: Text
    reason: Text
    recommendation: Text
    source: Literal["clinical_rule", "simulated_hw_limit"]
    requires_clinician_signoff: Literal[True]
    missing_items: tuple[Text, ...] = ()


class TherapyPlanOption(Contract):
    plan_id: Text
    name: Text
    uses_exoskeleton: StrictBool
    provenance: Provenance
    evidence_note: str
    review_status: str | None = None
    citations: tuple[Text, ...] = ()
    blocked_by: tuple[Text, ...] = ()
    requires_clinician_signoff: Literal[True] = True


OUTCOME_UNITS = {
    "mean_speed_ms": "m/s", "cadence_steps_min": "steps/min",
    "walk_10m_speed_ms": "m/s", "walk_6m_dist_m": "m", "tug_sec": "s",
    "lems": "pts", "scim_iii": "pts", "fma_le": "pts", "bbs": "pts",
    "wisci_ii": "levels", "mas_score": "grade", "fac": "category",
}


class ForecastResult(Contract):
    """One outcome at one horizon. Unavailable forecasts carry a reason."""

    patient_id: PatientID
    target_metric: Text
    unit: Text
    horizon_weeks: StrictInt | None = Field(None, gt=0, description="Null uses visit horizon, default one visit")
    horizon_visits: StrictInt | None = Field(None, gt=0)
    status: Literal["available", "unavailable", "blocked", "available_research_only",
                    "available_simulated_demo_only"]
    reason_code: Text | None = None
    predicted_mean: StrictFloat | None = None
    predicted_median: StrictFloat | None = None
    ci_lower_80: StrictFloat | None = None
    ci_upper_80: StrictFloat | None = None
    data_confidence: Text | None = None
    evidence_refs: tuple[Text, ...] = ()
    input_provenance: Provenance | None = None
    limitations: tuple[Text, ...] = ()
    model_version: Text | None = None
    calibration_status: Text | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def verify_interval(self):
        if self.horizon_weeks is not None and self.horizon_visits is not None:
            raise ValueError("Choose either weeks or visits")
        expected = OUTCOME_UNITS.get(self.target_metric)
        if expected is None:
            raise ValueError("Unknown outcome metric")
        if expected != self.unit:
            raise ValueError(f"Forecast unit mismatch for {self.target_metric}, expected {expected}")
        low, high = self.ci_lower_80, self.ci_upper_80
        estimates = [x for x in (self.predicted_mean, self.predicted_median) if x is not None]
        if self.status in {"blocked", "unavailable"}:
            if not self.reason_code or estimates or low is not None or high is not None:
                raise ValueError("Unavailable forecasts require a reason and no estimates")
        elif len(estimates) != 1 or low is None or high is None or not low <= estimates[0] <= high:
            raise ValueError("Expected exactly one estimate within the 80% bounds")
        elif Provenance.SIMULATED in (self.provenance, self.input_provenance) and (
            self.status != "available_simulated_demo_only"
        ):
            raise ValueError("Simulated inputs require a demo-only forecast")
        return self


class JointHealth(Contract):
    score: Percent
    status: Literal["Healthy", "Inspect", "Critical"]
    wear_pct: Percent
    thermal_pct: Percent
    current_pct: Percent
    peak_temp_c: StrictFloat
    peak_current_a: StrictFloat
    basis: Literal["shared_device_telemetry", "per_joint"]
    vibration_imputed: StrictBool
    safety_ceiling_applied: StrictBool
    unsafe_error_codes: tuple[str, ...]


class HardwareHealth(Contract):
    """Four actuator scores returned by score_joint_health."""

    hip_l: JointHealth
    hip_r: JointHealth
    knee_l: JointHealth
    knee_r: JointHealth
    provenance: Literal["calculated"] = "calculated"


class EvidenceChunk(Contract):
    rank: StrictInt = Field(ge=1)
    score: StrictFloat
    chunk_id: Text
    uid: Text
    doi: str
    pmid: str
    pmcid: str
    title: Text
    journal: str
    year: StrictInt = Field(ge=2016)
    journal_quartile: Literal["Q1", "Q2"]
    evidence_level: str
    section: str
    source_type: Literal["abstract", "fulltext_xml"]
    condition_tags: tuple[str, ...]
    citation_label: str
    provenance: Literal["published_aggregate"]
    text: Text


class CopilotAnswer(Contract):
    report_mode: Literal["auto_report", "qa"]
    cache_key: str
    generated_at_utc: AwareDatetime
    patient_id: PatientID | Literal[""] | None
    condition: str
    question: str | None
    model: Text
    generation_mode: Literal["cache_hit", "ollama_llm", "extractive_fallback"]
    patient_chart: dict[str, Any] | None
    is_safe_for_exoskeleton: StrictBool
    safety_alerts: tuple[SafetyAlert, ...]
    clinical_findings: tuple[dict[str, Any], ...]
    report_markdown: Text
    answer_markdown: Text
    cited_dois: tuple[str, ...]
    citations: tuple[dict[str, Any], ...]
    stripped_unverified_dois: tuple[str, ...]
    retrieved_passage_count: StrictInt
    latency_ms: StrictFloat
    ollama_fallback_reason: str | None
    provenance: Literal["published_aggregate_plus_clinical_rules"]
    decision_support_only: Literal[True]
    requires_clinician_signoff: Literal[True]
    disclaimer: Text
    lang: Literal["en", "ar"] = "en"
    synthesis_passes: StrictInt = 1
    evidence_audit: dict[str, Any] | None = None
    two_pass_fallback_reason: str | None = None
    evidence_sufficiency: str = "sufficient"
    verification: dict[str, Any] | None = None

    @model_validator(mode="after")
    def verify_chart(self):
        if self.patient_chart is not None:
            profile = self.patient_chart.get("profile", {})
            if (not self.patient_id or self.patient_chart.get("patient_id") != self.patient_id
                    or not isinstance(profile, dict) or profile.get("patient_id") != self.patient_id):
                raise ValueError("Chart belongs to another patient")
        return self
