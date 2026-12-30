"""Deterministic clinical-context layer for AI 2 Stage 1.

Produces structured, patient-isolated insights by reusing existing AI 2
preparation, source-status, and SCI MCID helpers without modifying any inputs
or performing any cross-patient reads, LLM calls, randomness, or network I/O.
"""

from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from numbers import Real
from pathlib import Path
from typing import Any, Mapping, Sequence

from src.ai.a2_analysis import OUTCOME_DIRECTIONS, OUTCOME_LABELS
from src.ai.a2_data import PatientIsolationError
from src.ai.a2_preparation import MEASUREMENT_RULES, STAGE_ORDER
from src.ai.a2_source_status import ExostimSourceStatusOverlay, SourceMeasurementStatus
from src.clinical.mcid import SCI_MCID, compare_sci_mcid


DEFAULT_CONTEXT_RULES_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "a2_context_rules.json"
)
VALID_PROVENANCES = frozenset(
    {"measured", "calculated", "simulated", "published_aggregate"}
)
OUTCOME_DOMAINS = {
    "lems": "motor",
    "walk_10m_speed_ms": "walking",
    "walk_6m_dist_m": "walking",
    "tug_sec": "walking",
    "wisci_ii": "walking",
    "scim_iii": "function",
    "mas_score": "spasticity",
}
_ARM_RE = re.compile(r"\barm\s*=\s*([A-Za-z0-9_-]+)", re.IGNORECASE)


def load_context_rules(rules_path: Path = DEFAULT_CONTEXT_RULES_PATH) -> dict[str, Any]:
    """Load deterministic context rules from JSON."""
    return json.loads(Path(rules_path).read_text(encoding="utf-8"))


