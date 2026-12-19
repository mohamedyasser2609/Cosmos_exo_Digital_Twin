"""AI4-first plan comparison; no treatment-efficacy model is bundled."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any, Callable, Mapping, Sequence


_SCORE_BASES = frozenset({"observed", "model", "published_aggregate", "heuristic"})


@dataclass(frozen=True)
class SafetyContext:
    patient_id: str
    profile: Mapping[str, Any]
    latest_assessment: Mapping[str, Any]
    gait_metrics: Mapping[str, Any] | None
    telemetry: Sequence[Mapping[str, Any]] | Mapping[str, Any] | None
    forecast_history: Sequence[Mapping[str, Any]] | None
    provenance: str
    complete: bool


@dataclass(frozen=True)
class PlanComparisonScore:
    value: float
    criterion: str
    unit: str
    direction: str
    basis: str
    source_ref: str


@dataclass(frozen=True)
class PlanComparisonResult:
    patient_id: str | None
    safety_status: str
    ranking_status: str
    safety_alerts: tuple[dict[str, Any], ...]
    allowed_plans: tuple[dict[str, Any], ...]
    blocked_plans: tuple[dict[str, Any], ...]
    ranked_plans: tuple[dict[str, Any], ...]
    reason: str | None
    clinical_recommendation: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class A2PlanRanker:
    """Call AI4 before comparison and fail closed when safety cannot be checked."""

    def __init__(
        self,
        *,
        safety_check: Callable[..., list[dict[str, Any]]] | None = None,
        safe_plan_filter: Callable[..., dict[str, list[dict[str, Any]]]] | None = None,
        use_default_ai4: bool = True,
    ) -> None:
        self._safety_check = safety_check
        self._safe_plan_filter = safe_plan_filter
        self._use_default_ai4 = use_default_ai4

    def compare(
        self,
        candidate_plans: Sequence[Mapping[str, Any]],
        safety_context: SafetyContext | None,
        scores: Mapping[str, PlanComparisonScore] | None = None,
    ) -> PlanComparisonResult:
        plans = [dict(plan) for plan in candidate_plans]
        plan_ids = [plan.get("plan_id") for plan in plans]
        if any(not isinstance(plan_id, str) or not plan_id.strip() for plan_id in plan_ids):
            raise ValueError("every candidate plan must have a non-empty plan_id")
        if len(plan_ids) != len(set(plan_ids)):
            raise ValueError("candidate plan_id values must be unique")

        patient_id = safety_context.patient_id if safety_context else None
        unavailable_reason = self._context_unavailable_reason(safety_context)
        if unavailable_reason is not None:
            return self._fail_closed(plans, patient_id, unavailable_reason)

        checker, filterer = self._resolve_ai4()
        if checker is None or filterer is None:
            return self._fail_closed(
                plans,
                patient_id,
                "AI4 safety validation is unavailable; no plan is allowed or ranked.",
            )
        assert safety_context is not None
        alerts = checker(
            profile=dict(safety_context.profile),
            latest_assessment=dict(safety_context.latest_assessment),
            gait_metrics=(
                dict(safety_context.gait_metrics)
                if safety_context.gait_metrics is not None
                else None
            ),
            telemetry=safety_context.telemetry,
            forecast_history=safety_context.forecast_history,
        )
        filtered = filterer(plans, alerts)
        if (
            not isinstance(filtered, dict)
            or not isinstance(filtered.get("allowed_plans"), list)
            or not isinstance(filtered.get("blocked_plans"), list)
        ):
            raise TypeError("AI4 filter_safe_plans returned an invalid result shape")
        allowed = [dict(plan) for plan in filtered["allowed_plans"]]
        blocked = [dict(plan) for plan in filtered["blocked_plans"]]
        returned_ids = [
            plan.get("plan_id") for plan in allowed + blocked
        ]
        if sorted(returned_ids) != sorted(plan_ids):
            raise ValueError("AI4 filter must partition every candidate plan exactly once")

        ranked, ranking_status, ranking_reason = self._rank_allowed(allowed, scores)
        return PlanComparisonResult(
            patient_id=patient_id,
            safety_status="validated_by_ai4",
            ranking_status=ranking_status,
            safety_alerts=tuple(dict(alert) for alert in alerts),
            allowed_plans=tuple(allowed),
            blocked_plans=tuple(blocked),
            ranked_plans=tuple(ranked),
            reason=ranking_reason,
            clinical_recommendation=False,
        )

    def _resolve_ai4(
        self,
    ) -> tuple[
        Callable[..., list[dict[str, Any]]] | None,
        Callable[..., dict[str, list[dict[str, Any]]]] | None,
    ]:
        if self._safety_check is not None or self._safe_plan_filter is not None:
            return self._safety_check, self._safe_plan_filter
        if not self._use_default_ai4:
            return None, None
        try:
            from src.clinical.safety_rules import check_patient, filter_safe_plans
        except ImportError:
            return None, None
        return check_patient, filter_safe_plans

    @staticmethod
    def _context_unavailable_reason(
        context: SafetyContext | None,
    ) -> str | None:
        if context is None:
            return "complete measured patient safety context is required"
        if not context.complete:
            return "AI4 safety context is incomplete"
        if context.provenance not in {"measured", "simulated"}:
            return "patient provenance must be measured or explicitly simulated"
        provenance = context.provenance
        if (
            context.profile.get("patient_id") != context.patient_id
            or context.profile.get("condition") != "sci"
            or context.profile.get("provenance") != provenance
            or context.latest_assessment.get("patient_id") != context.patient_id
            or context.latest_assessment.get("provenance") != provenance
        ):
            return f"patient-scoped {provenance} safety records are required"
        gait = context.gait_metrics
        if not isinstance(gait, Mapping):
            return f"{provenance} gait metrics are required for AI4 validation"
        if provenance == "simulated" and gait.get("provenance") != "simulated":
            return "simulated gait metrics must carry provenance='simulated'"

        def has_numeric_value(
            values: Mapping[str, Any], keys: Sequence[str]
        ) -> bool:
            return any(
                isinstance(values.get(key), Real)
                and not isinstance(values.get(key), bool)
                and math.isfinite(float(values[key]))
                for key in keys
            )

        asymmetry_available = has_numeric_value(
            gait,
            (
                "symmetry_index",
                "stance_asymmetry_pct",
                "step_length_asymmetry_pct",
            ),
        ) or all(
            isinstance(gait.get(key), Real)
            and not isinstance(gait.get(key), bool)
            and math.isfinite(float(gait[key]))
            for key in ("stance_pct_l", "stance_pct_r")
        )
        fatigue_available = has_numeric_value(
            gait,
            ("fatigue_drop_pct", "cadence_drop_pct", "speed_drop_pct", "rpe"),
        ) or has_numeric_value(context.latest_assessment, ("rpe",))
        plateau_available = has_numeric_value(
            gait, ("consecutive_below_ci",)
        ) or context.forecast_history is not None
        if not (
            asymmetry_available and fatigue_available and plateau_available
        ):
            return (
                "complete measured gait metrics are required for AI4 validation "
                "(asymmetry, fatigue, and plateau signals)"
            )
        telemetry = context.telemetry
        if isinstance(telemetry, Mapping):
            telemetry_rows = (telemetry,)
        elif isinstance(telemetry, Sequence) and not isinstance(
            telemetry, (str, bytes)
        ):
            telemetry_rows = tuple(telemetry)
        else:
            telemetry_rows = ()
        if provenance == "simulated" and any(
            not isinstance(row, Mapping) or row.get("provenance") != "simulated"
            for row in telemetry_rows
        ):
            return "simulated telemetry must carry provenance='simulated'"
        required_telemetry_fields = {
            "motor_temp_c",
            "motor_current_a",
            "error_code",
        }
        telemetry_available = bool(telemetry_rows) and all(
            isinstance(row, Mapping)
            and required_telemetry_fields.issubset(row)
            and isinstance(row.get("motor_temp_c"), Real)
            and not isinstance(row.get("motor_temp_c"), bool)
            and math.isfinite(float(row["motor_temp_c"]))
            and isinstance(row.get("motor_current_a"), Real)
            and not isinstance(row.get("motor_current_a"), bool)
            and math.isfinite(float(row["motor_current_a"]))
            and isinstance(row.get("error_code"), str)
            and bool(row.get("error_code").strip())
            for row in telemetry_rows
        )
        if not telemetry_available:
            return (
                f"{provenance} device telemetry with motor temperature, current, and "
                "error code is required for AI4 validation"
            )
        return None

    @staticmethod
    def _rank_allowed(
        allowed: Sequence[dict[str, Any]],
        scores: Mapping[str, PlanComparisonScore] | None,
    ) -> tuple[list[dict[str, Any]], str, str | None]:
        if not allowed:
            return [], "not_ranked", "AI4 allowed no candidate plans."
        if scores is None:
            return [], "not_ranked", "No explicit comparable plan scores were supplied."

        allowed_ids = [plan["plan_id"] for plan in allowed]
        if any(plan_id not in scores for plan_id in allowed_ids):
            return [], "not_ranked", "Every allowed plan needs a comparable sourced score."
        selected = [(plan, scores[plan["plan_id"]]) for plan in allowed]
        descriptors = {
            (score.criterion, score.unit, score.direction, score.basis)
            for _, score in selected
        }
        if len(descriptors) != 1:
            return [], "not_ranked", "Scores use different criteria, units, directions, or evidence bases."
        for _, score in selected:
            if (
                not isinstance(score.value, Real)
                or isinstance(score.value, bool)
                or not math.isfinite(float(score.value))
                or score.direction not in {"higher", "lower"}
                or score.basis not in _SCORE_BASES
                or not score.criterion.strip()
                or not score.unit.strip()
                or not score.source_ref.strip()
            ):
                return [], "not_ranked", "At least one score has invalid value or provenance."

        direction = selected[0][1].direction
        selected.sort(
            key=lambda item: (
                -float(item[1].value) if direction == "higher" else float(item[1].value),
                item[0]["plan_id"],
            )
        )
        ranked = [
            {
                "plan": plan,
                "rank": index,
                "score": {
                    "value": float(score.value),
                    "criterion": score.criterion,
                    "unit": score.unit,
                    "direction": score.direction,
                    "basis": score.basis,
                    "source_ref": score.source_ref,
                },
                "interpretation": "caller-supplied research comparison only; not a treatment recommendation",
            }
            for index, (plan, score) in enumerate(selected, start=1)
        ]
        return ranked, "ranked_experimental", None

    @staticmethod
    def _fail_closed(
        plans: Sequence[dict[str, Any]],
        patient_id: str | None,
        reason: str,
    ) -> PlanComparisonResult:
        blocked = []
        for plan in plans:
            item = dict(plan)
            item["blocked_by"] = ["AI4_VALIDATION_UNAVAILABLE"]
            item["safety_reason"] = reason
            blocked.append(item)
        return PlanComparisonResult(
            patient_id=patient_id,
            safety_status="unavailable",
            ranking_status="not_ranked",
            safety_alerts=(),
            allowed_plans=(),
            blocked_plans=tuple(blocked),
            ranked_plans=(),
            reason=reason,
            clinical_recommendation=False,
        )
