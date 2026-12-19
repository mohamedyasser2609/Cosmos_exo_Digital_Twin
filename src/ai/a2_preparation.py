"""Patient-local assessment and session validation for future A2 forecasting."""

from __future__ import annotations

import math
from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from numbers import Real
from typing import Any

from src.ai.a2_data import A2DataLoader, DataQualityFlag, PatientData
from src.ai.a2_source_status import ExostimSourceStatusOverlay, SourceMeasurementStatus


MIN_TRAJECTORY_OBSERVATIONS = 2
STAGE_ORDER = {"baseline": 0, "interim": 1, "followup": 2}


@dataclass(frozen=True)
class MeasurementRule:
    unit: str
    applicable_conditions: frozenset[str]
    minimum: float | None = None
    maximum: float | None = None
    maximum_is_approximate: bool = False
    allowed_values: frozenset[float] | None = None
    integer_only: bool = False
    minimum_exclusive: bool = False


# Units and scales are taken from knowledge/clinical_assessments_manual.json.
STROKE_AND_SCI = frozenset({"stroke", "sci"})
STROKE_ONLY = frozenset({"stroke"})
SCI_ONLY = frozenset({"sci"})

MEASUREMENT_RULES: dict[str, MeasurementRule] = {
    "walk_10m_speed_ms": MeasurementRule(
        unit="m/s",
        applicable_conditions=STROKE_AND_SCI,
        minimum=0,
        maximum=2.5,
        maximum_is_approximate=True,
    ),
    "walk_6m_dist_m": MeasurementRule(
        unit="meters",
        applicable_conditions=STROKE_AND_SCI,
        minimum=0,
        maximum=700,
        maximum_is_approximate=True,
    ),
    "bbs": MeasurementRule(
        unit="points",
        applicable_conditions=STROKE_AND_SCI,
        minimum=0,
        maximum=56,
        integer_only=True,
    ),
    "fma_le": MeasurementRule(
        unit="points",
        applicable_conditions=STROKE_ONLY,
        minimum=0,
        maximum=34,
        integer_only=True,
    ),
    "tug_sec": MeasurementRule(
        unit="seconds",
        applicable_conditions=STROKE_AND_SCI,
        minimum=0,
        minimum_exclusive=True,
    ),
    "mas_score": MeasurementRule(
        applicable_conditions=STROKE_AND_SCI,
        unit="ordinal grade",
        allowed_values=frozenset({0, 1, 1.5, 2, 3, 4}),
    ),
    "fac": MeasurementRule(
        unit="ordinal category",
        applicable_conditions=STROKE_AND_SCI,
        minimum=0,
        maximum=5,
        integer_only=True,
    ),
    "lems": MeasurementRule(
        unit="points",
        applicable_conditions=SCI_ONLY,
        minimum=0,
        maximum=50,
        integer_only=True,
    ),
    "scim_iii": MeasurementRule(
        unit="points",
        applicable_conditions=SCI_ONLY,
        minimum=0,
        maximum=100,
    ),
    "wisci_ii": MeasurementRule(
        unit="ordinal level",
        applicable_conditions=SCI_ONLY,
        minimum=0,
        maximum=20,
        integer_only=True,
    ),
}
UNVALIDATED_MEASUREMENT_FIELDS = ("sensory_score",)
PREPARED_MEASUREMENT_FIELDS = tuple(MEASUREMENT_RULES) + UNVALIDATED_MEASUREMENT_FIELDS


@dataclass(frozen=True)
class PreparationFlag:
    entity: str
    record_id: Any | None
    code: str
    field: str | None
    message: str
    target_field: str | None = None


@dataclass(frozen=True)
class MeasurementStatus:
    field: str
    value: Any
    unit: str | None
    status: str
    applicability_status: str
    eligible_for_forecast: bool
    eligible_for_pipeline_demo: bool
    flags: tuple[PreparationFlag, ...]
    source_status: str | None = None
    source_cell: str | None = None


@dataclass(frozen=True)
class ProvenanceEligibility:
    provenance: Any
    source_dataset: Any
    status: str
    eligible_for_clinical_evidence: bool
    eligible_for_pipeline_demo: bool
    flags: tuple[PreparationFlag, ...]


@dataclass(frozen=True)
class PreparedAssessment:
    record: dict[str, Any]
    measurements: dict[str, MeasurementStatus]
    provenance_eligibility: ProvenanceEligibility
    quality_flags: tuple[PreparationFlag, ...]


