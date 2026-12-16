"""Calculations for the isolated, research-only HANK WISCI-II evidence record."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real

HANK_WISCI_II_DOI = "10.1186/s12984-023-01158-z"
WELCH_T_CRITICAL_95 = 2.1199


@dataclass(frozen=True)
class WelchMeanChangeContrast:
    estimate: float
    standard_error: float
    degrees_of_freedom: float
    confidence_interval_95: tuple[float, float]


def calculate_welch_mean_change_contrast(
    *,
    intervention_mean: float,
    intervention_sd: float,
    intervention_n: int,
    control_mean: float,
    control_sd: float,
    control_n: int,
    t_critical_95: float,
) -> WelchMeanChangeContrast:
    """Calculate a contrast; caller supplies the t critical value for its df."""
    values = (
        intervention_mean,
        intervention_sd,
        control_mean,
        control_sd,
        t_critical_95,
    )
    if any(
        not isinstance(value, Real)
        or isinstance(value, bool)
        or not math.isfinite(float(value))
        for value in values
    ):
        raise ValueError("arm means and SDs must be finite numbers")
    if intervention_sd < 0 or control_sd < 0 or t_critical_95 <= 0:
        raise ValueError("arm SDs must be non-negative and t critical positive")
    if (
        not isinstance(intervention_n, int)
        or isinstance(intervention_n, bool)
        or intervention_n < 2
        or not isinstance(control_n, int)
        or isinstance(control_n, bool)
        or control_n < 2
    ):
        raise ValueError("each analyzed arm must contain at least two participants")

    intervention_variance_of_mean = intervention_sd**2 / intervention_n
    control_variance_of_mean = control_sd**2 / control_n
    variance_of_difference = (
        intervention_variance_of_mean + control_variance_of_mean
    )
    degrees_of_freedom_denominator = (
        intervention_variance_of_mean**2 / (intervention_n - 1)
        + control_variance_of_mean**2 / (control_n - 1)
    )
    if degrees_of_freedom_denominator <= 0:
        raise ValueError("at least one arm must have non-zero variance")
    degrees_of_freedom = variance_of_difference**2 / degrees_of_freedom_denominator
    standard_error = math.sqrt(variance_of_difference)
    estimate = intervention_mean - control_mean
    margin = t_critical_95 * standard_error
    return WelchMeanChangeContrast(
        estimate=estimate,
        standard_error=standard_error,
        degrees_of_freedom=degrees_of_freedom,
        confidence_interval_95=(estimate - margin, estimate + margin),
    )
