# AI 2 Stage 1 — Deterministic Clinical-Context Layer

## Purpose
`src/ai/a2_context.py` implements `analyze_patient_context(profile, assessments, source_status=None, forecast_summary=None) -> dict` as a deterministic, single-patient, read-only clinical-context layer for AI 2. It produces structured insights only (no free-text advice, no LLM calls, no randomness, and no network I/O).

## Reused Existing Components
- `src/clinical/mcid.py`: `SCI_MCID` and `compare_sci_mcid` (including `ambiguous_zero` handling for `10MWT` and `6MWT`).
- `src/ai/a2_analysis.py`: `OUTCOME_DIRECTIONS` and `OUTCOME_LABELS`.
- `src/ai/a2_preparation.py`: `MEASUREMENT_RULES` and `STAGE_ORDER`.
- `src/ai/a2_source_status.py`: `ExostimSourceStatusOverlay` (`non_completion`, `last_result_carry_forward`, `observed`).
- `src/ai/a2_data.py`: `PatientIsolationError`.

## Configuration (`config/a2_context_rules.json`)
- **Checkpoints:** `baseline`, `interim after the stimulation phase`, `follow-up 1 to 3 days after session 40`.
- **Time since injury:** `early_window_days` and `late_window_days` are `null` (`"UNVERIFIED: to be filled from a cited source"`). While `null`, only `"time since injury recorded"` is emitted.
- **Unverified heuristics:** Any insight resting on an unverified threshold (`CEILING_PROXIMITY`, `FLOOR_PROXIMITY`, `SHORT_HISTORY`, `DISCORDANT_DOMAINS`) is tagged with `provenance="calculated"` and `"unverified": true`.

## Limitations
Every output includes:
- Not validated against held-out observations.
- No treatment effect estimated.
- Safety filtering belongs to AI 4.
