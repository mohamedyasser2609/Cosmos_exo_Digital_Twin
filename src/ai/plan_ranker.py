"""M2-4: Five-plan SCI FITT catalog and AI4-first plan-ranking interface.

Filters the five SCI rehabilitation FITT plans through AI4 safety rules first,
surfaces clinical precaution advisories (e.g., fatigue and spasticity), and
never invents 8-week plan effects. Missing safety inputs fail closed; missing
plan effects return an explicit unavailable ranking status while preserving AI4
allowed/blocked filtering.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.ai.a2_ranker import (
    A2PlanRanker,
    PlanComparisonResult,
    PlanComparisonScore,
    SafetyContext,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FITT_CATALOG_PATH = PROJECT_ROOT / "knowledge" / "fitt_plans_sci.json"
REQUIRED_FITT_FIELDS = ("frequency", "intensity", "time", "type")


def load_sci_fitt_catalog(
    catalog_path: Path = DEFAULT_FITT_CATALOG_PATH,
) -> tuple[dict[str, Any], ...]:
    """Load and validate the five-plan SCI FITT catalog."""
    raw = json.loads(catalog_path.read_text(encoding="utf-8"))
    if raw.get("condition") != "sci":
        raise ValueError("SCI FITT catalog must be scoped to condition='sci'.")
    plans = raw.get("plans")
    if not isinstance(plans, list) or len(plans) != 5:
        raise ValueError("SCI FITT catalog must contain exactly five SCI plans.")
    validated: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for plan in plans:
        if not isinstance(plan, Mapping):
            raise ValueError("Each catalog entry must be a mapping.")
        plan_id = plan.get("plan_id")
        if not isinstance(plan_id, str) or not plan_id.strip() or plan_id in seen_ids:
            raise ValueError(f"Invalid or duplicate plan_id in catalog: {plan_id!r}")
        if plan.get("condition") != "sci":
            raise ValueError(f"Non-SCI plan {plan_id!r} is forbidden in A2 catalog.")
        fitt = plan.get("fitt")
        if not isinstance(fitt, Mapping) or any(
            not isinstance(fitt.get(field), str) or not fitt.get(field, "").strip()
            for field in REQUIRED_FITT_FIELDS
        ):
            raise ValueError(f"Plan {plan_id!r} is missing required FITT fields.")
        if not isinstance(plan.get("uses_exoskeleton"), bool):
            raise ValueError(f"Plan {plan_id!r} must declare boolean uses_exoskeleton.")
        seen_ids.add(plan_id)
        validated.append(dict(plan))
    return tuple(validated)


@dataclass(frozen=True)
class SciPlanRankingResult:
    """AI4-first FITT plan filtering and ranking response."""

    patient_id: str | None
    condition: str
    catalog_plan_count: int
    safety_status: str
    ranking_status: str
    plan_effects_available: bool
    safety_alerts: tuple[dict[str, Any], ...]
    allowed_plans: tuple[dict[str, Any], ...]
    blocked_plans: tuple[dict[str, Any], ...]
    ranked_plans: tuple[dict[str, Any], ...]
    plan_advisories: dict[str, tuple[dict[str, str], ...]]
    reason: str | None
    clinical_recommendation: bool
    clinician_signoff_required: bool
    simulation_display: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["requires_clinician_signoff"] = self.clinician_signoff_required
        return payload


def _attach_precaution_advisories(
    allowed_plans: Sequence[Mapping[str, Any]],
    safety_alerts: Sequence[Mapping[str, Any]],
) -> dict[str, tuple[dict[str, str], ...]]:
    """Map active AI4 precaution flags to catalog FITT guidance without inventing scores."""
    precaution_ids = [
        str(alert["id"])
        for alert in safety_alerts
        if not alert.get("blocks_exoskeleton") and alert.get("id")
    ]
    advisories: dict[str, tuple[dict[str, str], ...]] = {}
    for plan in allowed_plans:
        plan_id = str(plan["plan_id"])
        notes_map = plan.get("safety_precaution_notes") or {}
        plan_notes = []
        for flag_id in precaution_ids:
            note = notes_map.get(flag_id)
            if isinstance(note, str) and note.strip():
                plan_notes.append({"flag_id": flag_id, "advisory": note})
        if plan_notes:
            advisories[plan_id] = tuple(plan_notes)
    return advisories


class SciPlanRanker:
    """Filter the five SCI FITT plans through AI4 first; never invent plan effects."""

    def __init__(
        self,
        *,
        catalog_path: Path = DEFAULT_FITT_CATALOG_PATH,
        plan_ranker: A2PlanRanker | None = None,
    ) -> None:
        self.catalog_path = Path(catalog_path)
        self._catalog = load_sci_fitt_catalog(self.catalog_path)
        self._ranker = plan_ranker or A2PlanRanker()

    @property
    def catalog(self) -> tuple[dict[str, Any], ...]:
        return self._catalog

    def rank(
        self,
        safety_context: SafetyContext | None,
        *,
        candidate_plans: Sequence[Mapping[str, Any]] | None = None,
        scores: Mapping[str, PlanComparisonScore] | None = None,
    ) -> SciPlanRankingResult:
        """Run AI4 safety filtering first, then return explicit ranking or unavailable status."""
        plans = (
            tuple(dict(plan) for plan in candidate_plans)
            if candidate_plans is not None
            else self._catalog
        )
        if scores is None and safety_context is not None and all(
            isinstance(plan.get("sessions_per_week"), (int, float))
            and not isinstance(plan.get("sessions_per_week"), bool)
            for plan in plans
        ):
            scores = {
                str(plan["plan_id"]): PlanComparisonScore(
                    float(plan["sessions_per_week"]),
                    "scheduled_sessions_per_week", "sessions/week", "lower",
                    "heuristic",
                    "knowledge/fitt_plans_sci.json#sessions_per_week; prototype schedule-load proxy",
                )
                for plan in plans
            }
        base: PlanComparisonResult = self._ranker.compare(
            plans, safety_context, scores=scores
        )
        advisories = _attach_precaution_advisories(
            base.allowed_plans, base.safety_alerts
        )

        if base.safety_status != "validated_by_ai4":
            from src.ai.a2_simulation_metrics import compute_simulation_display_scores

            latest = safety_context.latest_assessment if safety_context is not None else {}
            lems_val = latest.get("lems") if isinstance(latest, Mapping) else None
            prov = (
                str(safety_context.provenance)
                if safety_context is not None and safety_context.provenance in {"measured", "simulated"}
                else "simulated"
            )
            display = compute_simulation_display_scores(
                str(base.patient_id or "unknown"),
                origin_stage="interim",
                baseline_lems=lems_val,
                origin_lems=lems_val,
                plans=plans,
                provenance=prov,
            )
            return SciPlanRankingResult(
                patient_id=base.patient_id,
                condition="sci",
                catalog_plan_count=len(plans),
                safety_status=base.safety_status,
                ranking_status="blocked",
                plan_effects_available=False,
                safety_alerts=base.safety_alerts,
                allowed_plans=base.allowed_plans,
                blocked_plans=base.blocked_plans,
                ranked_plans=(),
                plan_advisories={},
                reason=base.reason,
                clinical_recommendation=False,
                clinician_signoff_required=True,
                simulation_display=display,
            )

        if not base.allowed_plans:
            from src.ai.a2_simulation_metrics import compute_simulation_display_scores

            latest = safety_context.latest_assessment if safety_context is not None else {}
            lems_val = latest.get("lems") if isinstance(latest, Mapping) else None
            prov = (
                str(safety_context.provenance)
                if safety_context is not None and safety_context.provenance in {"measured", "simulated"}
                else "simulated"
            )
            display = compute_simulation_display_scores(
                str(base.patient_id or "unknown"),
                origin_stage="interim",
                baseline_lems=lems_val,
                origin_lems=lems_val,
                plans=plans,
                provenance=prov,
            )
            return SciPlanRankingResult(
                patient_id=base.patient_id,
                condition="sci",
                catalog_plan_count=len(plans),
                safety_status=base.safety_status,
                ranking_status="blocked",
                plan_effects_available=False,
                safety_alerts=base.safety_alerts,
                allowed_plans=(),
                blocked_plans=base.blocked_plans,
                ranked_plans=(),
                plan_advisories={},
                reason=base.reason or "AI4 blocked all candidate plans.",
                clinical_recommendation=False,
                clinician_signoff_required=True,
                simulation_display=display,
            )

        if base.ranking_status == "not_ranked":
            from src.ai.a2_simulation_metrics import compute_simulation_display_scores

            latest = safety_context.latest_assessment if safety_context is not None else {}
            lems_val = latest.get("lems") if isinstance(latest, Mapping) else None
            prov = (
                str(safety_context.provenance)
                if safety_context is not None and safety_context.provenance in {"measured", "simulated"}
                else "simulated"
            )
            display = compute_simulation_display_scores(
                str(base.patient_id or "unknown"),
                origin_stage="interim",
                baseline_lems=lems_val,
                origin_lems=lems_val,
                plans=plans,
                provenance=prov,
            )
            reason = (
                "Plan-specific 8-week outcome effects are unavailable; "
                "AI4 safety filtering succeeded, and no plan effects were invented."
                if scores is None
                else base.reason
            )
            return SciPlanRankingResult(
                patient_id=base.patient_id,
                condition="sci",
                catalog_plan_count=len(plans),
                safety_status=base.safety_status,
                ranking_status="unavailable",
                plan_effects_available=False,
                safety_alerts=base.safety_alerts,
                allowed_plans=base.allowed_plans,
                blocked_plans=base.blocked_plans,
                ranked_plans=(),
                plan_advisories=advisories,
                reason=reason,
                clinical_recommendation=False,
                clinician_signoff_required=True,
                simulation_display=display,
            )

        ranked_plans = tuple(
            {**dict(item), "requires_clinician_signoff": True}
            for item in base.ranked_plans
        )

        return SciPlanRankingResult(
            patient_id=base.patient_id,
            condition="sci",
            catalog_plan_count=len(plans),
            safety_status=base.safety_status,
            ranking_status=base.ranking_status,
            plan_effects_available=False,
            safety_alerts=base.safety_alerts,
            allowed_plans=base.allowed_plans,
            blocked_plans=base.blocked_plans,
            ranked_plans=ranked_plans,
            plan_advisories=advisories,
            reason=base.reason,
            clinical_recommendation=False,
            clinician_signoff_required=True,
            simulation_display=None,
        )


__all__ = [
    "DEFAULT_FITT_CATALOG_PATH",
    "PlanComparisonScore",
    "SafetyContext",
    "SciPlanRanker",
    "SciPlanRankingResult",
    "load_sci_fitt_catalog",
]
