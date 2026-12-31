# Crutch Exoskeleton Pre-Session Safety Screening

## Rule
Missing safety screening must never count as safe. Every required screening item has three clinician-entered states:
- `cleared`
- `contraindicated`
- `unknown` (default whenever missing or unset)

Screening states are entered by a clinician and are **never** derived from LEMS or other functional scores.

## Required Screening Items (`src/clinical/safety_rules.py:SCREENING_ITEMS`)
1. `bone_density_fracture` — Bone density and fracture history (`CONTRA_01`)
2. `cardiovascular_dvt` — Cardiovascular and DVT status (`CONTRA_02`)
3. `pressure_sores` — Pressure sores / skin integrity at cuff sites (`CONTRA_03`)
4. `range_of_motion` — Hip/knee/ankle range of motion (`CONTRA_04`)
5. `autonomic_dysreflexia` — Autonomic dysreflexia status (`CONTRA_05`)
6. `blood_pressure_drop_on_standing` — Blood pressure drop on standing (orthostatic)
7. `arm_shoulder_strength` — Arm and shoulder strength for crutch support
8. `shoulder_wrist_pain` — Shoulder or wrist pain
9. `trunk_standing_balance` — Trunk and standing balance
10. `fall_risk` — Fall risk

## Clearance Logic (`evaluate_clearance` & `check_patient`)
- Any `contraindicated` item (or active `CONTRA_01..05` / `FLAG_ACTUATOR_THERMAL_CURRENT`) blocks exoskeleton use (`CLINICAL HOLD · EXO BLOCKED`).
- Any `unknown` item emits `SCREENING_INCOMPLETE` (`blocks_exoskeleton=True`) with `"Screening incomplete, exo not cleared"` and the list of missing items.
- Existing precaution flags (`FLAG_SPASTICITY`, `FLAG_ASYMMETRY`, `FLAG_FATIGUE`, `FLAG_PLATEAU`, `FLAG_ACTUATOR_THERMAL_CURRENT`) remain active.
- Missing gait or telemetry inputs are reported explicitly as `"not recorded"`.
