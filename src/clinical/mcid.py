"""SCI-only minimum clinically important difference comparisons.

MCID values are interpretive thresholds, not Bayesian priors or observation noise.
No patient values are changed or inferred here.
"""

from __future__ import annotations

import math
import json
from dataclasses import asdict, dataclass
from numbers import Real
from pathlib import Path
from typing import Any


SCI_MCID = {
    "walk_10m_speed_ms": {
        "threshold": 0.10,
        "unit": "m/s",
        "direction": "higher_is_better",
    },
    "walk_10m": {
        "threshold": 0.10,
        "unit": "m/s",
        "direction": "higher_is_better",
    },
    "10MWT": {
        "threshold": 0.10,
        "unit": "m/s",
        "direction": "higher_is_better",
    },
    "walk_6m_dist_m": {
        "threshold": 45.8,
        "unit": "meters",
        "direction": "higher_is_better",
    },
    "6MWT": {
        "threshold": 45.8,
        "unit": "meters",
        "direction": "higher_is_better",
    },
    "lems": {
        "threshold": 4.0,
        "unit": "points",
        "direction": "higher_is_better",
    },
    "LEMS": {
        "threshold": 4.0,
        "unit": "points",
        "direction": "higher_is_better",
    },
}

_OUTCOME_ALIASES = {
    "walk_10m_speed_ms": "10MWT",
    "walk_10m": "10MWT",
    "10MWT": "10MWT",
    "walk_6m_dist_m": "6MWT",
    "6MWT": "6MWT",
    "lems": "LEMS",
    "LEMS": "LEMS",
}

_DAY1_FACTOR = 1.2815515655446004
_EVIDENCE_REGISTRY = (
    Path(__file__).resolve().parents[2] / "docs" / "evidence_registry.json"
)


