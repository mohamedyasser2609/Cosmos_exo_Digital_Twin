"""SCI-only minimum clinically important difference comparisons.

MCID values are interpretive thresholds, not Bayesian priors or observation noise.
No patient values are changed or inferred here.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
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

_DAY1_FACTOR = 1.28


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
    mean_gain: Any,
    sd_gain: Any,
    *,
    source_dois: tuple[str, ...] = (),
    evidence_status: str = "unverified",
) -> PriorBand:
    """Return mean ± 1.28*sd only for explicitly supported prior evidence.

    MCID values are deliberately excluded. This function requires external
    prior mean/SD parameters and stable source identifiers supplied by the
    caller; it does not estimate or invent them.
    """
    clean_dois = tuple(
        doi.strip()
        for doi in source_dois
        if isinstance(doi, str) and doi.strip()
    )
    if evidence_status != "independently_supported" or not clean_dois:
        return PriorBand(
            status="unavailable",
            mean_gain=None,
            sd_gain=None,
            lower_80=None,
            upper_80=None,
            source_dois=clean_dois,
            limitation=(
                "A Day-1 80% prior band requires an independently supported "
                "prior mean and SD plus source DOI identifiers."
            ),
        )
    if not _finite(mean_gain) or not _finite(sd_gain):
        raise ValueError("prior mean_gain and sd_gain must be finite")
    mean = float(mean_gain)
    sd = float(sd_gain)
    if sd < 0:
        raise ValueError("prior sd_gain must be non-negative")

    return PriorBand(
        status="available",
        mean_gain=mean,
        sd_gain=sd,
        lower_80=mean - _DAY1_FACTOR * sd,
        upper_80=mean + _DAY1_FACTOR * sd,
        source_dois=clean_dois,
        limitation=(
            "This is a prior band only. It is not evidence of observation noise "
            "or empirical 80% predictive coverage."
        ),
    )


def day1_prior_band(
    mean_gain: Any,
    sd_gain: Any,
    *,
    source_dois: tuple[str, ...] = (),
    evidence_status: str = "unverified",
) -> PriorBand:
    """Compatibility alias for `build_day1_80_prior_band`."""
    return build_day1_80_prior_band(
        mean_gain,
        sd_gain,
        source_dois=source_dois,
        evidence_status=evidence_status,
    )
