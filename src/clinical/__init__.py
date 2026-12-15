"""Clinical safety rules and evidence-backed physiotherapy diagnosis-support package."""

from __future__ import annotations

from typing import Any

__all__ = [
    "analyze_clinical_patterns",
    "check_patient",
    "diagnose_patient_from_db",
    "filter_safe_plans",
    "is_lesion_at_or_above_t6",
]


def __getattr__(name: str) -> Any:
    if name in ("check_patient", "filter_safe_plans", "is_lesion_at_or_above_t6"):
        from src.clinical import safety_rules

        return getattr(safety_rules, name)
    if name in ("analyze_clinical_patterns", "diagnose_patient_from_db"):
        from src.clinical import diagnosis_support

        return getattr(diagnosis_support, name)
    raise AttributeError(f"module 'src.clinical' has no attribute {name!r}")
