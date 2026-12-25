"""Explicit, configurable prototype prediction outputs for academic demos.

These calculations never train across patients. All assumed parameters are
loaded from config/a2_prototype_assumptions.json and remain tagged as such.
"""
from __future__ import annotations

import json
import math
from statistics import NormalDist
from pathlib import Path
from typing import Any, Mapping, Sequence

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = ROOT / "config" / "a2_prototype_assumptions.json"
CONTINUOUS = ("lems", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "scim_iii")
LABELS = {"lems": "LEMS", "walk_10m_speed_ms": "10MWT", "walk_6m_dist_m": "6MWT", "tug_sec": "TUG", "scim_iii": "SCIM-III", "wisci_ii": "WISCI-II", "mas_score": "MAS"}
_NORMAL = NormalDist()


def _truncated_normal_summary(mu: float, sd: float, lower: float, upper: float, central: float = 0.8) -> tuple[float, float, float]:
    """Mean and equal-tail interval for a normal predictive law truncated to support."""
    if not (sd > 0 and lower < upper):
        raise ValueError("invalid truncated-normal parameters")
    a, b = (lower - mu) / sd, (upper - mu) / sd
    cdf_a, cdf_b = _NORMAL.cdf(a), _NORMAL.cdf(b)
    mass = cdf_b - cdf_a
    if mass < 1e-14:
        edge = min(max(mu, lower), upper)
        return edge, edge, edge
    def quantile(q: float) -> float:
        return min(max(mu + sd * _NORMAL.inv_cdf(cdf_a + q * mass), lower), upper)
    density_a = math.exp(-0.5 * a * a) / math.sqrt(2 * math.pi)
    density_b = math.exp(-0.5 * b * b) / math.sqrt(2 * math.pi)
    truncated_mean = mu + sd * (density_a - density_b) / mass
    tail = (1.0 - central) / 2.0
    return min(max(truncated_mean, lower), upper), quantile(tail), quantile(1.0 - tail)


def load_config(path: str | Path = DEFAULT_CONFIG) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("mode") != "academic_research_prototype":
        raise ValueError("prototype configuration mode must be explicit")
    return data


