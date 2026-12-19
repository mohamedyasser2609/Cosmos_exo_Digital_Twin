"""Disabled compatibility surface for the retired cross-patient fold model.

A2's strict isolation rule forbids fitting any patient's prediction from other
patients' records. Patient-local posterior updates live in ``a2_forecaster``.
"""

from __future__ import annotations


def predict_from_exostim_training_fold(*_args, **_kwargs):
    """Reject legacy LOPO training calls instead of reading a training cohort."""
    raise RuntimeError(
        "Cross-patient EXOSTIM fold training is disabled; use the patient-local forecaster."
    )