def _finite(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _normalize_provenance(raw: Any, fallback: str = "calculated") -> str:
    if isinstance(raw, str) and raw in VALID_PROVENANCES:
        return raw
    return fallback if fallback in VALID_PROVENANCES else "calculated"


def _extract_arm(profile: Mapping[str, Any]) -> str | None:
    if profile.get("arm"):
        return str(profile["arm"])
    notes = profile.get("notes")
    if isinstance(notes, str):
        match = _ARM_RE.search(notes)
        if match:
            return match.group(1)
    return None


def _make_insight(
    *,
    insight_id: str,
    domain: str,
    severity: str,
    values: dict[str, Any],
    provenance: str,
    rule_source: str,
    code: str,
    unverified: bool = False,
) -> dict[str, Any]:
    if severity not in {"info", "note", "caution"}:
        raise ValueError(f"Unsupported insight severity: {severity}")
    item: dict[str, Any] = {
        "insight_id": insight_id,
        "domain": domain,
        "severity": severity,
        "values": values,
        "provenance": _normalize_provenance(provenance),
        "rule_source": rule_source,
        "code": code,
    }
    if unverified:
        item["provenance"] = "calculated"
        item["unverified"] = True
    return item


def _lookup_source_status(
    source_status: Any,
    patient_id: str,
    stage: str,
    field: str,
) -> str | None:
    if source_status is None:
        return None
    if isinstance(source_status, ExostimSourceStatusOverlay):
        entry = source_status.get(patient_id, stage, field)
        return entry.source_status if entry is not None else None
    if isinstance(source_status, Mapping):
        for key in (
            (patient_id, stage, field),
            (stage, field),
            f"{patient_id}:{stage}:{field}",
            f"{stage}:{field}",
        ):
            if key in source_status:
                val = source_status[key]
                if isinstance(val, SourceMeasurementStatus):
                    return val.source_status
                if isinstance(val, Mapping):
                    return str(val.get("source_status") or val.get("status") or "") or None
                return str(val)
    return None


def _ordered_assessments(assessments: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    def _key(row: Mapping[str, Any]) -> tuple[int, str]:
        stage = str(row.get("assessment_stage") or "")
        return STAGE_ORDER.get(stage, len(STAGE_ORDER)), str(row.get("assessment_id") or "")

    return [dict(deepcopy(r)) for r in sorted(assessments, key=_key)]


def _analyze_measure(
    *,
    patient_id: str,
    field: str,
    rows: Sequence[Mapping[str, Any]],
    source_status: Any,
    patient_provenance: str,
    rules: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze one outcome measure across ordered checkpoints without mutating inputs."""
    checkpoints_cfg = rules["checkpoints"]
    domain = OUTCOME_DOMAINS.get(field, "clinical")
    label = OUTCOME_LABELS.get(field, field)
    min_obs = int(rules["history_reliability"]["min_observed_checkpoints"])
    hist_rule_src = str(rules["history_reliability"]["rule_source"])

    observed_points: list[tuple[str, str, float]] = []
    non_completion_stages: list[str] = []
    carry_forward_stages: list[str] = []
    unknown_zero_stages: list[str] = []

    for row in rows:
        stage = str(row.get("assessment_stage") or "")
        if stage not in checkpoints_cfg:
            continue
        checkpoint_label = str(checkpoints_cfg[stage])
        val = row.get(field)
        if not _finite(val):
            continue
        num_val = float(val)
        st = _lookup_source_status(source_status, patient_id, stage, field)

        if st == "non_completion":
            non_completion_stages.append(checkpoint_label)
            continue
        if st == "last_result_carry_forward":
            carry_forward_stages.append(checkpoint_label)
            insights.append(
                _make_insight(
                    insight_id=f"INS_LRCF_{field}_{stage}".upper(),
                    domain="data_quality",
                    severity="note",
                    values={
                        "measure": field,
                        "label": label,
                        "checkpoint": checkpoint_label,
                        "value": num_val,
                    },
                    provenance=patient_provenance,
                    rule_source="src/ai/a2_source_status.py:ExostimSourceStatusOverlay",
                    code="CARRY_FORWARD_EXCLUDED",
                )
            )
            continue
        if st in {"outlier_excluded", "missing"}:
            continue

        # When source_status is missing, zeros in 10MWT and 6MWT have ambiguous meaning.
        if st is None and field in {"walk_10m_speed_ms", "walk_6m_dist_m"} and num_val == 0.0:
            unknown_zero_stages.append(checkpoint_label)
            insights.append(
                _make_insight(
                    insight_id=f"INS_UNKNOWN_ZERO_{field}_{stage}".upper(),
                    domain="data_quality",
                    severity="caution",
                    values={
                        "measure": field,
                        "label": label,
                        "checkpoint": checkpoint_label,
                        "value": num_val,
                        "status": "interpretation unknown",
                    },
                    provenance=patient_provenance,
                    rule_source="src/clinical/mcid.py:compare_sci_mcid",
                    code="INTERPRETATION_UNKNOWN",
                )
            )
            continue

        observed_points.append((stage, checkpoint_label, num_val))

    # Rule 2: baseline non-completion followed by observed measurement -> NEWLY_COMPLETED
    baseline_non_comp = checkpoints_cfg["baseline"] in non_completion_stages
    if baseline_non_comp and observed_points:
        first_stage, first_cp, first_val = observed_points[0]
        insights.append(
            _make_insight(
                insight_id=f"INS_NEWLY_COMPLETED_{field}".upper(),
                domain=domain,
                severity="info",
                values={
                    "measure": field,
                    "label": label,
                    "baseline_status": "non_completion",
                    "first_observed_checkpoint": first_cp,
                    "first_observed_value": first_val,
                },
                provenance=patient_provenance,
                rule_source="src/ai/a2_source_status.py:ExostimSourceStatusOverlay",
                code="NEWLY_COMPLETED",
            )
        )

    # Rule 8: fewer than 3 observed checkpoints -> short history
    if len(observed_points) < min_obs:
        insights.append(
            _make_insight(
                insight_id=f"INS_SHORT_HISTORY_{field}".upper(),
                domain="history_reliability",
                severity="note",
                values={
                    "measure": field,
                    "label": label,
                    "observed_checkpoints": len(observed_points),
                    "required_checkpoints": min_obs,
                    "message": str(rules["history_reliability"]["short_history_message"]),
                },
                provenance="calculated",
                rule_source=hist_rule_src,
                code="SHORT_HISTORY",
                unverified=True,
            )
        )

    # Rule 1 & 2: trend only between observed checkpoints, never from non-completion or ambiguous zero
    trend_status = "insufficient_observed"
    if len(observed_points) >= 2:
        _, from_cp, before_val = observed_points[0]
        _, to_cp, after_val = observed_points[-1]
        if field in SCI_MCID:
            mcid_res = compare_sci_mcid(
                field,
                before_val,
                after_val,
                patient_id=patient_id,
            )
            if mcid_res.status == "ambiguous_zero":
                trend_status = "ambiguous_zero"
                insights.append(
                    _make_insight(
                        insight_id=f"INS_TREND_{field}".upper(),
                        domain="data_quality",
                        severity="caution",
                        values={
                            "measure": field,
                            "label": label,
                            "from_checkpoint": from_cp,
                            "to_checkpoint": to_cp,
                            "status": "interpretation unknown",
                        },
                        provenance=patient_provenance,
                        rule_source="src/clinical/mcid.py:compare_sci_mcid",
                        code="INTERPRETATION_UNKNOWN",
                    )
                )
            else:
                trend_status = mcid_res.status
                insights.append(
                    _make_insight(
                        insight_id=f"INS_TREND_{field}".upper(),
                        domain=domain,
                        severity="info",
                        values={
                            "measure": field,
                            "label": label,
                            "from_checkpoint": from_cp,
                            "to_checkpoint": to_cp,
                            "before": mcid_res.before,
                            "after": mcid_res.after,
                            "delta": round(mcid_res.delta, 4),
                            "threshold": mcid_res.threshold,
                            "unit": mcid_res.unit,
                            "direction": mcid_res.direction,
                            "mcid_status": mcid_res.status,
                            "meaningful_change": mcid_res.meaningful_change,
                        },
                        provenance="calculated",
                        rule_source="src/clinical/mcid.py:SCI_MCID",
                        code=f"TREND_{mcid_res.status.upper()}",
                    )
                )
        else:
            direction = OUTCOME_DIRECTIONS.get(field, "higher_is_better")
            delta = after_val - before_val
            if delta == 0:
                raw_status = "no_change"
            elif (direction == "higher_is_better" and delta > 0) or (
                direction == "lower_is_better" and delta < 0
            ):
                raw_status = "improved_raw"
            else:
                raw_status = "worsened_raw"
            trend_status = raw_status
            insights.append(
                _make_insight(
                    insight_id=f"INS_TREND_{field}".upper(),
                    domain=domain,
                    severity="info",
                    values={
                        "measure": field,
                        "label": label,
                        "from_checkpoint": from_cp,
                        "to_checkpoint": to_cp,
                        "before": before_val,
                        "after": after_val,
                        "delta": round(delta, 4),
                        "direction": direction,
                        "raw_status": raw_status,
                    },
                    provenance="calculated",
                    rule_source="src/ai/a2_analysis.py:OUTCOME_DIRECTIONS",
                    code=f"TREND_{raw_status.upper()}",
                )
            )

    # Rule 6: Ceiling and floor proximity for LEMS (50), WISCI-II (20), SCIM-III (100)
    ceiling_scales = rules["ceiling_floor"]["scales"]
    if field in ceiling_scales and observed_points:
        frac = float(rules["ceiling_floor"]["fraction_of_max"])
        scale_max = float(ceiling_scales[field]["max"])
        scale_min = float(ceiling_scales[field]["min"])
        last_stage, last_cp, last_val = observed_points[-1]
        if last_val >= scale_max * (1.0 - frac):
            insights.append(
                _make_insight(
                    insight_id=f"INS_CEILING_{field}".upper(),
                    domain="ceiling_floor",
                    severity="note",
                    values={
                        "measure": field,
                        "label": label,
                        "checkpoint": last_cp,
                        "value": last_val,
                        "scale_max": scale_max,
                        "threshold": scale_max * (1.0 - frac),
                    },
                    provenance="calculated",
                    rule_source=str(rules["ceiling_floor"]["rule_source"]),
                    code="CEILING_PROXIMITY",
                    unverified=True,
                )
            )
        elif last_val <= scale_min + scale_max * frac:
            insights.append(
                _make_insight(
                    insight_id=f"INS_FLOOR_{field}".upper(),
                    domain="ceiling_floor",
                    severity="note",
                    values={
                        "measure": field,
                        "label": label,
                        "checkpoint": last_cp,
                        "value": last_val,
                        "scale_min": scale_min,
                        "threshold": scale_min + scale_max * frac,
                    },
                    provenance="calculated",
                    rule_source=str(rules["ceiling_floor"]["rule_source"]),
                    code="FLOOR_PROXIMITY",
                    unverified=True,
                )
            )

    return {
        "measure": field,
        "observed_checkpoints": len(observed_points),
        "trend_status": trend_status,
        "non_completion_checkpoints": non_completion_stages,
        "carry_forward_checkpoints": carry_forward_stages,
    }


def _check_discordance(
    measure_summaries: Mapping[str, Mapping[str, Any]],
    rules: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> None:
    """Rule 5: emit domain discordance observations without making a diagnosis."""
    lems_status = measure_summaries.get("lems", {}).get("trend_status")
    walk_statuses = [
        measure_summaries.get(m, {}).get("trend_status")
        for m in ("walk_10m_speed_ms", "walk_6m_dist_m")
    ]
    motor_up = lems_status == "meaningful_improvement"
    walk_flat = any(s in {"not_meaningful", "no_change"} for s in walk_statuses)
    walk_up = any(s == "meaningful_improvement" for s in walk_statuses)
    motor_flat = lems_status in {"not_meaningful", "no_change"}

    if (motor_up and walk_flat) or (walk_up and motor_flat):
        insights.append(
            _make_insight(
                insight_id="INS_DISCORDANT_MOTOR_WALKING",
                domain="discordance",
                severity="note",
                values={
                    "lems_trend": lems_status,
                    "walk_10m_trend": measure_summaries.get("walk_10m_speed_ms", {}).get("trend_status"),
                    "walk_6m_trend": measure_summaries.get("walk_6m_dist_m", {}).get("trend_status"),
                },
                provenance="calculated",
                rule_source=str(rules["discordance"]["rule_source"]),
                code="DISCORDANT_DOMAINS",
                unverified=True,
            )
        )


def _check_forecast_summary(
    forecast_summary: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> None:
    """Rule 9: restate forecast method/status and flag out-of-scale numeric values."""
    fc_prov = _normalize_provenance(
        forecast_summary.get("provenance") or forecast_summary.get("input_provenance"),
        fallback="calculated",
    )
    method = forecast_summary.get("method") or forecast_summary.get("protocol") or "unspecified"
    status = forecast_summary.get("status") or "summarized"

    out_of_scale: list[dict[str, Any]] = []
    outcomes = forecast_summary.get("outcomes")
    if isinstance(outcomes, Sequence):
        for entry in outcomes:
            if not isinstance(entry, Mapping):
                continue
            field = entry.get("outcome") or entry.get("target_field")
            rule = MEASUREMENT_RULES.get(str(field))
            fc = entry.get("forecast") if isinstance(entry.get("forecast"), Mapping) else entry
            if rule is None or not isinstance(fc, Mapping):
                continue
            for key in ("mean", "predicted_mean", "ci_lower_80", "ci_upper_80"):
                val = fc.get(key)
                if not _finite(val):
                    continue
                fval = float(val)
                if (rule.minimum is not None and fval < rule.minimum) or (
                    rule.maximum is not None and fval > rule.maximum
                ):
                    out_of_scale.append(
                        {"outcome": field, "field": key, "value": fval, "min": rule.minimum, "max": rule.maximum}
                    )

    insights.append(
        _make_insight(
            insight_id="INS_FORECAST_SUMMARY",
            domain="forecast",
            severity="caution" if out_of_scale else "info",
            values={
                "method": method,
                "status": status,
                "out_of_scale_values": out_of_scale,
            },
            provenance=fc_prov,
            rule_source="src/ai/a2_preparation.py:MEASUREMENT_RULES",
            code="FORECAST_OUTSIDE_SCALE" if out_of_scale else "FORECAST_RESTATEMENT",
        )
    )


def analyze_patient_context(
    profile: Mapping[str, Any],
    assessments: Sequence[Mapping[str, Any]],
    source_status: Any = None,
    forecast_summary: Mapping[str, Any] | None = None,
    *,
    rules_path: Path = DEFAULT_CONTEXT_RULES_PATH,
) -> dict[str, Any]:
    """Produce deterministic, single-patient clinical-context insights."""
    if not isinstance(profile, Mapping) or not str(profile.get("patient_id") or "").strip():
        raise PatientIsolationError("profile must contain a non-empty patient_id")
    patient_id = str(profile["patient_id"]).strip()

    for row in assessments:
        row_pid = row.get("patient_id")
        if row_pid is not None and str(row_pid).strip() != patient_id:
            raise PatientIsolationError(
                f"Mixed patient_id in assessments: expected {patient_id!r}, got {row_pid!r}"
            )

    rules = load_context_rules(rules_path)
    patient_provenance = _normalize_provenance(profile.get("provenance"), fallback="measured")
    ordered_rows = _ordered_assessments(assessments)
    insights: list[dict[str, Any]] = []
    measure_summaries: dict[str, dict[str, Any]] = {}

    for field in (
        "lems",
        "walk_10m_speed_ms",
        "walk_6m_dist_m",
        "tug_sec",
        "wisci_ii",
        "scim_iii",
        "mas_score",
    ):
        measure_summaries[field] = _analyze_measure(
            patient_id=patient_id,
            field=field,
            rows=ordered_rows,
            source_status=source_status,
            patient_provenance=patient_provenance,
            rules=rules,
            insights=insights,
        )

    _check_discordance(measure_summaries, rules, insights)

    # Rule 7: Time since injury (never invent early/late windows while null)
    tsi_cfg = rules["time_since_injury"]
    tsi_days = profile.get("time_since_onset_days")
    if _finite(tsi_days):
        if tsi_cfg.get("early_window_days") is None and tsi_cfg.get("late_window_days") is None:
            insights.append(
                _make_insight(
                    insight_id="INS_TIME_SINCE_INJURY",
                    domain="time_since_injury",
                    severity="info",
                    values={
                        "status": "time since injury recorded",
                        "days": int(tsi_days),
                    },
                    provenance=patient_provenance,
                    rule_source=str(tsi_cfg["rule_source"]),
                    code="TIME_SINCE_INJURY_RECORDED",
                )
            )

    # Rule 9: Forecast summary restatement and scale check
    if forecast_summary is not None:
        _check_forecast_summary(forecast_summary, insights)

    # Rule 11: Never mention device data for a patient who has none
    has_telemetry = bool(profile.get("has_device_telemetry")) or int(
        profile.get("telemetry_count") or 0
    ) > 0
    if not has_telemetry:
        insights.append(
            _make_insight(
                insight_id="INS_NO_DEVICE_TELEMETRY",
                domain="telemetry",
                severity="info",
                values={"message": "no device telemetry for this patient"},
                provenance=patient_provenance,
                rule_source="config/a2_context_rules.json",
                code="NO_DEVICE_TELEMETRY",
            )
        )

    # Rule 10: Passthrough patient context only (unused in calculations)
    patient_context = {
        "ais_grade": profile.get("ais_grade"),
        "injury_level": profile.get("injury_level"),
        "age": profile.get("age"),
        "arm": _extract_arm(profile),
    }

    return {
        "patient_id": patient_id,
        "provenance": patient_provenance,
        "patient_isolation": "single_patient_only",
        "patient_context": patient_context,
        "checkpoints": dict(rules["checkpoints"]),
        "measure_summaries": measure_summaries,
        "insights": insights,
        "limitations": list(rules["limitations"]),
    }