def _finite(value: Any) -> bool:
    return (
        isinstance(value, Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


@dataclass(frozen=True)
class MCIDResult:
    patient_id: str
    outcome: str
    before: float
    after: float
    delta: float
    threshold: float
    unit: str
    direction: str
    status: str
    meaningful_change: bool
    provenance: tuple[str, ...]
    limitation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PriorBand:
    status: str
    mean_gain: float | None
    sd_gain: float | None
    lower_80: float | None
    upper_80: float | None
    source_dois: tuple[str, ...]
    limitation: str
    outcome: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def convert_10mwt_seconds_to_speed(
    timed_seconds: Any,
) -> float:
    """Convert a positive 10-meter timed result to m/s."""
    if not _finite(timed_seconds) or float(timed_seconds) <= 0:
        raise ValueError(
            "10MWT timed seconds must be finite and greater than zero"
        )
    return 10.0 / float(timed_seconds)


def compare_sci_mcid(
    outcome: str,
    before: Any,
    after: Any,
    *,
    patient_id: str = "unknown",
    unit: str | None = None,
    provenance: tuple[str, ...] = (
        "knowledge/clinical_assessments_manual.json",
    ),
) -> MCIDResult:
    """Compare two measured SCI visits against the documented SCI MCID."""
    if outcome not in SCI_MCID:
        raise ValueError(f"Unsupported SCI outcome: {outcome}")
    if not isinstance(patient_id, str) or not patient_id.strip():
        raise ValueError("patient_id must be a non-empty string")
    if not _finite(before) or not _finite(after):
        raise ValueError("before and after measurements must be finite")

    canonical_outcome = _OUTCOME_ALIASES[outcome]
    rule = SCI_MCID[outcome]
    expected_unit = rule["unit"]
    if unit is not None and unit != expected_unit:
        raise ValueError(
            f"{canonical_outcome} requires unit {expected_unit}; "
            f"received unit {unit}"
        )
    if outcome in {"walk_10m_speed_ms", "walk_10m", "10MWT"}:
        before_speed = float(before)
        after_speed = float(after)
        if before_speed < 0 or after_speed < 0:
            raise ValueError("10MWT speed values cannot be negative")
        if before_speed == 0 or after_speed == 0:
            return MCIDResult(
                patient_id=patient_id,
                outcome=canonical_outcome,
                before=before_speed,
                after=after_speed,
                delta=after_speed - before_speed,
                threshold=float(rule["threshold"]),
                unit=expected_unit,
                direction=str(rule["direction"]),
                status="ambiguous_zero",
                meaningful_change=False,
                provenance=tuple(provenance),
                limitation=(
                    "A zero 10MWT value has unresolved clinical meaning and "
                    "is not interpreted as a genuine speed or missing result."
                ),
            )
    elif outcome in {"walk_6m_dist_m", "6MWT"}:
        if float(before) < 0 or float(after) < 0:
            raise ValueError("6MWT distance values cannot be negative")
        if float(before) == 0 or float(after) == 0:
            return MCIDResult(
                patient_id=patient_id,
                outcome=canonical_outcome,
                before=float(before),
                after=float(after),
                delta=float(after) - float(before),
                threshold=float(rule["threshold"]),
                unit=expected_unit,
                direction=str(rule["direction"]),
                status="ambiguous_zero",
                meaningful_change=False,
                provenance=tuple(provenance),
                limitation=(
                    "A zero 6MWT distance may indicate non-completion; source or "
                    "clinician confirmation is required before MCID interpretation."
                ),
            )
        before_speed = float(before)
        after_speed = float(after)
    else:
        before_speed = float(before)
        after_speed = float(after)

    delta = after_speed - before_speed
    threshold = float(rule["threshold"])
    if delta == 0:
        status = "no_change"
        meaningful_change = False
        limitation = "Exact no change is not, by itself, a clinical plateau."
    elif abs(delta) < threshold:
        status = "not_meaningful"
        meaningful_change = False
        limitation = "Absolute delta is smaller than the SCI MCID threshold."
    elif delta > 0:
        status = "meaningful_improvement"
        meaningful_change = True
        limitation = ""
    else:
        status = "meaningful_deterioration"
        meaningful_change = True
        limitation = ""

    return MCIDResult(
        patient_id=patient_id,
        outcome=canonical_outcome,
        before=before_speed,
        after=after_speed,
        delta=delta,
        threshold=threshold,
        unit=expected_unit,
        direction=str(rule["direction"]),
        status=status,
        meaningful_change=meaningful_change,
        provenance=tuple(provenance),
        limitation=limitation,
    )


def compare_sci_delta(
    outcome: str,
    before: Any,
    after: Any,
    *,
    patient_id: str = "unknown",
    unit: str | None = None,
) -> MCIDResult:
    """Compatibility alias for concise caller code."""
    return compare_sci_mcid(
        outcome,
        before,
        after,
        patient_id=patient_id,
        unit=unit,
    )


def build_day1_80_prior_band(
    mean_gain: Any = None,
    sd_gain: Any = None,
    *,
    source_dois: tuple[str, ...] = (),
    evidence_status: str = "unverified",
    outcome: str | None = None,
    evidence_record_id: str | None = None,
) -> PriorBand:
    """Return a registry-validated aggregate 80% interval, when eligible.

    Caller-provided numbers, DOI strings, and evidence labels are never proof of
    evidence. Parameters must be looked up by record ID in the evidence
    registry, and that record must explicitly be independent and eligible.
    """
    clean_dois: tuple[str, ...] = ()
    if not evidence_record_id:
        return PriorBand(
            status="unavailable",
            mean_gain=None,
            sd_gain=None,
            lower_80=None,
            upper_80=None,
            source_dois=clean_dois,
            limitation=(
                "No registry record was provided. Caller supplied parameters, "
                "DOIs, and evidence_status cannot establish evidence eligibility."
            ),
            outcome=outcome,
        )
    try:
        registry = json.loads(_EVIDENCE_REGISTRY.read_text(encoding="utf-8"))
        record = next(
            row for row in registry.get("numeric_evidence_records", [])
            if row.get("record_id") == evidence_record_id
        )
    except (OSError, ValueError, StopIteration):
        record = None
    if record is None:
        return PriorBand(
            status="unavailable", mean_gain=None, sd_gain=None,
            lower_80=None, upper_80=None, source_dois=(),
            limitation="Evidence record is absent from the registry.", outcome=outcome,
        )
    expected_outcome = str(outcome or "").lower()
    clean_dois = (str(record.get("source_doi")),) if record.get("source_doi") else ()
    if (
        not record.get("forecast_prior_eligible")
        or not record.get("independent_of_evaluation")
        or record.get("ordinal")
        or str(record.get("outcome", "")).lower() != expected_outcome
        or record.get("provenance") not in {"published_aggregate", "independently_reviewed"}
    ):
        return PriorBand(
            status="unavailable", mean_gain=None, sd_gain=None,
            lower_80=None, upper_80=None, source_dois=clean_dois,
            limitation=(
                "Registry record is not an independent, non-ordinal, eligible "
                "published aggregate for this outcome."
            ), outcome=outcome,
        )
    mean_gain = record.get("mean_change")
    sd_gain = record.get("sd_change")
    continuous_outcomes = {
        "walk_10m_speed_ms", "walk_10m", "10MWT", "walk_6m_dist_m", "6MWT",
        "lems", "LEMS", "scim_iii", "tug_sec",
    }
    if outcome not in continuous_outcomes:
        return PriorBand(
            status="unavailable", mean_gain=None, sd_gain=None,
            lower_80=None, upper_80=None, source_dois=clean_dois,
            limitation=(
                "A Day-1 Gaussian prior band requires an explicitly identified "
                "continuous outcome; ordinal outcomes such as WISCI-II are unsupported."
            ),
            outcome=outcome,
        )
    if not _finite(mean_gain) or not _finite(sd_gain):
        raise ValueError("prior mean_gain and sd_gain must be finite")
    mean = float(mean_gain)
    sd = float(sd_gain)
    if sd <= 0:
        raise ValueError("prior sd_gain must be positive")

    return PriorBand(
        status="available",
        mean_gain=mean,
        sd_gain=sd,
        lower_80=mean - _DAY1_FACTOR * sd,
        upper_80=mean + _DAY1_FACTOR * sd,
        source_dois=clean_dois,
        outcome=outcome,
        limitation=(
            "Normal aggregate change interval (mean ± 1.28155 SD), not an "
            "individual predictive interval or empirical coverage estimate."
        ),
    )


def day1_prior_band(
    mean_gain: Any,
    sd_gain: Any,
    *,
    source_dois: tuple[str, ...] = (),
    evidence_status: str = "unverified",
    outcome: str | None = None,
    evidence_record_id: str | None = None,
) -> PriorBand:
    """Compatibility alias for `build_day1_80_prior_band`."""
    return build_day1_80_prior_band(
        mean_gain,
        sd_gain,
        source_dois=source_dois,
        evidence_status=evidence_status,
        outcome=outcome,
        evidence_record_id=evidence_record_id,
    )


def build_day1_80_prior_band_with_fallback(
    outcome: str,
    *,
    evidence_record_id: str | None = None,
) -> dict[str, Any]:
    """Return registry-validated Day-1 80% band, or labeled simulated fallback.

    Never bypasses evidence gating: the strict ``build_day1_80_prior_band``
    result is preserved, and when unavailable for a continuous SCI outcome a
    deterministic configurable assumption band from
    ``config/a2_prototype_assumptions.json`` is returned explicitly labeled
    ``simulated`` / ``prototype_assumption``.
    """
    canonical_map = {
        "walk_10m_speed_ms": "walk_10m_speed_ms",
        "walk_10m": "walk_10m_speed_ms",
        "10MWT": "walk_10m_speed_ms",
        "walk_6m_dist_m": "walk_6m_dist_m",
        "6MWT": "walk_6m_dist_m",
        "lems": "lems",
        "LEMS": "lems",
        "scim_iii": "scim_iii",
        "SCIM-III": "scim_iii",
        "tug_sec": "tug_sec",
        "TUG": "tug_sec",
    }
    key = canonical_map.get(outcome)
    if key is None:
        raise ValueError(
            f"Day-1 continuous prior band fallback supports only continuous SCI outcomes, got {outcome!r}"
        )
    strict = build_day1_80_prior_band(
        outcome=key,
        evidence_record_id=evidence_record_id,
    )
    if strict.status == "available":
        return {
            **strict.to_dict(),
            "outcome": key,
            "provenance": "published_aggregate",
            "is_measured": True,
            "is_simulated": False,
            "clinical_validity_claimed": False,
        }
    from src.ai.prototype_predictions import day1_prior_bands

    band = day1_prior_bands()[key]
    params = band["parameters"]
    return {
        "status": "available_simulated_fallback",
        "evidence_gate_status": strict.status,
        "evidence_gate_limitation": strict.limitation,
        "outcome": key,
        "label": band["label"],
        "unit": band["unit"],
        "mean_gain": float(params["mean_gain"]),
        "sd_gain": float(params["sd_gain"]),
        "lower_80": float(band["ci_lower_80"]),
        "upper_80": float(band["ci_upper_80"]),
        "source_dois": (),
        "provenance": "simulated",
        "parameter_provenance": "prototype_assumption",
        "is_measured": False,
        "is_simulated": True,
        "clinical_validity_claimed": False,
        "limitation": (
            "Simulated prototype assumption band (not registry-validated clinical evidence)."
        ),
    }