@dataclass(frozen=True)
class PreparedSession:
    record: dict[str, Any]
    measurements: dict[str, MeasurementStatus]
    provenance_eligibility: ProvenanceEligibility
    quality_flags: tuple[PreparationFlag, ...]


@dataclass(frozen=True)
class ForecastReadiness:
    """Preparation gates; calendar_input_ready is not forecast validation."""

    target_field: str
    clinical_observation_count: int
    simulated_observation_count: int
    ordinal_trajectory_ready: bool
    ordinal_reasons: tuple[str, ...]
    pipeline_demo_ordinal_ready: bool
    pipeline_demo_ordinal_reasons: tuple[str, ...]
    calendar_timestamped_observation_count: int
    distinct_timestamp_count: int
    # This only confirms enough recorded timestamps for a future calendar-time model.
    calendar_input_ready: bool
    calendar_reasons: tuple[str, ...]


@dataclass(frozen=True)
class PreparedPatientData:
    patient_id: str
    profile: dict[str, Any]
    assessments: tuple[PreparedAssessment, ...]
    sessions: tuple[PreparedSession, ...]
    forecast_readiness: dict[str, ForecastReadiness]
    quality_flags: tuple[PreparationFlag, ...]


def _is_missing(value: Any) -> bool:
    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def _parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def _valid_visit_number(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
        and float(value).is_integer()
    )


def _convert_loader_flag(flag: DataQualityFlag) -> PreparationFlag:
    return PreparationFlag(
        entity=flag.entity,
        record_id=flag.record_id,
        code=flag.code,
        field=flag.field,
        message=flag.message,
        target_field=flag.field if flag.code == "missing_assessment_value" else None,
    )


def _provenance_eligibility(record: dict[str, Any], entity: str) -> ProvenanceEligibility:
    provenance = record.get("provenance")
    source_dataset = record.get("source_dataset")
    has_source = isinstance(source_dataset, str) and bool(source_dataset.strip())
    flags: list[PreparationFlag] = []

    def add_flag(code: str, message: str) -> None:
        flags.append(
            _row_flag(
                entity,
                record.get("assessment_id", record.get("session_id")),
                code,
                "provenance",
                message,
            )
        )

    if not has_source or not isinstance(provenance, str) or not provenance.strip():
        status = "missing_metadata"
        clinical_eligible = False
        demo_eligible = False
        add_flag(
            "missing_provenance_metadata",
            "A non-empty provenance and source_dataset are required to classify "
            "this record.",
        )
    elif provenance == "measured":
        status = "measured"
        clinical_eligible = True
        demo_eligible = False
    elif provenance == "simulated":
        status = "simulated_only"
        clinical_eligible = False
        demo_eligible = True
        add_flag(
            "simulated_not_clinical_evidence",
            "Simulated data are retained for demonstrations but are not clinical "
            "evidence.",
        )
    else:
        status = "review_required"
        clinical_eligible = False
        demo_eligible = False
        add_flag(
            "provenance_not_eligible_for_clinical_evidence",
            "This provenance is not approved as patient-level clinical evidence "
            "or demonstration data.",
        )

    return ProvenanceEligibility(
        provenance=provenance,
        source_dataset=source_dataset,
        status=status,
        eligible_for_clinical_evidence=clinical_eligible,
        eligible_for_pipeline_demo=demo_eligible,
        flags=tuple(flags),
    )


