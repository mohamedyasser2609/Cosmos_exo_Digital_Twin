"""Explicit, opt-in conversion of incoming measurements before record validation."""

from typing import Annotated

from pydantic import Field, StrictFloat, ValidationInfo, field_validator

from src.contracts.schemas import Contract, OUTCOME_UNITS, Provenance, Text


class Feature(Contract):
    protocol: Text
    field: Text
    aliases: tuple[str, ...]
    unit: Text
    accepted_units: tuple[str, ...]


# Match protocol first. Similar names and equal units alone do not imply equivalence.
_PROTOCOLS = {
    "10MWT": ("walk_10m_speed_ms", OUTCOME_UNITS["walk_10m_speed_ms"],
              ("speed_10m", "10mwt_speed", "ten_meter_walk_speed")),
    "gait_trial": ("walking_speed_ms", "m/s", ("gait_speed",)),
    "session_mean": ("mean_speed_ms", "m/s", ("session_mean_speed",)),
    "6MWT": ("walk_6m_dist_m", OUTCOME_UNITS["walk_6m_dist_m"], ("6mwt_distance",)),
    "TUG": ("tug_sec", OUTCOME_UNITS["tug_sec"], ("tug_time",)),
}
# Number of input units per canonical unit.
_DIVISORS = {
    "m/s": {"m/s": 1, "km/h": 3.6, "cm/s": 100},
    "m": {"m": 1, "cm": 100},
    "s": {"s": 1, "ms": 1000},
}


def _feature(protocol: str, field: str, unit: str, aliases: tuple[str, ...]) -> Feature:
    return Feature(protocol=protocol, field=field, aliases=aliases, unit=unit,
                   accepted_units=tuple(_DIVISORS[unit]))


FEATURES = {key: _feature(key, *spec) for key, spec in _PROTOCOLS.items()}
Value = Annotated[StrictFloat, Field(ge=0)]


class Measurement(Contract):
    """A single observation without patient identifiers. Null explicitly means missing."""

    source: Text
    provenance: Provenance
    protocol: Text
    feature: Text
    unit: Text
    value: Value | None

    @field_validator("protocol")
    @classmethod
    def known_protocol(cls, value: str) -> str:
        if value not in FEATURES:
            raise ValueError("Expected protocol from " + ", ".join(FEATURES))
        return value

    @field_validator("feature", "unit")
    @classmethod
    def matches_protocol(cls, value: str, info: ValidationInfo) -> str:
        spec = FEATURES.get(info.data.get("protocol"))
        if spec is None:  # Protocol already failed validation.
            return value
        if info.field_name == "feature":
            if value not in (spec.field, *spec.aliases):
                raise ValueError(f"Expected {spec.field} or a registered alias for {spec.protocol}")
        elif info.data.get("feature") == spec.field and value != spec.unit:
            # Existing SQLite names encode units. Never reinterpret a contradictory label.
            raise ValueError(f"{spec.field} requires {spec.unit}. Use a unit-neutral alias for conversion")
        elif value not in spec.accepted_units:
            raise ValueError("Allowed units for " + spec.field + " are " + ", ".join(spec.accepted_units))
        return value


class NormalizedMeasurement(Contract):
    original: Measurement
    feature: Text
    unit: Text
    value: Value | None


def normalize_measurement(record: Measurement) -> NormalizedMeasurement:
    spec = FEATURES[record.protocol]
    divisor = _DIVISORS[spec.unit][record.unit]
    return NormalizedMeasurement(
        original=record, feature=spec.field, unit=spec.unit,
        value=None if record.value is None else record.value / divisor,
    )