def day1_prior_bands(config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(config or load_config())
    block = cfg["day1_interval"]
    z = float(block["z_value"])
    result = {}
    for outcome, p in block["parameters"].items():
        mean, sd = float(p["mean_gain"]), float(p["sd_gain"])
        if sd <= 0 or not math.isfinite(sd + mean):
            raise ValueError(f"invalid prototype prior parameters for {outcome}")
        result[outcome] = {
            "status": "available_prototype_assumption",
            "outcome": outcome, "label": LABELS[outcome], "unit": p["unit"],
            "horizon": "Day-1 prior predictive gain",
            "predicted_mean": mean,
            "ci_lower_80": mean - z * sd,
            "ci_upper_80": mean + z * sd,
            "distribution": block["distribution"], "parameters": {"mean_gain": mean, "sd_gain": sd, "z_value": z},
            "provenance": "prototype_assumption", "parameter_provenance": "prototype_assumption", "assumptions": [p["rationale"]],
            "uncertainty": {"central_coverage": 0.8, "meaning": "equal-tail normal predictive interval for gain; not empirical coverage"},
            "validation_status": "mathematics_tested_not_clinically_validated",
            "limitations": ["Not a literature-derived parameter or clinical prediction."],
        }
    return result


def _last_patient_value(patient: Mapping[str, Any], outcome: str) -> tuple[float | None, str | None, int]:
    eligible = []
    for row in patient.get("assessments", ()):
        if row.get("provenance") not in {"measured", "simulated"}:
            continue
        value = row.get(outcome)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(float(value)):
            eligible.append(row)
    # Caller passes patient-local rows already ordered by stage/session.
    if eligible:
        row = eligible[-1]
        return float(row[outcome]), str(row.get("provenance")), len(eligible)
    return None, None, 0


def patient_continuous_forecasts(patient: Mapping[str, Any], config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(config or load_config())
    provenance = str(patient.get("provenance", "unknown"))
    if provenance not in {"measured", "simulated"}:
        raise ValueError("prototype forecast accepts only measured or simulated SCI patient scope")
    outputs = {}
    for outcome in CONTINUOUS:
        value, anchor_provenance, count = _last_patient_value(patient, outcome)
        p = cfg["forecast"]["parameters"][outcome]
        if value is None:
            # No historical value is invented: this explicit neutral anchor is an assumption.
            value = 0.0
            anchor_provenance = "prototype_assumption"
            anchor_kind = "configured_neutral_anchor_no_eligible_patient_value"
        else:
            anchor_kind = "last_eligible_patient_observation"
        z = float(cfg["forecast"]["z_value"])
        curve = []
        for weeks in (4, 8):
            x = math.log1p(weeks)
            mean = value + float(p["beta"]) * x
            sd = math.sqrt(float(p["observation_noise_sd"]) ** 2 + (x * float(p["beta_sd"])) ** 2)
            # Use a properly truncated predictive law to preserve score/physical bounds.
            bound = cfg["day1_interval"]["parameters"][outcome]
            pred_mean, lo, hi = _truncated_normal_summary(mean, sd, float(bound["lower"]), float(bound["upper"]))
            curve.append({"weeks_ahead": weeks, "predicted_mean": pred_mean,
                          "ci_lower_80": lo, "ci_upper_80": hi,
                          "interval_width": hi - lo,
                          "status": "available_prototype_assumption"})
        outputs[outcome] = {
            "status": "available_prototype_assumption", "outcome": outcome,
            "label": LABELS[outcome], "unit": p["unit"], "horizon": [4, 8],
            "model": cfg["forecast"]["formula"], "parameters": dict(p),
            "parameter_provenance": "prototype_assumption",
            "anchor": {"value": value, "kind": anchor_kind, "source_provenance": anchor_provenance,
                       "eligible_patient_observations": count},
            "forecasts": curve, "provenance": "simulated" if provenance == "simulated" else "prototype_assumption",
            "input_provenance": provenance, "assumptions": [cfg["forecast"]["rationale"]],
            "uncertainty": {"distribution": "normal predictive", "central_coverage": 0.8,
                            "formula": "sqrt(observation_noise_sd^2 + ln(1+t)^2 * beta_sd^2)"},
            "validation_status": "mathematics_tested_not_clinically_validated",
            "limitations": ["No calendar dates were inferred; horizon is weeks from an unspecified forecast origin.",
                            "Assumption-driven prototype projection; not clinically calibrated."],
        }
    return outputs


def patient_continuous_forecast_at(
    patient: Mapping[str, Any], outcome: str, weeks: int,
    config: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return one patient-local continuous prototype forecast at an explicit horizon."""
    if outcome not in CONTINUOUS or isinstance(weeks, bool) or not isinstance(weeks, int) or weeks < 1:
        raise ValueError("outcome must be continuous and weeks must be a positive integer")
    cfg = dict(config or load_config())
    provenance = str(patient.get("provenance", "unknown"))
    if provenance not in {"measured", "simulated"}:
        raise ValueError("prototype forecast accepts only measured or simulated SCI patient scope")
    value, anchor_provenance, count = _last_patient_value(patient, outcome)
    if value is None:
        value, anchor_provenance = 0.0, "prototype_assumption"
        anchor_kind = "configured_neutral_anchor_no_eligible_patient_value"
    else:
        anchor_kind = "last_eligible_patient_observation"
    p = cfg["forecast"]["parameters"][outcome]
    x = math.log1p(weeks)
    mu = value + float(p["beta"]) * x
    sd = math.sqrt(float(p["observation_noise_sd"]) ** 2 + (x * float(p["beta_sd"])) ** 2)
    support = cfg["day1_interval"]["parameters"][outcome]
    mean, lower, upper = _truncated_normal_summary(
        mu, sd, float(support["lower"]), float(support["upper"])
    )
    return {
        "status": "available_prototype_assumption", "outcome": outcome,
        "weeks_ahead": weeks, "predicted_mean": mean,
        "ci_lower_80": lower, "ci_upper_80": upper,
        "provenance": "simulated" if provenance == "simulated" else "prototype_assumption",
        "input_provenance": provenance, "parameter_provenance": "prototype_assumption",
        "anchor": {"value": value, "kind": anchor_kind,
                   "source_provenance": anchor_provenance,
                   "eligible_patient_observations": count},
        "parameters": dict(p), "assumptions": [cfg["forecast"]["rationale"]],
        "validation_status": "mathematics_tested_not_clinically_validated",
    }


def ordinal_transition_forecast(patient: Mapping[str, Any], outcome: str, config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    cfg = dict(config or load_config())
    block = cfg[outcome]
    cats = list(block["categories"])
    observed_rows = [
        row
        for row in patient.get("assessments", ())
        if isinstance(row.get(outcome), (int, float))
        and not isinstance(row.get(outcome), bool)
        and row[outcome] in cats
        and row.get("provenance") in {"measured", "simulated"}
    ]
    observed = [row[outcome] for row in observed_rows]
    anchor_row = observed_rows[-1] if observed_rows else None
    anchor = anchor_row[outcome] if anchor_row is not None else cats[0]
    anchor_source_provenance = (
        anchor_row["provenance"] if anchor_row is not None else "prototype_assumption"
    )
    anchor_kind = "last_eligible_patient_observation" if anchor_row is not None else f"configured_neutral_category_{cats[0]}_no_eligible_patient_value"
    a = block["weekly_transition_assumption"]
    matrix = []
    for i, cat in enumerate(cats):
        row = [0.0] * len(cats)
        row[i] += float(a["stay"])
        row[min(i + 1, len(cats) - 1)] += float(a["up_one"])
        row[max(i - 1, 0)] += float(a["down_one"])
        total = sum(row)
        matrix.append([x / total for x in row])
    outputs = {}
    for horizon in (4, 8):
        probs = [1.0 if c == anchor else 0.0 for c in cats]
        for _ in range(horizon):
            probs = [sum(probs[i] * matrix[i][j] for i in range(len(cats))) for j in range(len(cats))]
        total = sum(probs)
        probs = [max(0.0, x / total) for x in probs]
        outputs[str(horizon)] = {
            "weeks_ahead": horizon,
            "category_probabilities": [{"category": c, "probability": probs[i]} for i, c in enumerate(cats)],
            "expected_score": sum(c * probs[i] for i, c in enumerate(cats)),
            "most_likely_category": cats[max(range(len(cats)), key=lambda i: probs[i])],
        }
    return {"status": "available_prototype_assumption", "outcome": outcome, "label": LABELS[outcome],
            "unit": "ordinal_category", "valid_categories": cats, "horizon": [4, 8],
            "model": "first-order weekly Markov ordinal transition model", "transition_matrix": matrix,
            "parameters": dict(a), "parameter_provenance": "prototype_assumption",
            "anchor": {
                "value": anchor,
                "kind": anchor_kind,
                "source_provenance": anchor_source_provenance,
                "eligible_patient_observations": len(observed),
            },
            "forecasts": outputs, "provenance": "simulated" if patient.get("provenance") == "simulated" else "prototype_assumption",
            "input_provenance": patient.get("provenance"), "assumptions": [block["rationale"]],
            "uncertainty": {"distribution": "categorical probabilities", "weekly_transition_assumptions": dict(a)},
            "validation_status": "probability_math_tested_not_empirically_validated",
            "limitations": ["Transition probabilities are configurable assumptions, not estimated from this patient or literature."]}


def wisci_ordinal_forecast(patient: Mapping[str, Any], config: Mapping[str, Any] | None = None) -> dict[str, Any]:
    return ordinal_transition_forecast(patient, "wisci_ii", config)
