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
from src.ai.a2_source_status import (
    EXOSTIM_SOURCE_DATASET,
    ExostimSourceStatusOverlay,
    SourceMeasurementStatus,
)
from src.clinical.mcid import SCI_MCID, compare_sci_mcid


DEFAULT_CONTEXT_RULES_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "a2_context_rules.json"
)
VALID_PROVENANCES = frozenset(
    {"measured", "calculated", "simulated", "published_aggregate"}
)
VALID_VERIFICATION_STATUSES = frozenset(
    {"repo_sourced_not_independently_verified", "no_citation_in_repo"}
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


def _is_exostim_measured(profile: Mapping[str, Any]) -> bool:
    return (
        profile.get("provenance") == "measured"
        and profile.get("source_dataset") == EXOSTIM_SOURCE_DATASET
    )


def _build_checkpoint_labels(
    profile: Mapping[str, Any],
    ordered_rows: Sequence[Mapping[str, Any]],
    rules: Mapping[str, Any],
) -> dict[str, str]:
    """Return protocol-specific checkpoint labels without inventing session counts."""
    if _is_exostim_measured(profile):
        return dict(rules["checkpoints"]["exostim_measured"])

    neutral = dict(rules["checkpoints"]["neutral"])
    labels: dict[str, str] = {}
    for stage, base_label in neutral.items():
        session_num = next(
            (
                row.get("session_number")
                for row in ordered_rows
                if row.get("assessment_stage") == stage
                and row.get("session_number") is not None
            ),
            None,
        )
        if session_num is not None:
            labels[stage] = f"{base_label} (session {int(session_num)})"
        else:
            labels[stage] = base_label
    return labels


def _make_insight(
    *,
    insight_id: str,
    domain: str,
    severity: str,
    values: dict[str, Any],
    provenance: str,
    rule_source: str,
    code: str,
    verification_status: str,
    force_calculated: bool = False,
) -> dict[str, Any]:
    if severity not in {"info", "note", "caution"}:
        raise ValueError(f"Unsupported insight severity: {severity}")
    if verification_status not in VALID_VERIFICATION_STATUSES:
        raise ValueError(f"Unsupported verification_status: {verification_status}")
    return {
        "insight_id": insight_id,
        "domain": domain,
        "severity": severity,
        "values": values,
        "provenance": "calculated" if force_calculated else _normalize_provenance(provenance),
        "rule_source": rule_source,
        "code": code,
        "verification_status": verification_status,
        "unverified": True,
    }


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


def _evaluate_window(
    *,
    patient_id: str,
    field: str,
    window_name: str,
    start_pt: dict[str, Any],
    end_pt: dict[str, Any],
    patient_provenance: str,
    insights: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compare two real checkpoints within one explicit window without mixing windows."""
    domain = OUTCOME_DOMAINS.get(field, "clinical")
    label = OUTCOME_LABELS.get(field, field)
    from_cp = start_pt["checkpoint"]
    to_cp = end_pt["checkpoint"]
    start_kind = start_pt["kind"]
    end_kind = end_pt["kind"]
    win_suffix = window_name.upper()

    if start_kind == "interpretation_unknown" or end_kind == "interpretation_unknown":
        return {
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "trend_status": "ambiguous_zero",
            "values": {"measure": field, "status": "interpretation unknown"},
        }

    if start_kind == "non_completion" and end_kind == "valid":
        vals = {
            "measure": field,
            "label": label,
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "baseline_status": "non_completion",
            "first_observed_value": end_pt["value"],
            "status": "became able to complete",
        }
        insights.append(
            _make_insight(
                insight_id=f"INS_BECAME_ABLE_{field}_{win_suffix}".upper(),
                domain=domain,
                severity="info",
                values=vals,
                provenance=patient_provenance,
                rule_source="src/ai/a2_source_status.py:ExostimSourceStatusOverlay",
                code="BECAME_ABLE_TO_COMPLETE",
                verification_status="repo_sourced_not_independently_verified",
            )
        )
        return {
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "trend_status": "became_able_to_complete",
            "values": vals,
        }

    if start_kind == "non_completion" and end_kind == "non_completion":
        vals = {
            "measure": field,
            "label": label,
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "status": "still unable to complete",
        }
        insights.append(
            _make_insight(
                insight_id=f"INS_STILL_UNABLE_{field}_{win_suffix}".upper(),
                domain=domain,
                severity="note",
                values=vals,
                provenance=patient_provenance,
                rule_source="src/ai/a2_source_status.py:ExostimSourceStatusOverlay",
                code="STILL_UNABLE_TO_COMPLETE",
                verification_status="repo_sourced_not_independently_verified",
            )
        )
        return {
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "trend_status": "still_unable_to_complete",
            "values": vals,
        }

    if start_kind == "valid" and end_kind == "non_completion":
        vals = {
            "measure": field,
            "label": label,
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "status": "became unable to complete",
        }
        return {
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "trend_status": "became_unable_to_complete",
            "values": vals,
        }

    before_val = float(start_pt["value"])
    after_val = float(end_pt["value"])
    if field in SCI_MCID:
        mcid_res = compare_sci_mcid(field, before_val, after_val, patient_id=patient_id)
        if mcid_res.status == "ambiguous_zero":
            return {
                "window": window_name,
                "from_checkpoint": from_cp,
                "to_checkpoint": to_cp,
                "trend_status": "ambiguous_zero",
                "values": {"measure": field, "status": "interpretation unknown"},
            }

        # Rule 4: round delta to 6 decimals before comparing against threshold
        rounded_delta = round(after_val - before_val, 6)
        status = mcid_res.status
        meaningful = mcid_res.meaningful_change
        if status == "not_meaningful" and round(abs(rounded_delta), 6) >= round(mcid_res.threshold, 6):
            status = "meaningful_improvement" if rounded_delta > 0 else "meaningful_deterioration"
            meaningful = True

        vals = {
            "measure": field,
            "label": label,
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "before": mcid_res.before,
            "after": mcid_res.after,
            "delta": rounded_delta,
            "threshold": mcid_res.threshold,
            "unit": mcid_res.unit,
            "direction": mcid_res.direction,
            "mcid_status": status,
            "meaningful_change": meaningful,
        }
        insights.append(
            _make_insight(
                insight_id=f"INS_TREND_{field}_{win_suffix}".upper(),
                domain=domain,
                severity="info",
                values=vals,
                provenance="calculated",
                rule_source="src/clinical/mcid.py:SCI_MCID",
                code=f"TREND_{status.upper()}",
                verification_status="repo_sourced_not_independently_verified",
                force_calculated=True,
            )
        )
        return {
            "window": window_name,
            "from_checkpoint": from_cp,
            "to_checkpoint": to_cp,
            "trend_status": status,
            "values": vals,
        }

    direction = OUTCOME_DIRECTIONS.get(field, "higher_is_better")
    rounded_delta = round(after_val - before_val, 6)
    if rounded_delta == 0:
        raw_status = "no_change"
    elif (direction == "higher_is_better" and rounded_delta > 0) or (
        direction == "lower_is_better" and rounded_delta < 0
    ):
        raw_status = "improved_raw"
    else:
        raw_status = "worsened_raw"

    vals = {
        "measure": field,
        "label": label,
        "window": window_name,
        "from_checkpoint": from_cp,
        "to_checkpoint": to_cp,
        "before": before_val,
        "after": after_val,
        "delta": rounded_delta,
        "direction": direction,
        "raw_status": raw_status,
    }
    insights.append(
        _make_insight(
            insight_id=f"INS_TREND_{field}_{win_suffix}".upper(),
            domain=domain,
            severity="info",
            values=vals,
            provenance="calculated",
            rule_source="src/ai/a2_analysis.py:OUTCOME_DIRECTIONS (no citation in repo)",
            code=f"TREND_{raw_status.upper()}",
            verification_status="no_citation_in_repo",
            force_calculated=True,
        )
    )
    return {
        "window": window_name,
        "from_checkpoint": from_cp,
        "to_checkpoint": to_cp,
        "trend_status": raw_status,
        "values": vals,
    }


def _analyze_measure(
    *,
    patient_id: str,
    field: str,
    rows: Sequence[Mapping[str, Any]],
    checkpoint_labels: Mapping[str, str],
    source_status: Any,
    patient_provenance: str,
    rules: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> dict[str, Any]:
    """Analyze one outcome measure across real checkpoints without mixing time windows."""
    label = OUTCOME_LABELS.get(field, field)
    min_obs = int(rules["history_reliability"]["min_observed_checkpoints"])
    hist_rule_src = str(rules["history_reliability"]["rule_source"])

    real_points: list[dict[str, Any]] = []
    valid_numeric_points: list[dict[str, Any]] = []
    carry_forward_stages: list[str] = []

    for row in rows:
        stage = str(row.get("assessment_stage") or "")
        if stage not in checkpoint_labels:
            continue
        checkpoint_label = str(checkpoint_labels[stage])
        val = row.get(field)
        if not _finite(val):
            continue
        num_val = float(val)
        st = _lookup_source_status(source_status, patient_id, stage, field)

        if st in {"last_result_carry_forward", "source_last_result_carry_forward"}:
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
                    verification_status="repo_sourced_not_independently_verified",
                )
            )
            continue
        if st in {"outlier_excluded", "missing"}:
            continue

        if st in {"non_completion", "source_non_completion"}:
            real_points.append({"stage": stage, "checkpoint": checkpoint_label, "kind": "non_completion", "value": None})
            continue

        if st is None and field in {"walk_10m_speed_ms", "walk_6m_dist_m"} and num_val == 0.0:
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
                    verification_status="repo_sourced_not_independently_verified",
                )
            )
            real_points.append({"stage": stage, "checkpoint": checkpoint_label, "kind": "interpretation_unknown", "value": None})
            continue

        pt = {"stage": stage, "checkpoint": checkpoint_label, "kind": "valid", "value": num_val}
        real_points.append(pt)
        valid_numeric_points.append(pt)

    if len(valid_numeric_points) < min_obs:
        insights.append(
            _make_insight(
                insight_id=f"INS_SHORT_HISTORY_{field}".upper(),
                domain="history_reliability",
                severity="note",
                values={
                    "measure": field,
                    "label": label,
                    "observed_checkpoints": len(valid_numeric_points),
                    "required_checkpoints": min_obs,
                    "message": str(rules["history_reliability"]["short_history_message"]),
                },
                provenance="calculated",
                rule_source=hist_rule_src,
                code="SHORT_HISTORY",
                verification_status="no_citation_in_repo",
                force_calculated=True,
            )
        )

    windows: dict[str, dict[str, Any]] = {}
    if len(real_points) >= 2:
        windows["first_vs_last"] = _evaluate_window(
            patient_id=patient_id,
            field=field,
            window_name="first_vs_last",
            start_pt=real_points[0],
            end_pt=real_points[-1],
            patient_provenance=patient_provenance,
            insights=insights,
        )

    by_stage = {pt["stage"]: pt for pt in real_points}
    if "interim" in by_stage and "followup" in by_stage:
        windows["interim_vs_last"] = _evaluate_window(
            patient_id=patient_id,
            field=field,
            window_name="interim_vs_last",
            start_pt=by_stage["interim"],
            end_pt=by_stage["followup"],
            patient_provenance=patient_provenance,
            insights=insights,
        )

    # Ceiling and floor proximity for LEMS (50), WISCI-II (20), SCIM-III (100)
    ceiling_scales = rules["ceiling_floor"]["scales"]
    if field in ceiling_scales and valid_numeric_points:
        frac = float(rules["ceiling_floor"]["fraction_of_max"])
        scale_max = float(ceiling_scales[field]["max"])
        scale_min = float(ceiling_scales[field]["min"])
        last_pt = valid_numeric_points[-1]
        last_val = float(last_pt["value"])
        if last_val >= scale_max * (1.0 - frac):
            insights.append(
                _make_insight(
                    insight_id=f"INS_CEILING_{field}".upper(),
                    domain="ceiling_floor",
                    severity="note",
                    values={
                        "measure": field,
                        "label": label,
                        "checkpoint": last_pt["checkpoint"],
                        "value": last_val,
                        "scale_max": scale_max,
                        "threshold": scale_max * (1.0 - frac),
                    },
                    provenance="calculated",
                    rule_source=str(rules["ceiling_floor"]["rule_source"]),
                    code="CEILING_PROXIMITY",
                    verification_status="no_citation_in_repo",
                    force_calculated=True,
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
                        "checkpoint": last_pt["checkpoint"],
                        "value": last_val,
                        "scale_min": scale_min,
                        "threshold": scale_min + scale_max * frac,
                    },
                    provenance="calculated",
                    rule_source=str(rules["ceiling_floor"]["rule_source"]),
                    code="FLOOR_PROXIMITY",
                    verification_status="no_citation_in_repo",
                    force_calculated=True,
                )
            )

    primary_win = windows.get("first_vs_last")
    return {
        "measure": field,
        "observed_checkpoints": len(valid_numeric_points),
        "trend_status": primary_win["trend_status"] if primary_win else None,
        "windows": windows,
        "carry_forward_checkpoints": carry_forward_stages,
    }


def _shows_below_threshold_improvement(win_entry: Mapping[str, Any]) -> bool:
    if win_entry.get("trend_status") != "not_meaningful":
        return False
    tv = win_entry.get("values") or {}
    delta = tv.get("delta")
    direction = tv.get("direction", "higher_is_better")
    if not _finite(delta):
        return False
    return (direction == "higher_is_better" and float(delta) > 0) or (
        direction == "lower_is_better" and float(delta) < 0
    )


def _check_discordance(
    measure_summaries: Mapping[str, Mapping[str, Any]],
    rules: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> None:
    """Evaluate walking disagreement and strength-walking discordance per window."""
    walking_measures = tuple(rules["discordance"]["walking_measures"])
    strength_measure = str(rules["discordance"]["strength_measure"])
    rule_source = str(rules["discordance"]["rule_source"])

    for window_name in ("first_vs_last", "interim_vs_last"):
        lems_win = measure_summaries.get(strength_measure, {}).get("windows", {}).get(window_name)
        walking_wins = {
            m: measure_summaries[m]["windows"][window_name]
            for m in walking_measures
            if window_name in measure_summaries.get(m, {}).get("windows", {})
            and measure_summaries[m]["windows"][window_name].get("trend_status") != "ambiguous_zero"
        }
        if lems_win is None and not walking_wins:
            continue

        if lems_win is not None and not walking_wins:
            insights.append(
                _make_insight(
                    insight_id=f"INS_WALKING_NOT_ASSESSABLE_{window_name}".upper(),
                    domain="discordance",
                    severity="note",
                    values={"window": window_name, "message": "walking not assessable"},
                    provenance="calculated",
                    rule_source=rule_source,
                    code="WALKING_NOT_ASSESSABLE",
                    verification_status="no_citation_in_repo",
                    force_calculated=True,
                )
            )
            continue

        walking_trends = {m: w["trend_status"] for m, w in walking_wins.items()}
        lems_trend = lems_win["trend_status"] if lems_win else None
        per_measure_trends = {strength_measure: lems_trend, **walking_trends}
        per_measure_values = {
            **({strength_measure: lems_win["values"]} if lems_win else {}),
            **{m: w["values"] for m, w in walking_wins.items()},
        }

        meaningful_or_able = {
            m for m, st in walking_trends.items()
            if st in {"meaningful_improvement", "became_able_to_complete"}
        }
        not_meaningful_or_declined = {
            m for m, st in walking_trends.items()
            if st in {
                "not_meaningful",
                "no_change",
                "meaningful_deterioration",
                "worsened_raw",
                "still_unable_to_complete",
                "became_unable_to_complete",
            }
        }
        win_suffix = window_name.upper()

        if meaningful_or_able and not_meaningful_or_declined:
            insights.append(
                _make_insight(
                    insight_id=f"INS_WALKING_MEASURES_DISAGREE_{win_suffix}",
                    domain="discordance",
                    severity="note",
                    values={
                        "window": window_name,
                        "per_measure_trends": per_measure_trends,
                        "per_measure_values": per_measure_values,
                    },
                    provenance="calculated",
                    rule_source=rule_source,
                    code="WALKING_MEASURES_DISAGREE",
                    verification_status="no_citation_in_repo",
                    force_calculated=True,
                )
            )

        if lems_trend == "meaningful_improvement" and walking_wins and not meaningful_or_able:
            any_improved_raw = any(st == "improved_raw" for st in walking_trends.values())
            any_below_threshold = any(
                _shows_below_threshold_improvement(w) for w in walking_wins.values()
            )
            if any_improved_raw or any_below_threshold:
                insights.append(
                    _make_insight(
                        insight_id=f"INS_STRENGTH_MEETS_THRESHOLD_WALKING_BELOW_OR_UNTHRESHOLDED_{win_suffix}",
                        domain="discordance",
                        severity="note",
                        values={
                            "window": window_name,
                            "per_measure_trends": per_measure_trends,
                            "per_measure_values": per_measure_values,
                        },
                        provenance="calculated",
                        rule_source=rule_source,
                        code="STRENGTH_MEETS_THRESHOLD_WALKING_BELOW_OR_UNTHRESHOLDED",
                        verification_status="no_citation_in_repo",
                        force_calculated=True,
                    )
                )
            else:
                insights.append(
                    _make_insight(
                        insight_id=f"INS_STRENGTH_WALKING_DISCORDANT_{win_suffix}",
                        domain="discordance",
                        severity="note",
                        values={
                            "window": window_name,
                            "per_measure_trends": per_measure_trends,
                            "per_measure_values": per_measure_values,
                        },
                        provenance="calculated",
                        rule_source=rule_source,
                        code="STRENGTH_WALKING_DISCORDANT",
                        verification_status="no_citation_in_repo",
                        force_calculated=True,
                    )
                )


def _check_telemetry(
    profile: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> str:
    """Handle three telemetry states with provenance='calculated'."""
    has_key = "has_device_telemetry" in profile and profile.get("has_device_telemetry") is not None
    cnt_key = "telemetry_count" in profile and profile.get("telemetry_count") is not None

    if (has_key and profile.get("has_device_telemetry") is True) or (
        cnt_key and int(profile["telemetry_count"]) > 0
    ):
        state = "has_telemetry"
        insights.append(
            _make_insight(
                insight_id="INS_DEVICE_TELEMETRY_PRESENT",
                domain="telemetry",
                severity="info",
                values={"status": "has telemetry"},
                provenance="calculated",
                rule_source="config/a2_context_rules.json",
                code="HAS_DEVICE_TELEMETRY",
                verification_status="repo_sourced_not_independently_verified",
                force_calculated=True,
            )
        )
    elif (has_key and profile.get("has_device_telemetry") is False) or (
        cnt_key and int(profile["telemetry_count"]) == 0
    ):
        state = "no_telemetry"
        insights.append(
            _make_insight(
                insight_id="INS_NO_DEVICE_TELEMETRY",
                domain="telemetry",
                severity="info",
                values={
                    "status": "no telemetry",
                    "message": "no device telemetry for this patient",
                },
                provenance="calculated",
                rule_source="config/a2_context_rules.json",
                code="NO_DEVICE_TELEMETRY",
                verification_status="repo_sourced_not_independently_verified",
                force_calculated=True,
            )
        )
    else:
        state = "telemetry_status_not_provided"
        insights.append(
            _make_insight(
                insight_id="INS_TELEMETRY_STATUS_NOT_PROVIDED",
                domain="telemetry",
                severity="info",
                values={"status": "telemetry status not provided"},
                provenance="calculated",
                rule_source="config/a2_context_rules.json",
                code="TELEMETRY_STATUS_NOT_PROVIDED",
                verification_status="repo_sourced_not_independently_verified",
                force_calculated=True,
            )
        )
    return state


def _check_forecast_summary(
    forecast_summary: Mapping[str, Any],
    insights: list[dict[str, Any]],
) -> None:
    """Restate forecast method/status and flag out-of-scale numeric values."""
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
            verification_status="repo_sourced_not_independently_verified",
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
    checkpoint_labels = _build_checkpoint_labels(profile, ordered_rows, rules)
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
            checkpoint_labels=checkpoint_labels,
            source_status=source_status,
            patient_provenance=patient_provenance,
            rules=rules,
            insights=insights,
        )

    _check_discordance(measure_summaries, rules, insights)

    # Time since injury (never invent early/late windows while null)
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
                    verification_status="no_citation_in_repo",
                )
            )

    if forecast_summary is not None:
        _check_forecast_summary(forecast_summary, insights)

    telemetry_state = _check_telemetry(profile, insights)

    # Passthrough patient context only (unused in calculations)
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
        "telemetry_state": telemetry_state,
        "patient_context": patient_context,
        "checkpoints": checkpoint_labels,
        "measure_summaries": measure_summaries,
        "insights": insights,
        "limitations": list(rules["limitations"]),
    }