def _validate_measurement(
    field: str,
    value: Any,
    *,
    record_id: Any,
    condition: str | None,
    record_eligible: bool,
    provenance_eligibility: ProvenanceEligibility,
) -> MeasurementStatus:
    rule = MEASUREMENT_RULES.get(field)
    unit = rule.unit if rule is not None else None
    flags: list[PreparationFlag] = []
    status = "valid"
    if rule is None:
        applicability_status = "not_documented"
    elif condition is None:
        applicability_status = "unknown"
    elif condition in rule.applicable_conditions:
        applicability_status = "applicable"
    else:
        applicability_status = "not_applicable"

    def add_flag(code: str, message: str) -> None:
        flags.append(
            PreparationFlag(
                entity="assessment",
                record_id=record_id,
                code=code,
                field=field,
                message=message,
                target_field=field,
            )
        )

    if applicability_status == "not_applicable":
        status = "not_applicable"
        add_flag(
            "measurement_not_applicable",
            f"No documented clinical rule applies to condition {condition!r}.",
        )
    elif _is_missing(value):
        status = "missing"
        add_flag("missing_measurement", "Measurement is missing.")
        if rule is None:
            add_flag(
                "no_documented_measurement_rule",
                "No unit and valid range are documented for this measure.",
            )
    elif rule is None:
        status = "unvalidated"
        add_flag(
            "no_documented_measurement_rule",
            "No unit and valid range are documented for this measure.",
        )
    elif (
        not isinstance(value, Real)
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        status = "invalid"
        add_flag(
            "invalid_measurement_type",
            "Measurement must be a finite numeric value.",
        )
    elif (
        rule.integer_only
        and not float(value).is_integer()
        and provenance_eligibility.provenance != "simulated"
    ):
        status = "invalid"
        add_flag(
            "invalid_measurement_resolution",
            "Documented scale uses whole-number scores.",
        )
    elif rule.allowed_values is not None and float(value) not in rule.allowed_values:
        status = "invalid"
        add_flag(
            "outside_documented_scale",
            "Value is not one of the documented ordinal scale values.",
        )
    elif rule.minimum is not None and (
        value <= rule.minimum if rule.minimum_exclusive else value < rule.minimum
    ):
        status = "invalid"
        add_flag(
            "outside_documented_range",
            f"Value is below the documented minimum ({rule.minimum} {rule.unit}).",
        )
    elif rule.maximum is not None and value > rule.maximum:
        status = "review_required" if rule.maximum_is_approximate else "invalid"
        add_flag(
            "above_approximate_range_review"
            if rule.maximum_is_approximate
            else "outside_documented_range",
            (
                f"Value exceeds the approximate upper range "
                f"({rule.maximum} {rule.unit}); review is required."
                if rule.maximum_is_approximate
                else f"Value exceeds the documented maximum "
                f"({rule.maximum} {rule.unit})."
            ),
        )

    if applicability_status == "unknown":
        if status == "valid":
            status = "review_required"
        add_flag(
            "condition_scope_unknown",
            "Patient condition is unavailable; measurement applicability "
            "requires review.",
        )

    if (
        field == "walk_10m_speed_ms"
        and applicability_status != "not_applicable"
        and isinstance(value, Real)
        and value == 0
    ):
        status = "interpretation_unknown_requires_confirmation"
        add_flag(
            "zero_speed_interpretation_unknown",
            "Recorded zero is retained, but its clinical interpretation requires "
            "source or clinician confirmation; it is not assumed to mean "
            "inability to walk.",
        )
    elif (
        field == "walk_6m_dist_m"
        and applicability_status != "not_applicable"
        and isinstance(value, Real)
        and value == 0
    ):
        status = "interpretation_unknown_requires_confirmation"
        add_flag(
            "zero_distance_interpretation_unknown",
            "Recorded zero 6MWT distance may indicate non-completion; source or "
            "clinician confirmation is required before treating it as an observed "
            "walking distance.",
        )

    if not record_eligible:
        add_flag(
            "record_not_eligible_for_forecast",
            "Record has a duplicate or invalid patient-local record identifier "
            "and cannot be used as an independent observation.",
        )

    eligible = (
        status == "valid"
        and record_eligible
        and provenance_eligibility.eligible_for_clinical_evidence
    )
    demo_eligible = (
        status == "valid"
        and record_eligible
        and provenance_eligibility.eligible_for_pipeline_demo
    )
    return MeasurementStatus(
        field=field,
        value=value,
        unit=unit,
        status=status,
        applicability_status=applicability_status,
        eligible_for_forecast=eligible,
        eligible_for_pipeline_demo=demo_eligible,
        flags=tuple(flags),
    )


SESSION_MEASUREMENT_UNITS = {
    "duration_min": "minutes",
    "exo_assist_pct": "%",
    "step_count": "steps",
    "mean_speed_ms": "m/s",
}


def _validate_session_measurement(
    field: str, value: Any, *, record_id: Any
) -> MeasurementStatus:
    flags: list[PreparationFlag] = []
    if _is_missing(value):
        status = "missing"
        flags.append(
            _row_flag(
                "session",
                record_id,
                "missing_measurement",
                field,
                "Session measurement is missing.",
            )
        )
    elif (
        not isinstance(value, Real)
        or isinstance(value, bool)
        or not math.isfinite(float(value))
    ):
        status = "invalid"
        flags.append(
            _row_flag(
                "session",
                record_id,
                "invalid_measurement_type",
                field,
                "Session measurement must be a finite numeric value.",
            )
        )
    elif field == "step_count" and not float(value).is_integer():
        status = "invalid"
        flags.append(
            _row_flag(
                "session",
                record_id,
                "invalid_measurement_resolution",
                field,
                "Session step count must be a whole number.",
            )
        )
    else:
        status = "unvalidated"
        flags.append(
            _row_flag(
                "session",
                record_id,
                "no_documented_clinical_range",
                field,
                "Numeric value and schema unit are retained, but no clinical "
                "valid range is documented for this session measure.",
            )
        )
    return MeasurementStatus(
        field=field,
        value=value,
        unit=SESSION_MEASUREMENT_UNITS[field],
        status=status,
        applicability_status="not_assessed",
        eligible_for_forecast=False,
        eligible_for_pipeline_demo=False,
        flags=tuple(flags),
    )


def _row_flag(
    entity: str,
    record_id: Any,
    code: str,
    field: str | None,
    message: str,
) -> PreparationFlag:
    return PreparationFlag(
        entity=entity,
        record_id=record_id,
        code=code,
        field=field,
        message=message,
    )


def _duplicate_flags(
    records: tuple[dict[str, Any], ...],
    *,
    entity: str,
    id_field: str,
    number_field: str | None = None,
) -> dict[int, list[PreparationFlag]]:
    """Flag repeated IDs/numbers; identical values under different IDs may be missed."""
    flags: dict[int, list[PreparationFlag]] = {}
    id_counts = Counter(
        record.get(id_field)
        for record in records
        if not _is_missing(record.get(id_field))
    )
    number_counts = Counter(
        record.get(number_field)
        for record in records
        if number_field is not None
        and not _is_missing(record.get(number_field))
        and _valid_visit_number(record.get(number_field))
    )
    for index, record in enumerate(records):
        record_id = record.get(id_field)
        row_flags = flags.setdefault(index, [])
        if _is_missing(record_id):
            row_flags.append(
                _row_flag(
                    entity,
                    record_id,
                    "missing_record_id",
                    id_field,
                    f"{id_field} is missing.",
                )
            )
        elif id_counts[record_id] > 1:
            row_flags.append(
                _row_flag(
                    entity,
                    record_id,
                    "duplicate_record_id",
                    id_field,
                    f"Multiple {entity} rows have this {id_field}.",
                )
            )

        number = record.get(number_field) if number_field is not None else None
        if number_field is not None and not _is_missing(number):
            if not _valid_visit_number(number):
                row_flags.append(
                    _row_flag(
                        entity,
                        record_id,
                        "invalid_visit_number",
                        number_field,
                        "Visit/session number is not a whole numeric value.",
                    )
                )
            elif number_counts[number] > 1:
                row_flags.append(
                    _row_flag(
                        entity,
                        record_id,
                        "duplicate_visit_number",
                        number_field,
                        "Multiple records have this patient-local visit/session number.",
                    )
                )
    return flags


def _timestamp_flags(
    records: tuple[dict[str, Any], ...],
    *,
    entity: str,
    id_field: str,
    timestamp_field: str,
) -> tuple[dict[int, datetime], dict[int, list[PreparationFlag]]]:
    parsed: dict[int, datetime] = {}
    flags: dict[int, list[PreparationFlag]] = {}
    for index, record in enumerate(records):
        record_id = record.get(id_field)
        value = record.get(timestamp_field)
        row_flags = flags.setdefault(index, [])
        if _is_missing(value):
            row_flags.append(
                _row_flag(
                    entity,
                    record_id,
                    "missing_timestamp",
                    timestamp_field,
                    "Timestamp is missing; elapsed time cannot be established.",
                )
            )
            continue
        timestamp = _parse_timestamp(value)
        if timestamp is None:
            row_flags.append(
                _row_flag(
                    entity,
                    record_id,
                    "invalid_timestamp",
                    timestamp_field,
                    "Timestamp is not a valid ISO-8601 date/time.",
                )
            )
            continue
        parsed[index] = timestamp
    return parsed, flags


def _validate_assessment_order(
    records: tuple[dict[str, Any], ...],
    timestamps: dict[int, datetime],
    row_flags: dict[int, list[PreparationFlag]],
) -> None:
    for sort_field, code, message in (
        (
            "assessment_date",
            "assessment_stage_timestamp_conflict",
            "Assessment stages conflict with chronological assessment dates.",
        ),
        (
            "session_number",
            "assessment_stage_visit_conflict",
            "Assessment stages conflict with session-number ordering.",
        ),
    ):
        if sort_field == "assessment_date":
            ordered_indices = sorted(
                timestamps,
                key=lambda index: (timestamps[index], index),
            )
        elif all(
            _valid_visit_number(record.get(sort_field)) for record in records
        ):
            ordered_indices = sorted(
                range(len(records)),
                key=lambda index: (records[index][sort_field], index),
            )
        else:
            continue

        previous_rank: int | None = None
        for index in ordered_indices:
            stage = records[index].get("assessment_stage")
            stage_rank = STAGE_ORDER.get(stage)
            if stage_rank is None:
                continue
            if previous_rank is not None and stage_rank < previous_rank:
                record_id = records[index].get("assessment_id")
                row_flags.setdefault(index, []).append(
                    _row_flag(
                        "assessment",
                        record_id,
                        code,
                        sort_field,
                        message,
                    )
                )
            previous_rank = stage_rank


def _validate_session_order(
    records: tuple[dict[str, Any], ...],
    timestamps: dict[int, datetime],
    row_flags: dict[int, list[PreparationFlag]],
) -> None:
    if not all(_valid_visit_number(record.get("session_number")) for record in records):
        return
    ordered = sorted(
        range(len(records)),
        key=lambda index: (records[index]["session_number"], index),
    )
    previous_timestamp: datetime | None = None
    for index in ordered:
        timestamp = timestamps.get(index)
        if timestamp is None:
            continue
        if previous_timestamp is not None and timestamp < previous_timestamp:
            row_flags.setdefault(index, []).append(
                _row_flag(
                    "session",
                    records[index].get("session_id"),
                    "session_timestamp_order_conflict",
                    "session_date",
                    "Session dates go backwards as session_number increases.",
                )
            )
        previous_timestamp = timestamp


def _ordered_for_ordinal_trajectory(
    rows: list[tuple[int, PreparedAssessment]],
) -> bool:
    if len(rows) < MIN_TRAJECTORY_OBSERVATIONS:
        return False
    records = [assessment.record for _, assessment in rows]
    visit_numbers = [record.get("session_number") for record in records]
    if all(_valid_visit_number(number) for number in visit_numbers):
        return len(set(visit_numbers)) >= MIN_TRAJECTORY_OBSERVATIONS
    stages = [record.get("assessment_stage") for record in records]
    return len(set(stages)) >= MIN_TRAJECTORY_OBSERVATIONS


def _apply_source_status(
    measurement: MeasurementStatus,
    source_status: SourceMeasurementStatus | None,
    record_value: Any,
    record_id: Any,
) -> MeasurementStatus:
    flags = list(measurement.flags)

    def exclude(status: str, code: str, message: str) -> MeasurementStatus:
        flags.append(
            PreparationFlag(
                entity="assessment",
                record_id=record_id,
                code=code,
                field=measurement.field,
                message=message,
                target_field=measurement.field,
            )
        )
        return replace(
            measurement,
            status=status,
            eligible_for_forecast=False,
            eligible_for_pipeline_demo=False,
            flags=tuple(flags),
            source_status=source_status.source_status if source_status else "unmapped",
            source_cell=source_status.source_cell if source_status else None,
        )

    if source_status is None:
        return exclude(
            "source_status_unmapped",
            "source_status_mapping_missing",
            "No workbook status maps to this measured EXOSTIM assessment and outcome.",
        )

    value_mismatch = False
    if source_status.source_status in {"observed", "last_result_carry_forward"}:
        expected = source_status.expected_processed_value
        tolerance = 0.00051 if measurement.field == "walk_10m_speed_ms" else 1e-9
        value_mismatch = (
            expected is None
            or not isinstance(record_value, Real)
            or isinstance(record_value, bool)
            or not math.isfinite(float(record_value))
            or not math.isclose(
                float(record_value),
                expected,
                rel_tol=0.0,
                abs_tol=tolerance,
            )
        )
        if value_mismatch and source_status.source_status == "observed":
            return exclude(
                "source_mapping_mismatch",
                "source_measurement_value_mismatch",
                "Workbook value does not match the processed assessment value.",
            )
        if value_mismatch:
            flags.append(
                PreparationFlag(
                    entity="assessment",
                    record_id=record_id,
                    code="source_measurement_value_mismatch",
                    field=measurement.field,
                    message=(
                        "Carried-forward workbook value does not match the "
                        "processed assessment value."
                    ),
                    target_field=measurement.field,
                )
            )

    excluded_statuses = {
        "non_completion": (
            "source_non_completion",
            "source_non_completion_excluded",
            "The source workbook marks this outcome as not completed.",
        ),
        "last_result_carry_forward": (
            "source_last_result_carry_forward",
            "source_last_result_excluded",
            "The source workbook marks this as a carried-forward last result.",
        ),
        "outlier_excluded": (
            "source_outlier_excluded",
            "source_outlier_excluded",
            "The source workbook marks this outcome as excluded as an outlier.",
        ),
        "missing": (
            "source_missing",
            "source_measurement_missing",
            "The source workbook has no value for this assessment outcome.",
        ),
    }
    exclusion = excluded_statuses.get(source_status.source_status)
    if exclusion is not None:
        status, code, message = exclusion
        return exclude(status, code, message)
    if source_status.source_status != "observed":
        return exclude(
            "source_status_unrecognized",
            "source_status_unrecognized",
            f"Unrecognized workbook status: {source_status.source_status!r}.",
        )
    return replace(
        measurement,
        source_status=source_status.source_status,
        source_cell=source_status.source_cell,
    )


def _prepare_patient_data(
    patient_data: PatientData,
    source_status_overlay: ExostimSourceStatusOverlay | None = None,
) -> PreparedPatientData:
    patient_id = patient_data.profile.get("patient_id")
    if not isinstance(patient_id, str) or not patient_id:
        raise ValueError("Loaded patient profile must contain a non-empty patient_id.")
    raw_condition = patient_data.profile.get("condition")
    condition = (
        raw_condition.strip().lower()
        if isinstance(raw_condition, str) and raw_condition.strip()
        else None
    )
    apply_source_status = (
        source_status_overlay is not None
        and source_status_overlay.applies_to(patient_id, patient_data.profile)
    )

    source_assessments = tuple(deepcopy(patient_data.assessments))
    source_sessions = tuple(deepcopy(patient_data.sessions))
    for entity, records in (
        ("assessment", source_assessments),
        ("session", source_sessions),
    ):
        if any(record.get("patient_id") != patient_id for record in records):
            raise ValueError(
                f"Mixed patient IDs found in {entity} records for {patient_id!r}."
            )

    assessment_row_flags = _duplicate_flags(
        source_assessments,
        entity="assessment",
        id_field="assessment_id",
        number_field="session_number",
    )
    assessment_timestamps, assessment_timestamp_flags = _timestamp_flags(
        source_assessments,
        entity="assessment",
        id_field="assessment_id",
        timestamp_field="assessment_date",
    )
    for index, flags in assessment_timestamp_flags.items():
        assessment_row_flags.setdefault(index, []).extend(flags)
    _validate_assessment_order(
        source_assessments, assessment_timestamps, assessment_row_flags
    )

    session_row_flags = _duplicate_flags(
        source_sessions,
        entity="session",
        id_field="session_id",
        number_field="session_number",
    )
    session_timestamps, session_timestamp_flags = _timestamp_flags(
        source_sessions,
        entity="session",
        id_field="session_id",
        timestamp_field="session_date",
    )
    for index, flags in session_timestamp_flags.items():
        session_row_flags.setdefault(index, []).extend(flags)
    _validate_session_order(source_sessions, session_timestamps, session_row_flags)

    for source_flag in patient_data.quality_flags:
        if source_flag.entity == "assessment":
            for index, record in enumerate(source_assessments):
                if record.get("assessment_id") == source_flag.record_id:
                    assessment_row_flags.setdefault(index, []).append(
                        _convert_loader_flag(source_flag)
                    )
        elif source_flag.entity == "session":
            for index, record in enumerate(source_sessions):
                if record.get("session_id") == source_flag.record_id:
                    session_row_flags.setdefault(index, []).append(
                        _convert_loader_flag(source_flag)
                    )

    prepared_assessments: list[PreparedAssessment] = []
    patient_flags: list[PreparationFlag] = [
        _convert_loader_flag(flag) for flag in patient_data.quality_flags
    ]

    for index, record in enumerate(source_assessments):
        row_flags = assessment_row_flags.get(index, [])
        invalid_record_identity = any(
            flag.code
            in {
                "duplicate_record_id",
                "duplicate_visit_number",
                "missing_record_id",
                "invalid_visit_number",
            }
            for flag in row_flags
        )
        provenance_eligibility = _provenance_eligibility(record, "assessment")
        row_flags.extend(provenance_eligibility.flags)
        measurements: dict[str, MeasurementStatus] = {}
        for field in PREPARED_MEASUREMENT_FIELDS:
            measurement = _validate_measurement(
                field,
                record.get(field),
                record_id=record.get("assessment_id"),
                condition=condition,
                record_eligible=not invalid_record_identity,
                provenance_eligibility=provenance_eligibility,
            )
            if apply_source_status:
                source_status = source_status_overlay.get(
                    patient_id,
                    str(record.get("assessment_stage")),
                    field,
                )
                measurement = _apply_source_status(
                    measurement,
                    source_status,
                    record.get(field),
                    record.get("assessment_id"),
                )
            measurements[field] = measurement
            row_flags.extend(measurement.flags)

        stage = record.get("assessment_stage")
        if stage not in STAGE_ORDER and stage != "single_visit":
            row_flags.append(
                _row_flag(
                    "assessment",
                    record.get("assessment_id"),
                    "invalid_assessment_stage",
                    "assessment_stage",
                    "Assessment stage is missing or not a documented stage.",
                )
            )

        prepared_row = PreparedAssessment(
            record=record,
            measurements=measurements,
            provenance_eligibility=provenance_eligibility,
            quality_flags=tuple(row_flags),
        )
        prepared_assessments.append(prepared_row)
        patient_flags.extend(row_flags)

    prepared_sessions: list[PreparedSession] = []
    for index, record in enumerate(source_sessions):
        row_flags = session_row_flags.get(index, [])
        provenance_eligibility = _provenance_eligibility(record, "session")
        row_flags.extend(provenance_eligibility.flags)
        if _is_missing(record.get("session_number")):
            row_flags.append(
                _row_flag(
                    "session",
                    record.get("session_id"),
                    "missing_session_number",
                    "session_number",
                    "Session number is missing.",
                )
            )
        measurements: dict[str, MeasurementStatus] = {}
        for field in SESSION_MEASUREMENT_UNITS:
            measurement = _validate_session_measurement(
                field, record.get(field), record_id=record.get("session_id")
            )
            measurements[field] = measurement
            row_flags.extend(measurement.flags)
        prepared_row = PreparedSession(
            record=record,
            measurements=measurements,
            provenance_eligibility=provenance_eligibility,
            quality_flags=tuple(row_flags),
        )
        prepared_sessions.append(prepared_row)
        patient_flags.extend(row_flags)

    readiness: dict[str, ForecastReadiness] = {}
    order_conflict_codes = {
        "assessment_stage_timestamp_conflict",
        "assessment_stage_visit_conflict",
    }
    for field in PREPARED_MEASUREMENT_FIELDS:
        clinical_rows = [
            (index, assessment)
            for index, assessment in enumerate(prepared_assessments)
            if assessment.measurements[field].eligible_for_forecast
        ]
        simulated_count = sum(
            1
            for assessment in prepared_assessments
            if assessment.measurements[field].eligible_for_pipeline_demo
            and assessment.provenance_eligibility.status == "simulated_only"
        )
        ordinal_rows = [
            (index, assessment)
            for index, assessment in clinical_rows
            if assessment.record.get("assessment_stage") in STAGE_ORDER
            and not any(
                flag.code in order_conflict_codes
                for flag in assessment.quality_flags
            )
        ]
        demo_ordinal_rows = [
            (index, assessment)
            for index, assessment in enumerate(prepared_assessments)
            if assessment.measurements[field].eligible_for_pipeline_demo
            and assessment.provenance_eligibility.status == "simulated_only"
            and assessment.record.get("assessment_stage") in STAGE_ORDER
            and not any(
                flag.code in order_conflict_codes
                for flag in assessment.quality_flags
            )
        ]
        clinical_order_conflict = any(
            assessment.measurements[field].eligible_for_forecast
            and any(
                flag.code in order_conflict_codes
                for flag in assessment.quality_flags
            )
            for assessment in prepared_assessments
        )
        demo_order_conflict = any(
            assessment.measurements[field].eligible_for_pipeline_demo
            and assessment.provenance_eligibility.status == "simulated_only"
            and any(
                flag.code in order_conflict_codes
                for flag in assessment.quality_flags
            )
            for assessment in prepared_assessments
        )
        ordinal_ready = (
            _ordered_for_ordinal_trajectory(ordinal_rows) and not clinical_order_conflict
        )
        demo_ordinal_ready = (
            _ordered_for_ordinal_trajectory(demo_ordinal_rows)
            and not demo_order_conflict
        )

        ordinal_reasons: list[str] = []
        if not ordinal_ready:
            if clinical_order_conflict:
                ordinal_reasons.append("assessment_order_inconsistent")
            if len(clinical_rows) < MIN_TRAJECTORY_OBSERVATIONS:
                ordinal_reasons.append("insufficient_clinical_evidence_observations")
                if simulated_count:
                    ordinal_reasons.append("simulated_data_not_clinical_evidence")
            elif (
                len(ordinal_rows) < MIN_TRAJECTORY_OBSERVATIONS
                and not clinical_order_conflict
            ):
                ordinal_reasons.append("insufficient_ordered_observations")
            elif not ordinal_reasons:
                ordinal_reasons.append("assessment_order_inconsistent")

        demo_ordinal_reasons: list[str] = []
        if not demo_ordinal_ready:
            if demo_order_conflict:
                demo_ordinal_reasons.append("assessment_order_inconsistent")
            if len(demo_ordinal_rows) < MIN_TRAJECTORY_OBSERVATIONS:
                demo_ordinal_reasons.append("insufficient_pipeline_demo_observations")
            elif not demo_ordinal_reasons:
                demo_ordinal_reasons.append("assessment_order_inconsistent")

        calendar_rows = [
            (index, assessment)
            for index, assessment in ordinal_rows
            if index in assessment_timestamps
        ]
        distinct_timestamps = {
            assessment_timestamps[index] for index, _ in calendar_rows
        }
        calendar_ready = (
            len(calendar_rows) >= MIN_TRAJECTORY_OBSERVATIONS
            and len(distinct_timestamps) >= MIN_TRAJECTORY_OBSERVATIONS
            and not clinical_order_conflict
        )
        calendar_reasons: list[str] = []
        if not calendar_ready:
            if clinical_order_conflict:
                calendar_reasons.append("assessment_order_inconsistent")
            if len(distinct_timestamps) < MIN_TRAJECTORY_OBSERVATIONS:
                calendar_reasons.append(
                    "calendar_forecasting_not_supported_missing_or_insufficient_dates"
                )

        target_readiness = ForecastReadiness(
            target_field=field,
            clinical_observation_count=len(clinical_rows),
            simulated_observation_count=simulated_count,
            ordinal_trajectory_ready=ordinal_ready,
            ordinal_reasons=tuple(ordinal_reasons),
            pipeline_demo_ordinal_ready=demo_ordinal_ready,
            pipeline_demo_ordinal_reasons=tuple(demo_ordinal_reasons),
            calendar_timestamped_observation_count=len(calendar_rows),
            distinct_timestamp_count=len(distinct_timestamps),
            calendar_input_ready=calendar_ready,
            calendar_reasons=tuple(calendar_reasons),
        )
        readiness[field] = target_readiness
        for reason in (
            target_readiness.ordinal_reasons
            + target_readiness.pipeline_demo_ordinal_reasons
            + target_readiness.calendar_reasons
        ):
            patient_flags.append(
                PreparationFlag(
                    entity="patient",
                    record_id=patient_id,
                    code=reason,
                    field=None,
                    message=f"{field} preparation status: {reason.replace('_', ' ')}.",
                    target_field=field,
                )
            )

    return PreparedPatientData(
        patient_id=patient_id,
        profile=deepcopy(patient_data.profile),
        assessments=tuple(prepared_assessments),
        sessions=tuple(prepared_sessions),
        forecast_readiness=readiness,
        quality_flags=tuple(patient_flags),
    )


class A2DataPreparer:
    """Prepare one patient at a time using the existing Step 1 loader."""

    def __init__(
        self,
        loader: A2DataLoader,
        *,
        source_status_overlay: ExostimSourceStatusOverlay | None = None,
    ) -> None:
        self.loader = loader
        self.source_status_overlay = source_status_overlay

    def prepare_loaded_patient(self, patient_data: PatientData) -> PreparedPatientData:
        """Validate one already-loaded patient without mutating its source rows."""
        return _prepare_patient_data(patient_data, self.source_status_overlay)

    def prepare_patient(self, patient_id: str) -> PreparedPatientData:
        """Load and validate one patient without merging or changing observations."""
        return self.prepare_loaded_patient(self.loader.load_patient(patient_id))
