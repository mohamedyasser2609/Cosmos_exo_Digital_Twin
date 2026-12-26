"""Descriptive, patient-isolated analysis of measured SCI assessment visits."""

from __future__ import annotations

import sqlite3
from collections import Counter
from dataclasses import dataclass
from statistics import median
from typing import Any

from src.ai.a2_data import (
    A2DataLoader,
    DatabaseNotFoundError,
    DatabaseReadError,
    MissingViewsError,
)
from src.ai.a2_preparation import (
    A2DataPreparer,
    MeasurementStatus,
    PreparedPatientData,
    STAGE_ORDER,
)


OUTCOME_FIELDS = (
    "walk_6m_dist_m",
    "tug_sec",
    "lems",
    "scim_iii",
    "wisci_ii",
    "mas_score",
    "walk_10m_speed_ms",
)

OUTCOME_LABELS = {
    "walk_6m_dist_m": "6MWT",
    "tug_sec": "TUG",
    "lems": "LEMS",
    "scim_iii": "SCIM-III",
    "wisci_ii": "WISCI-II",
    "mas_score": "MAS",
    "walk_10m_speed_ms": "10MWT",
}

OUTCOME_DIRECTIONS = {
    "walk_6m_dist_m": "higher_is_better",
    "tug_sec": "lower_is_better",
    "lems": "higher_is_better",
    "scim_iii": "higher_is_better",
    "wisci_ii": "higher_is_better",
    "mas_score": "lower_is_better",
    "walk_10m_speed_ms": "higher_is_better",
}

ORDINAL_FIELDS = frozenset({"wisci_ii", "mas_score"})
TRANSITION_STAGE_PAIRS = (
    ("baseline", "interim"),
    ("interim", "followup"),
    ("baseline", "followup"),
)
_ORDER_CONFLICT_CODES = frozenset(
    {"assessment_stage_timestamp_conflict", "assessment_stage_visit_conflict"}
)
_IDENTITY_QUALITY_CODES = frozenset(
    {
        "duplicate_record_id",
        "duplicate_visit_number",
        "missing_record_id",
        "invalid_visit_number",
    }
)
_EXCLUSION_REASON_PRIORITY = (
    "zero_speed_interpretation_unknown",
    "measurement_not_applicable",
    "no_documented_measurement_rule",
    "invalid_measurement_type",
    "invalid_measurement_resolution",
    "outside_documented_scale",
    "outside_documented_range",
    "above_approximate_range_review",
    "record_not_eligible_for_forecast",
    "condition_scope_unknown",
)


class A2AnalysisError(RuntimeError):
    """Raised when a safe measured-SCI descriptive analysis cannot be completed."""


@dataclass(frozen=True)
class VisitChangeSummary:
    """Aggregated within-patient changes for one ordered visit transition."""

    from_stage: str
    to_stage: str
    patient_pairs: int
    improved: int
    deteriorated: int
    unchanged: int
    median_raw_change: float | None
    minimum_raw_change: float | None
    maximum_raw_change: float | None


@dataclass(frozen=True)
class OutcomeSummary:
    """Outcome-specific counts and de-identified visit-change aggregates."""

    field: str
    label: str
    unit: str | None
    direction: str
    scale_kind: str
    patients_with_recorded_values: int
    recorded_observations: int
    missing_observations: int
    eligible_observations: int
    excluded_recorded_observations: int
    excluded_by_reason: tuple[tuple[str, int], ...]
    patients_with_at_least_two_eligible_visits: int
    ordinal_ready_patients: int
    transitions: tuple[VisitChangeSummary, ...]


@dataclass(frozen=True)
class A2DescriptiveAnalysis:
    """Aggregate results only; patient identifiers and raw rows are not returned."""

    measured_sci_patients_analyzed: int
    measured_sci_assessment_rows_analyzed: int
    simulated_sci_patients_excluded: int
    simulated_sci_assessment_rows_excluded: int
    other_non_measured_sci_assessment_rows_excluded: int
    non_measured_rows_skipped_within_measured_profiles: int
    measured_rows_missing_timestamps: int
    measured_rows_with_order_conflicts: int
    measured_rows_with_duplicate_or_invalid_visit_identity: int
    raw_post_followup_vectors_compared: int
    identical_raw_post_followup_vectors: int
    raw_vector_field_count: int
    outcomes: tuple[OutcomeSummary, ...]


@dataclass(frozen=True)
class _CohortInventory:
    measured_patient_ids: tuple[str, ...]
    measured_patients: int
    simulated_patients: int
    measured_assessments: int
    simulated_assessments: int
    other_non_measured_assessments: int


