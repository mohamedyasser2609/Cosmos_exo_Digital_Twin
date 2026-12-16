# A2 SCI-Only Scope

A2 is restricted to measured spinal cord injury (SCI) records.

## Supported execution

A2 forecasting, calibration, outcome trajectories, plateau detection, and
therapy-plan ranking require a patient profile with:

- `condition = "sci"`
- `provenance = "measured"`

Stroke profiles, healthy controls, and synthetic patients are not clinical
A2 inputs.

## Calibration

Calibration uses the existing patient-level Leave-One-Patient-Out evaluator
and the seven documented SCI outcomes:

- LEMS
- SCIM-III
- 6MWT
- TUG
- WISCI-II
- MAS
- 10MWT

Only measured SCI records contribute to coverage, interval score, width,
error, or baseline metrics. Simulated SCI records remain available only for
software and synthetic scenario tests.

## Limits

A2 does not infer elapsed time from visit labels and does not support
calendar-based forecasting from the recovered EXOSTIM data. Zero 10MWT values
remain ambiguous and are not interpreted as a genuine measured speed.

This SCI-only scope does not modify shared Stroke datasets or unrelated AI
components. It is not a claim of clinical validation.
