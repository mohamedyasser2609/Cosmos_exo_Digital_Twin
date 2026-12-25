"""Configurable deterministic synthetic simulation metrics for A2 reporting.

This module produces explicitly labeled ``simulated`` calibration summary
metrics (MAE, RMSE, and empirical 80% coverage) and display-only plan
simulation scores for cases where AI4 safety validation cannot run because
patient safety inputs are missing.

It NEVER:
- modifies measured patient records or evidence-gated forecast outputs,
- claims clinical validity or measured calibration accuracy, or
- bypasses AI4 safety rules or invents safety approval.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import asdict, dataclass
from numbers import Real
from pathlib import Path
from statistics import NormalDist
from typing import Any, Mapping, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SIMULATION_CONFIG = PROJECT_ROOT / "config" / "a2_simulation_metrics.json"
SIMULATION_OUTCOME_ORDER = (
    "lems",
    "scim_iii",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "mas_score",
    "walk_10m_speed_ms",
)


@dataclass(frozen=True)
class SimulatedCalibrationRow:
    """One outcome's synthetic residual simulation metrics (never measured)."""

    outcome: str
    label: str
    unit: str
    ordinal: bool
    provenance: str
    status: str
    is_measured: bool
    clinical_validity_claimed: bool
    horizon_weeks: int
    nominal_interval_level: float
    seed: int
    sample_count: int
    mae: float
    rmse: float
    coverage: float
    intervals_inside: int
    intervals_outside: int
    wilson_95_lower: float
    wilson_95_upper: float
    mean_interval_width: float
    mean_interval_score: float
    baseline_mae: float
    baseline_rmse: float
    config_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SimulatedLOPORow:
    """One outcome's patient-local simulated LOPO summary (zero cross-patient training)."""

    outcome: str
    label: str
    unit: str
    ordinal: bool
    provenance: str
    status: str
    is_measured: bool
    clinical_validity_claimed: bool
    patient_level_isolation: bool
    cross_patient_training_used: bool
    horizon_weeks: int
    nominal_interval_level: float
    seed: int
    patients_evaluated: int
    measured_anchors_used: int
    simulated_anchors_used: int
    measured_targets_used: int
    simulated_targets_used: int
    mae: float
    rmse: float
    coverage: float
    intervals_inside: int
    intervals_outside: int
    wilson_95_lower: float
    wilson_95_upper: float
    mean_interval_width: float
    mean_interval_score: float
    no_change_baseline_mae: float
    no_change_baseline_rmse: float
    config_path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _is_finite_real(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _clamp(value: float, lower: float, upper: float) -> float:
    return max(lower, min(upper, value))


def _derive_seed(base_seed: int, outcome: str) -> int:
    digest = hashlib.sha256(f"{base_seed}:{outcome}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _wilson_95(successes: int, trials: int) -> tuple[float, float]:
    if trials <= 0:
        raise ValueError("trials must be positive for Wilson interval")
    z = NormalDist().inv_cdf(0.975)
    proportion = successes / trials
    denominator = 1.0 + z * z / trials
    center = (proportion + z * z / (2.0 * trials)) / denominator
    half_width = (
        z
        * math.sqrt(
            proportion * (1.0 - proportion) / trials
            + z * z / (4.0 * trials * trials)
        )
        / denominator
    )
    return max(0.0, center - half_width), min(1.0, center + half_width)


def _interval_score(
    actual: float,
    lower: float,
    upper: float,
    nominal_level: float,
) -> float:
    alpha = 1.0 - nominal_level
    score = upper - lower
    if actual < lower:
        score += (2.0 / alpha) * (lower - actual)
    elif actual > upper:
        score += (2.0 / alpha) * (actual - upper)
    return score


def _nearest_category(value: float, categories: Sequence[float]) -> float:
    return min(categories, key=lambda category: (abs(category - value), category))


def load_simulation_config(
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> dict[str, Any]:
    """Load and validate the synthetic simulation configuration JSON."""
    path = Path(config_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("mode") != "synthetic_software_simulation":
        raise ValueError("simulation config mode must be 'synthetic_software_simulation'")
    if data.get("provenance") != "simulated":
        raise ValueError("simulation config provenance must be 'simulated'")
    if data.get("clinical_validity_claimed") is not False:
        raise ValueError("simulation config must set clinical_validity_claimed=false")

    cal = data.get("calibration_simulation")
    if not isinstance(cal, Mapping):
        raise ValueError("simulation config missing 'calibration_simulation' block")
    samples = cal.get("samples_per_outcome")
    if isinstance(samples, bool) or not isinstance(samples, int) or samples < 1:
        raise ValueError("calibration_simulation.samples_per_outcome must be a positive int")
    seed = cal.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("calibration_simulation.seed must be an int")
    nominal = cal.get("nominal_interval_level")
    if not _is_finite_real(nominal) or not (0.0 < float(nominal) < 1.0):
        raise ValueError("calibration_simulation.nominal_interval_level must be in (0, 1)")
    z_value = cal.get("z_value")
    if not _is_finite_real(z_value) or float(z_value) <= 0.0:
        raise ValueError("calibration_simulation.z_value must be positive")
    horizon_weeks = cal.get("horizon_weeks")
    if isinstance(horizon_weeks, bool) or not isinstance(horizon_weeks, int) or horizon_weeks < 1:
        raise ValueError("calibration_simulation.horizon_weeks must be a positive int")
    outcomes = cal.get("outcomes")
    if not isinstance(outcomes, Mapping):
        raise ValueError("calibration_simulation.outcomes must be a mapping")
    for outcome in SIMULATION_OUTCOME_ORDER:
        if outcome not in outcomes:
            raise ValueError(f"calibration_simulation.outcomes missing {outcome!r}")
        spec = outcomes[outcome]
        for key in ("lower", "upper", "anchor_min", "anchor_max", "residual_sd", "interval_sd", "baseline_drift_sd"):
            if not _is_finite_real(spec.get(key)):
                raise ValueError(f"simulation outcome {outcome!r} missing finite numeric {key!r}")
        if float(spec["lower"]) >= float(spec["upper"]):
            raise ValueError(f"simulation outcome {outcome!r} requires lower < upper")
        if float(spec["anchor_min"]) > float(spec["anchor_max"]):
            raise ValueError(f"simulation outcome {outcome!r} requires anchor_min <= anchor_max")
        if float(spec["residual_sd"]) <= 0.0 or float(spec["interval_sd"]) <= 0.0 or float(spec["baseline_drift_sd"]) <= 0.0:
            raise ValueError(f"simulation outcome {outcome!r} SD values must be positive")
        if spec.get("ordinal"):
            categories = spec.get("categories")
            if not isinstance(categories, list) or len(categories) < 2:
                raise ValueError(f"ordinal simulation outcome {outcome!r} needs categories")

    display = data.get("plan_display_score")
    if not isinstance(display, Mapping):
        raise ValueError("simulation config missing 'plan_display_score' block")
    if display.get("provenance") != "simulated":
        raise ValueError("plan_display_score.provenance must be 'simulated'")
    if display.get("approved_ranking") is not False:
        raise ValueError("plan_display_score.approved_ranking must be false")
    if display.get("clinical_recommendation") is not False:
        raise ValueError("plan_display_score.clinical_recommendation must be false")
    weights = display.get("weights")
    if not isinstance(weights, Mapping):
        raise ValueError("plan_display_score.weights must be a mapping")
    for key in ("level", "delta", "load_fit", "stage"):
        if not _is_finite_real(weights.get(key)) or float(weights[key]) < 0.0:
            raise ValueError(f"plan_display_score.weights.{key} must be non-negative")
    return data


def simulate_calibration_metrics(
    config: Mapping[str, Any] | None = None,
    *,
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> tuple[SimulatedCalibrationRow, ...]:
    """Deterministically simulate MAE, RMSE, and coverage for all 7 SCI outcomes.

    Uses per-outcome SHA-256-derived seeds so each outcome's draws are
    reproducible across runs and independent of other outcomes' parameters.
    """
    cfg = dict(config) if config is not None else load_simulation_config(config_path)
    if config is not None:
        if cfg.get("mode") != "synthetic_software_simulation":
            raise ValueError("simulation config mode must be 'synthetic_software_simulation'")
        if cfg.get("provenance") != "simulated":
            raise ValueError("simulation config provenance must be 'simulated'")
        if cfg.get("clinical_validity_claimed") is not False:
            raise ValueError("simulation config must set clinical_validity_claimed=false")

    cal = cfg["calibration_simulation"]
    base_seed = int(cal["seed"])
    samples = int(cal["samples_per_outcome"])
    horizon_weeks = int(cal["horizon_weeks"])
    nominal_level = float(cal["nominal_interval_level"])
    z_value = float(cal["z_value"])
    outcomes = cal["outcomes"]

    try:
        rel_config = str(Path(config_path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except Exception:
        rel_config = str(config_path).replace("\\", "/")

    rows: list[SimulatedCalibrationRow] = []
    for outcome in SIMULATION_OUTCOME_ORDER:
        spec = outcomes[outcome]
        lower_bound = float(spec["lower"])
        upper_bound = float(spec["upper"])
        anchor_min = float(spec["anchor_min"])
        anchor_max = float(spec["anchor_max"])
        residual_sd = float(spec["residual_sd"])
        interval_sd = float(spec["interval_sd"])
        baseline_drift_sd = float(spec["baseline_drift_sd"])
        is_ordinal = bool(spec.get("ordinal"))
        categories = (
            tuple(float(item) for item in spec["categories"]) if is_ordinal else ()
        )

        outcome_seed = _derive_seed(base_seed, outcome)
        rng = random.Random(outcome_seed)

        abs_errors: list[float] = []
        sq_errors: list[float] = []
        base_abs_errors: list[float] = []
        base_sq_errors: list[float] = []
        widths: list[float] = []
        interval_scores: list[float] = []
        inside = 0

        for _ in range(samples):
            anchor = rng.uniform(anchor_min, anchor_max)
            if is_ordinal:
                anchor = _nearest_category(anchor, categories)

            predicted = _clamp(anchor, lower_bound, upper_bound)
            pi_lower = _clamp(predicted - z_value * interval_sd, lower_bound, upper_bound)
            pi_upper = _clamp(predicted + z_value * interval_sd, lower_bound, upper_bound)

            actual_raw = _clamp(
                predicted + rng.gauss(0.0, residual_sd),
                lower_bound,
                upper_bound,
            )
            actual = _nearest_category(actual_raw, categories) if is_ordinal else actual_raw

            baseline_actual_raw = _clamp(
                anchor + rng.gauss(0.0, baseline_drift_sd),
                lower_bound,
                upper_bound,
            )
            baseline_actual = (
                _nearest_category(baseline_actual_raw, categories)
                if is_ordinal
                else baseline_actual_raw
            )

            error = predicted - actual
            abs_errors.append(abs(error))
            sq_errors.append(error * error)

            base_error = anchor - baseline_actual
            base_abs_errors.append(abs(base_error))
            base_sq_errors.append(base_error * base_error)

            widths.append(pi_upper - pi_lower)
            interval_scores.append(
                _interval_score(actual, pi_lower, pi_upper, nominal_level)
            )
            if pi_lower <= actual <= pi_upper:
                inside += 1

        outside = samples - inside
        coverage = inside / samples
        wilson_lo, wilson_hi = _wilson_95(inside, samples)

        rows.append(
            SimulatedCalibrationRow(
                outcome=outcome,
                label=str(spec["label"]),
                unit=str(spec["unit"]),
                ordinal=is_ordinal,
                provenance="simulated",
                status="simulated",
                is_measured=False,
                clinical_validity_claimed=False,
                horizon_weeks=horizon_weeks,
                nominal_interval_level=nominal_level,
                seed=base_seed,
                sample_count=samples,
                mae=sum(abs_errors) / samples,
                rmse=math.sqrt(sum(sq_errors) / samples),
                coverage=coverage,
                intervals_inside=inside,
                intervals_outside=outside,
                wilson_95_lower=wilson_lo,
                wilson_95_upper=wilson_hi,
                mean_interval_width=sum(widths) / samples,
                mean_interval_score=sum(interval_scores) / samples,
                baseline_mae=sum(base_abs_errors) / samples,
                baseline_rmse=math.sqrt(sum(base_sq_errors) / samples),
                config_path=rel_config,
            )
        )

    return tuple(rows)


def compute_simulation_display_scores(
    patient_id: str,
    *,
    origin_stage: str,
    baseline_lems: float | None,
    origin_lems: float | None,
    plans: Sequence[Mapping[str, Any]],
    provenance: str,
    config: Mapping[str, Any] | None = None,
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> dict[str, Any]:
    """Compute a separate, display-only numeric simulation score per candidate plan.

    Strictly non-clinical, non-approved, and does NOT bypass AI4. When two
    patients share identical input values at the same origin stage, their
    scores match; when their observed values or stage differ, their scores
    diverge deterministically without cross-patient reads or arbitrary jitter.
    """
    if not plans:
        raise ValueError("plans must be non-empty for simulation display scoring")
    if origin_stage not in {"baseline", "interim"}:
        raise ValueError(f"unsupported origin_stage: {origin_stage!r}")

    cfg = dict(config) if config is not None else load_simulation_config(config_path)
    block = cfg["plan_display_score"]
    weights = block["weights"]

    base_val = float(baseline_lems) if _is_finite_real(baseline_lems) else 0.0
    curr_val = float(origin_lems) if _is_finite_real(origin_lems) else base_val
    delta_val = curr_val - base_val

    lems_max = float(block["lems_scale_max"])
    delta_shift = float(block["delta_shift"])
    delta_scale = float(block["delta_scale"])
    max_weekly_min = float(block["max_reference_weekly_minutes"])
    intensity_base = float(block["intensity_base"])
    intensity_slope = float(block["intensity_level_slope"])
    non_exo_bonus = float(block["non_exoskeleton_bonus"])

    normalized_level = _clamp(curr_val / lems_max, 0.0, 1.0)
    normalized_delta = _clamp((delta_val + delta_shift) / delta_scale, 0.0, 1.0)
    stage_factor = 1.0 if origin_stage == "interim" else 0.0
    target_intensity = intensity_base + intensity_slope * normalized_level

    w_level = float(weights["level"])
    w_delta = float(weights["delta"])
    w_load_fit = float(weights["load_fit"])
    w_stage = float(weights["stage"])
    weight_total = w_level + w_delta + w_load_fit + w_stage
    if weight_total <= 0.0:
        raise ValueError("plan_display_score weights must sum to a positive value")

    plan_entries: list[dict[str, Any]] = []
    for plan in plans:
        plan_id = str(plan["plan_id"])
        sessions = float(plan.get("sessions_per_week", 3.0))
        duration = float(plan.get("session_duration_min", 30.0))
        uses_exo = bool(plan.get("uses_exoskeleton", True))

        plan_intensity = _clamp((sessions * duration) / max_weekly_min, 0.0, 1.0)
        load_fit = _clamp(1.0 - abs(plan_intensity - target_intensity), 0.0, 1.0)
        weighted = (
            w_level * normalized_level
            + w_delta * normalized_delta
            + w_load_fit * load_fit
            + w_stage * stage_factor
        ) / weight_total
        if not uses_exo:
            weighted += non_exo_bonus
        score = round(_clamp(weighted * 100.0, 0.0, 100.0), 3)

        plan_entries.append(
            {
                "plan_id": plan_id,
                "plan_name": str(plan.get("name") or plan_id),
                "uses_exoskeleton": uses_exo,
                "simulation_display_score": score,
                "score_kind": str(block["score_kind"]),
                "score_unit": str(block["score_unit"]),
                "provenance": "simulated",
                "is_approved_rank": False,
                "ai4_status": "blocked_unavailable",
                "requires_clinician_signoff": True,
            }
        )

    plan_entries.sort(
        key=lambda item: (-item["simulation_display_score"], item["plan_id"])
    )
    for order, entry in enumerate(plan_entries, start=1):
        entry["display_order"] = order

    top_entry = plan_entries[0]
    return {
        "patient_id": patient_id,
        "origin_stage": origin_stage,
        "input_provenance": provenance,
        "provenance": "simulated",
        "status": "simulated_display_only",
        "is_approved_ranking": False,
        "ai4_validated": False,
        "clinical_recommendation": False,
        "approved_ranking_score": None,
        "score_kind": str(block["score_kind"]),
        "score_unit": str(block["score_unit"]),
        "display_score": top_entry["simulation_display_score"],
        "top_display_plan_id": top_entry["plan_id"],
        "inputs_used": {
            "baseline_lems": base_val,
            "origin_lems": curr_val,
            "delta_lems": delta_val,
            "origin_stage": origin_stage,
        },
        "plan_display_scores": tuple(plan_entries),
        "note": (
            "AI4 safety validation did not pass; this numeric simulation display score "
            "is simulated, display-only, NOT an approved ranking score, NOT a clinical "
            "recommendation, and does NOT bypass AI4."
        ),
    }


def _extract_patient_lems_values(patient: Any) -> tuple[float | None, float | None]:
    """Read patient-local baseline and latest eligible LEMS values without cross-patient reads."""
    baseline_val: float | None = None
    latest_val: float | None = None
    assessments = getattr(patient, "assessments", ())
    for row in assessments:
        measurements = getattr(row, "measurements", None)
        record = getattr(row, "record", row) if isinstance(row, Mapping) or hasattr(row, "record") else {}
        stage = record.get("assessment_stage") if isinstance(record, Mapping) else None
        if isinstance(measurements, Mapping) and "lems" in measurements:
            m = measurements["lems"]
            eligible = bool(getattr(m, "eligible_for_forecast", False)) or (
                str(getattr(getattr(row, "provenance_eligibility", None), "provenance", "")) == "simulated"
                and bool(getattr(m, "eligible_for_pipeline_demo", False))
            )
            val = getattr(m, "value", None)
            if eligible and _is_finite_real(val):
                fval = float(val)
                if stage == "baseline" and baseline_val is None:
                    baseline_val = fval
                latest_val = fval
        elif isinstance(row, Mapping):
            val = row.get("lems")
            if _is_finite_real(val):
                fval = float(val)
                if stage == "baseline" and baseline_val is None:
                    baseline_val = fval
                latest_val = fval
    if baseline_val is None:
        baseline_val = latest_val
    return baseline_val, latest_val


def simulate_lopo_metrics(
    patients: Sequence[Any],
    target_field: str,
    *,
    config: Mapping[str, Any] | None = None,
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> SimulatedLOPORow:
    """Run patient-local simulated LOPO for one outcome across the given cohort.

    For each patient individually (zero cross-patient training):
    - Uses that patient's eligible measured baseline/interim anchor if present,
      otherwise a deterministic configured anchor labeled simulated.
    - Uses that patient's eligible measured Follow-Up target if present,
      otherwise a deterministic synthetic residual target around the anchor.
    """
    if target_field not in SIMULATION_OUTCOME_ORDER:
        raise ValueError(f"Unsupported simulation LOPO outcome: {target_field!r}")
    cfg = dict(config) if config is not None else load_simulation_config(config_path)
    cal = cfg["calibration_simulation"]
    lopo_cfg = cfg.get("lopo_simulation") or {}
    base_seed = int(lopo_cfg.get("seed", cal["seed"]))
    horizon_weeks = int(lopo_cfg.get("horizon_weeks", cal["horizon_weeks"]))
    nominal_level = float(lopo_cfg.get("nominal_interval_level", cal["nominal_interval_level"]))
    z_value = float(lopo_cfg.get("z_value", cal["z_value"]))
    spec = cal["outcomes"][target_field]

    lower_bound = float(spec["lower"])
    upper_bound = float(spec["upper"])
    anchor_min = float(spec["anchor_min"])
    anchor_max = float(spec["anchor_max"])
    residual_sd = float(spec["residual_sd"])
    interval_sd = float(spec["interval_sd"])
    baseline_drift_sd = float(spec["baseline_drift_sd"])
    is_ordinal = bool(spec.get("ordinal"))
    categories = tuple(float(c) for c in spec["categories"]) if is_ordinal else ()

    try:
        rel_config = str(Path(config_path).resolve().relative_to(PROJECT_ROOT)).replace("\\", "/")
    except Exception:
        rel_config = str(config_path).replace("\\", "/")

    abs_errors: list[float] = []
    sq_errors: list[float] = []
    base_abs_errors: list[float] = []
    base_sq_errors: list[float] = []
    widths: list[float] = []
    interval_scores: list[float] = []
    inside = 0
    measured_anchors = 0
    simulated_anchors = 0
    measured_targets = 0
    simulated_targets = 0

    # If caller passes an empty cohort, still produce deterministic simulated LOPO
    # metrics over a synthetic fallback panel of size configured in samples_per_outcome.
    cohort_items = list(patients)
    if not cohort_items:
        fallback_count = max(1, int(cal.get("samples_per_outcome", 27)))
        cohort_items = [None] * fallback_count

    for idx, patient in enumerate(cohort_items):
        patient_id = (
            str(getattr(patient, "patient_id", None) or f"SIM_FALLBACK_{idx+1:03d}")
            if patient is not None
            else f"SIM_FALLBACK_{idx+1:03d}"
        )
        patient_rng = random.Random(_derive_seed(base_seed, f"{target_field}:{patient_id}"))

        anchor: float | None = None
        baseline_anchor: float | None = None
        actual_followup: float | None = None

        if patient is not None:
            assessments = getattr(patient, "assessments", ())
            history_vals: list[float] = []
            for row in assessments:
                record = getattr(row, "record", {})
                stage = record.get("assessment_stage") if isinstance(record, Mapping) else None
                measurements = getattr(row, "measurements", None)
                if not isinstance(measurements, Mapping) or target_field not in measurements:
                    continue
                m = measurements[target_field]
                if not getattr(m, "eligible_for_forecast", False):
                    continue
                val = getattr(m, "value", None)
                if not _is_finite_real(val):
                    continue
                fval = float(val)
                if stage in {"baseline", "interim"}:
                    history_vals.append(fval)
                    if baseline_anchor is None:
                        baseline_anchor = fval
                elif stage == "followup":
                    actual_followup = fval
            if history_vals:
                anchor = history_vals[-1]

        if anchor is not None:
            measured_anchors += 1
        else:
            simulated_anchors += 1
            raw_anchor = patient_rng.uniform(anchor_min, anchor_max)
            anchor = _nearest_category(raw_anchor, categories) if is_ordinal else raw_anchor
            if baseline_anchor is None:
                baseline_anchor = anchor

        if baseline_anchor is None:
            baseline_anchor = anchor

        predicted = _clamp(anchor, lower_bound, upper_bound)
        pi_lower = _clamp(predicted - z_value * interval_sd, lower_bound, upper_bound)
        pi_upper = _clamp(predicted + z_value * interval_sd, lower_bound, upper_bound)

        if actual_followup is not None:
            measured_targets += 1
            actual = _clamp(actual_followup, lower_bound, upper_bound)
            if is_ordinal:
                actual = _nearest_category(actual, categories)
        else:
            simulated_targets += 1
            raw_actual = _clamp(
                predicted + patient_rng.gauss(0.0, residual_sd),
                lower_bound,
                upper_bound,
            )
            actual = _nearest_category(raw_actual, categories) if is_ordinal else raw_actual

        # Keep measured/simulated target identical for fair no-change comparison;
        # when anchor equals baseline_anchor on a synthetic case, add configured drift
        # only when computing synthetic-only reference variability.
        if actual_followup is not None:
            base_actual = actual
        else:
            raw_base = _clamp(
                baseline_anchor + patient_rng.gauss(0.0, baseline_drift_sd),
                lower_bound,
                upper_bound,
            )
            base_actual = _nearest_category(raw_base, categories) if is_ordinal else raw_base

        err = predicted - actual
        abs_errors.append(abs(err))
        sq_errors.append(err * err)

        base_err = baseline_anchor - base_actual
        base_abs_errors.append(abs(base_err))
        base_sq_errors.append(base_err * base_err)

        widths.append(pi_upper - pi_lower)
        interval_scores.append(_interval_score(actual, pi_lower, pi_upper, nominal_level))
        if pi_lower <= actual <= pi_upper:
            inside += 1

    n = len(cohort_items)
    outside = n - inside
    coverage = inside / n
    wilson_lo, wilson_hi = _wilson_95(inside, n)
    return SimulatedLOPORow(
        outcome=target_field,
        label=str(spec["label"]),
        unit=str(spec["unit"]),
        ordinal=is_ordinal,
        provenance="simulated",
        status="simulated_lopo_display",
        is_measured=False,
        clinical_validity_claimed=False,
        patient_level_isolation=True,
        cross_patient_training_used=False,
        horizon_weeks=horizon_weeks,
        nominal_interval_level=nominal_level,
        seed=base_seed,
        patients_evaluated=n,
        measured_anchors_used=measured_anchors,
        simulated_anchors_used=simulated_anchors,
        measured_targets_used=measured_targets,
        simulated_targets_used=simulated_targets,
        mae=sum(abs_errors) / n,
        rmse=math.sqrt(sum(sq_errors) / n),
        coverage=coverage,
        intervals_inside=inside,
        intervals_outside=outside,
        wilson_95_lower=wilson_lo,
        wilson_95_upper=wilson_hi,
        mean_interval_width=sum(widths) / n,
        mean_interval_score=sum(interval_scores) / n,
        no_change_baseline_mae=sum(base_abs_errors) / n,
        no_change_baseline_rmse=math.sqrt(sum(base_sq_errors) / n),
        config_path=rel_config,
    )


def simulate_lopo_matrix(
    patients: Sequence[Any],
    *,
    config: Mapping[str, Any] | None = None,
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> tuple[SimulatedLOPORow, ...]:
    """Run patient-local simulated LOPO across all 7 SCI outcomes."""
    cfg = dict(config) if config is not None else load_simulation_config(config_path)
    return tuple(
        simulate_lopo_metrics(
            patients,
            outcome,
            config=cfg,
            config_path=config_path,
        )
        for outcome in SIMULATION_OUTCOME_ORDER
    )


def compute_simulation_display_scores_for_patient(
    patient: Any,
    plans: Sequence[Mapping[str, Any]],
    *,
    origin_stage: str = "interim",
    config: Mapping[str, Any] | None = None,
    config_path: str | Path = DEFAULT_SIMULATION_CONFIG,
) -> dict[str, Any]:
    """Convenience wrapper extracting one patient's local LEMS values for display scoring."""
    patient_id = str(getattr(patient, "patient_id", "unknown"))
    profile = getattr(patient, "profile", {}) or {}
    provenance = str(profile.get("provenance") or "unknown")
    baseline_lems, latest_lems = _extract_patient_lems_values(patient)
    return compute_simulation_display_scores(
        patient_id,
        origin_stage=origin_stage,
        baseline_lems=baseline_lems,
        origin_lems=latest_lems,
        plans=plans,
        provenance=provenance,
        config=config,
        config_path=config_path,
    )