class _TransitionAccumulator:
    def __init__(self, from_stage: str, to_stage: str, numeric: bool) -> None:
        self.from_stage = from_stage
        self.to_stage = to_stage
        self.numeric = numeric
        self.improved = 0
        self.deteriorated = 0
        self.unchanged = 0
        self.raw_changes: list[float] = []

    def add(self, before: Any, after: Any, direction: str) -> None:
        if after == before:
            self.unchanged += 1
            if self.numeric:
                self.raw_changes.append(0.0)
            return

        improved = (
            after > before
            if direction == "higher_is_better"
            else after < before
        )
        if improved:
            self.improved += 1
        else:
            self.deteriorated += 1

        if self.numeric:
            self.raw_changes.append(float(after) - float(before))

    def finish(self) -> VisitChangeSummary:
        changes = self.raw_changes
        return VisitChangeSummary(
            from_stage=self.from_stage,
            to_stage=self.to_stage,
            patient_pairs=self.improved + self.deteriorated + self.unchanged,
            improved=self.improved,
            deteriorated=self.deteriorated,
            unchanged=self.unchanged,
            median_raw_change=median(changes) if changes else None,
            minimum_raw_change=min(changes) if changes else None,
            maximum_raw_change=max(changes) if changes else None,
        )


class A2DescriptiveAnalyzer:
    """Analyze measured SCI visits through the existing loader and preparer.

    Only cohort enumeration and provenance counts use aggregate/read-only SQL.
    Every patient profile, assessment, and session is then loaded through the
    patient-scoped Step 1 loader and prepared independently with Step 2.
    """

    def __init__(self, loader: A2DataLoader) -> None:
        self.loader = loader
        self.preparer = A2DataPreparer(loader)

    def analyze(self) -> A2DescriptiveAnalysis:
        inventory = self._inventory_measured_sci_cohort()
        if not inventory.measured_patient_ids:
            raise A2AnalysisError("No measured SCI patients are available to analyze.")

        counts = {
            field: {
                "recorded_patient_ids": set(),
                "eligible_visit_counts": Counter(),
                "recorded": 0,
                "missing": 0,
                "eligible": 0,
                "excluded": 0,
                "excluded_by_reason": Counter(),
                "ordinal_ready": 0,
                "transitions": {
                    pair: _TransitionAccumulator(
                        pair[0], pair[1], field not in ORDINAL_FIELDS
                    )
                    for pair in TRANSITION_STAGE_PAIRS
                },
            }
            for field in OUTCOME_FIELDS
        }

        measured_rows = 0
        skipped_non_measured_rows = 0
        missing_timestamp_rows = 0
        order_conflict_rows = 0
        identity_quality_rows = 0
        raw_vector_pairs = 0
        identical_raw_vectors = 0

        for patient_id in inventory.measured_patient_ids:
            prepared = self.preparer.prepare_patient(patient_id)
            self._validate_patient_scope(prepared, patient_id)

            measured_assessments = tuple(
                row
                for row in prepared.assessments
                if row.provenance_eligibility.provenance == "measured"
            )
            skipped_non_measured_rows += (
                len(prepared.assessments) - len(measured_assessments)
            )
            measured_rows += len(measured_assessments)

            for assessment in measured_assessments:
                codes = {flag.code for flag in assessment.quality_flags}
                missing_timestamp_rows += int("missing_timestamp" in codes)
                order_conflict_rows += int(bool(codes & _ORDER_CONFLICT_CODES))
                identity_quality_rows += int(bool(codes & _IDENTITY_QUALITY_CODES))

            eligible_by_field_and_stage: dict[str, dict[str, MeasurementStatus]] = {
                field: {} for field in OUTCOME_FIELDS
            }
            ambiguous_stage_fields: set[str] = set()
            measured_rows_by_stage: dict[str, list[PreparedAssessment]] = {}
            order_conflict_stages: set[str] = set()

            for assessment in measured_assessments:
                stage = assessment.record.get("assessment_stage")
                row_codes = {flag.code for flag in assessment.quality_flags}
                if stage in STAGE_ORDER:
                    measured_rows_by_stage.setdefault(stage, []).append(assessment)
                    if row_codes & _ORDER_CONFLICT_CODES:
                        order_conflict_stages.add(stage)
                for field in OUTCOME_FIELDS:
                    measurement = assessment.measurements[field]
                    state = counts[field]

                    if measurement.value is None or measurement.status == "missing":
                        state["missing"] += 1
                        continue

                    state["recorded"] += 1
                    state["recorded_patient_ids"].add(patient_id)
                    if not measurement.eligible_for_forecast:
                        state["excluded"] += 1
                        reason = self._primary_exclusion_reason(measurement)
                        state["excluded_by_reason"][reason] += 1
                        continue

                    state["eligible"] += 1
                    if stage in STAGE_ORDER:
                        stages = eligible_by_field_and_stage[field]
                        if stage in stages:
                            ambiguous_stage_fields.add(field)
                        else:
                            stages[stage] = measurement

            for field in OUTCOME_FIELDS:
                state = counts[field]
                readiness = prepared.forecast_readiness[field]
                valid_stages = eligible_by_field_and_stage[field]
                state["eligible_visit_counts"][patient_id] = len(valid_stages)
                if readiness.ordinal_trajectory_ready and field not in ambiguous_stage_fields:
                    state["ordinal_ready"] += 1
                    self._add_patient_transitions(
                        state["transitions"],
                        valid_stages,
                        OUTCOME_DIRECTIONS[field],
                    )

            post_rows = measured_rows_by_stage.get("interim", [])
            followup_rows = measured_rows_by_stage.get("followup", [])
            if (
                len(post_rows) == 1
                and len(followup_rows) == 1
                and not ({"interim", "followup"} & order_conflict_stages)
            ):
                post_record = post_rows[0].record
                followup_record = followup_rows[0].record
                post_measurements = post_rows[0].measurements
                followup_measurements = followup_rows[0].measurements
                if all(
                    post_measurements[field].value is not None
                    and post_measurements[field].status != "missing"
                    and followup_measurements[field].value is not None
                    and followup_measurements[field].status != "missing"
                    for field in OUTCOME_FIELDS
                ):
                    raw_vector_pairs += 1
                    if all(
                        post_record[field] == followup_record[field]
                        for field in OUTCOME_FIELDS
                    ):
                        identical_raw_vectors += 1

        if measured_rows != inventory.measured_assessments:
            raise A2AnalysisError(
                "Measured SCI assessment rows do not match the patient-scoped "
                "loader results."
            )

        outcome_summaries = tuple(
            self._finish_outcome(field, counts[field]) for field in OUTCOME_FIELDS
        )
        return A2DescriptiveAnalysis(
            measured_sci_patients_analyzed=len(inventory.measured_patient_ids),
            measured_sci_assessment_rows_analyzed=measured_rows,
            simulated_sci_patients_excluded=inventory.simulated_patients,
            simulated_sci_assessment_rows_excluded=inventory.simulated_assessments,
            other_non_measured_sci_assessment_rows_excluded=(
                inventory.other_non_measured_assessments
            ),
            non_measured_rows_skipped_within_measured_profiles=skipped_non_measured_rows,
            measured_rows_missing_timestamps=missing_timestamp_rows,
            measured_rows_with_order_conflicts=order_conflict_rows,
            measured_rows_with_duplicate_or_invalid_visit_identity=identity_quality_rows,
            raw_post_followup_vectors_compared=raw_vector_pairs,
            identical_raw_post_followup_vectors=identical_raw_vectors,
            raw_vector_field_count=len(OUTCOME_FIELDS),
            outcomes=outcome_summaries,
        )

    def _inventory_measured_sci_cohort(self) -> _CohortInventory:
        db_path = self.loader.db_path
        if not db_path.is_file():
            raise DatabaseNotFoundError(f"SQLite database does not exist: {db_path}")

        connection: sqlite3.Connection | None = None
        try:
            connection = sqlite3.connect(
                f"{db_path.resolve().as_uri()}?mode=ro",
                uri=True,
            )
            connection.execute("PRAGMA query_only = ON")
            views = {
                row[0]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'view'"
                )
            }
            if "v_sci_patients" not in views or "v_sci_assessments" not in views:
                missing = sorted(
                    {"v_sci_patients", "v_sci_assessments"} - views
                )
                raise MissingViewsError(
                    "Required SQLite view(s) are missing: " + ", ".join(missing)
                )

            columns = {
                row[1]
                for row in connection.execute("PRAGMA table_info(v_sci_patients)")
            }
            if not {"condition", "provenance", "patient_id"}.issubset(columns):
                raise A2AnalysisError(
                    "v_sci_patients must include condition, provenance, and patient_id."
                )

            measured_patient_ids = tuple(
                row[0]
                for row in connection.execute(
                    "SELECT patient_id FROM v_sci_patients "
                    "WHERE condition = ? AND provenance = ? ORDER BY patient_id",
                    ("sci", "measured"),
                )
            )
            if any(
                not isinstance(patient_id, str) or not patient_id.strip()
                for patient_id in measured_patient_ids
            ):
                raise A2AnalysisError(
                    "Measured SCI patient view contains an invalid patient ID."
                )
            if len(measured_patient_ids) != len(set(measured_patient_ids)):
                raise A2AnalysisError(
                    "Measured SCI patient view contains duplicate patient IDs."
                )

            patient_counts = dict(
                connection.execute(
                    "SELECT provenance, COUNT(*) FROM v_sci_patients "
                    "WHERE condition = ? GROUP BY provenance",
                    ("sci",),
                ).fetchall()
            )
            assessment_counts = dict(
                connection.execute(
                    "SELECT provenance, COUNT(*) FROM v_sci_assessments "
                    "GROUP BY provenance"
                ).fetchall()
            )
        except sqlite3.Error as exc:
            raise DatabaseReadError(
                f"Unable to enumerate measured SCI cohort from {db_path}: {exc}"
            ) from exc
        finally:
            if connection is not None:
                connection.close()

        measured_patients = int(patient_counts.get("measured", 0))
        if measured_patients != len(measured_patient_ids):
            raise A2AnalysisError(
                "Measured SCI patient count is inconsistent with patient IDs."
            )
        measured_assessments = int(assessment_counts.get("measured", 0))
        simulated_assessments = int(assessment_counts.get("simulated", 0))
        other_assessments = sum(
            int(count)
            for provenance, count in assessment_counts.items()
            if provenance not in {"measured", "simulated"}
        )
        return _CohortInventory(
            measured_patient_ids=measured_patient_ids,
            measured_patients=measured_patients,
            simulated_patients=int(patient_counts.get("simulated", 0)),
            measured_assessments=measured_assessments,
            simulated_assessments=simulated_assessments,
            other_non_measured_assessments=other_assessments,
        )

    @staticmethod
    def _validate_patient_scope(
        prepared: PreparedPatientData,
        patient_id: str,
    ) -> None:
        if (
            prepared.patient_id != patient_id
            or prepared.profile.get("patient_id") != patient_id
            or prepared.profile.get("condition") != "sci"
            or prepared.profile.get("provenance") != "measured"
        ):
            raise A2AnalysisError(
                "Patient-scoped preparation returned an unexpected SCI profile."
            )
        if any(
            row.record.get("patient_id") != patient_id
            for row in prepared.assessments
        ):
            raise A2AnalysisError(
                "Patient-scoped preparation returned a cross-patient assessment."
            )

    @staticmethod
    def _primary_exclusion_reason(
        measurement: MeasurementStatus,
    ) -> str:
        codes = {flag.code for flag in measurement.flags}
        for code in _EXCLUSION_REASON_PRIORITY:
            if code in codes:
                return code
        return measurement.status

    @staticmethod
    def _add_patient_transitions(
        transitions: dict[tuple[str, str], _TransitionAccumulator],
        valid_stages: dict[str, MeasurementStatus],
        direction: str,
    ) -> None:
        for pair, accumulator in transitions.items():
            before = valid_stages.get(pair[0])
            after = valid_stages.get(pair[1])
            if before is not None and after is not None:
                accumulator.add(before.value, after.value, direction)

    @staticmethod
    def _finish_outcome(
        field: str,
        state: dict[str, Any],
    ) -> OutcomeSummary:
        return OutcomeSummary(
            field=field,
            label=OUTCOME_LABELS[field],
            unit=(
                "ordinal grade"
                if field == "mas_score"
                else "ordinal level"
                if field == "wisci_ii"
                else {
                    "walk_6m_dist_m": "meters",
                    "tug_sec": "seconds",
                    "lems": "points",
                    "scim_iii": "points",
                    "walk_10m_speed_ms": "m/s",
                }[field]
            ),
            direction=OUTCOME_DIRECTIONS[field],
            scale_kind="ordinal" if field in ORDINAL_FIELDS else "numeric",
            patients_with_recorded_values=len(state["recorded_patient_ids"]),
            recorded_observations=state["recorded"],
            missing_observations=state["missing"],
            eligible_observations=state["eligible"],
            excluded_recorded_observations=state["excluded"],
            excluded_by_reason=tuple(
                sorted(state["excluded_by_reason"].items())
            ),
            patients_with_at_least_two_eligible_visits=sum(
                count >= 2
                for count in state["eligible_visit_counts"].values()
            ),
            ordinal_ready_patients=state["ordinal_ready"],
            transitions=tuple(
                accumulator.finish()
                for accumulator in state["transitions"].values()
            ),
        )


def analyze_real_sci_outcomes(
    loader: A2DataLoader,
) -> A2DescriptiveAnalysis:
    """Convenience function for the aggregate-only measured SCI analysis."""
    return A2DescriptiveAnalyzer(loader).analyze()
