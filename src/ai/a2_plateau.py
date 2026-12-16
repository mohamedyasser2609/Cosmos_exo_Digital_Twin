"""A2 adapter for AI4-owned plateau alerts."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from numbers import Real
from typing import Any, Callable, Mapping, Sequence


@dataclass(frozen=True)
class PlateauResult:
    patient_id: str
    target_field: str
    status: str
    reason: str | None
    ai4_alerts: tuple[dict[str, Any], ...]
    source: str
    clinician_review_required: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class A2PlateauAdapter:
    """Delegate supported plateau checks to AI4 without duplicating its rules."""

    def __init__(
        self,
        ai4_check_patient: Callable[..., list[dict[str, Any]]] | None = None,
    ) -> None:
        self._ai4_check_patient = ai4_check_patient

    def assess(
        self,
        patient_id: str,
        target_field: str,
        forecast_history: Sequence[Mapping[str, Any]],
    ) -> PlateauResult:
        if target_field != "walk_10m_speed_ms":
            return self._result(
                patient_id,
                target_field,
                "unsupported_outcome",
                "AI4 plateau logic is specific to higher-is-better walking progress.",
            )
        if self._ai4_check_patient is None:
            return self._result(
                patient_id,
                target_field,
                "unavailable",
                "AI4 safety/plateau checker is unavailable; no local substitute is used.",
            )
        if len(forecast_history) < 3:
            return self._result(
                patient_id,
                target_field,
                "insufficient_history",
                "AI4 requires at least three forecast-versus-actual observations.",
            )

        sanitized_history: list[dict[str, float]] = []
        for item in forecast_history:
            if (
                item.get("patient_id") != patient_id
                or item.get("target_field") != target_field
                or item.get("input_provenance") != "measured"
                or item.get("interval_type") != "posterior_predictive"
                or item.get("nominal_level") != 0.80
            ):
                return self._result(
                    patient_id,
                    target_field,
                    "invalid_history",
                    "History must contain same-patient measured outcomes and nominal 80% predictive intervals.",
                )
            actual = item.get("actual")
            lower = item.get("ci_lower_80")
            if (
                not isinstance(actual, Real)
                or isinstance(actual, bool)
                or not math.isfinite(float(actual))
                or float(actual) <= 0
                or not isinstance(lower, Real)
                or isinstance(lower, bool)
                or not math.isfinite(float(lower))
            ):
                return self._result(
                    patient_id,
                    target_field,
                    "invalid_history",
                    "Walking speed and interval lower bounds must be finite; zero speed is not interpreted.",
                )
            sanitized_history.append(
                {"actual": float(actual), "ci_lower_80": float(lower)}
            )

        alerts = self._ai4_check_patient(forecast_history=sanitized_history)
        plateau_alerts = tuple(
            dict(alert) for alert in alerts if alert.get("id") == "FLAG_PLATEAU"
        )
        return self._result(
            patient_id,
            target_field,
            "ai4_flag_present" if plateau_alerts else "no_ai4_flag",
            None,
            plateau_alerts,
        )

    @staticmethod
    def _result(
        patient_id: str,
        target_field: str,
        status: str,
        reason: str | None,
        alerts: tuple[dict[str, Any], ...] = (),
    ) -> PlateauResult:
        return PlateauResult(
            patient_id=patient_id,
            target_field=target_field,
            status=status,
            reason=reason,
            ai4_alerts=alerts,
            source="AI4",
            clinician_review_required=True,
        )
