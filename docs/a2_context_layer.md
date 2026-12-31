# AI 2 Stage 1 — Deterministic Clinical-Context Layer

## Purpose
`src/ai/a2_context.py` implements `analyze_patient_context(profile, assessments, source_status=None, forecast_summary=None) -> dict` as a deterministic, single-patient, read-only clinical-context layer for AI 2. It produces structured insights only (no free-text advice, no LLM calls, no randomness, and no network I/O).

## Reused Existing Components
- `src/clinical/mcid.py`: `SCI_MCID` and `compare_sci_mcid` (including `ambiguous_zero` handling for `10MWT` and `6MWT`).
- `src/ai/a2_analysis.py`: `OUTCOME_DIRECTIONS` and `OUTCOME_LABELS`.
- `src/ai/a2_preparation.py`: `MEASUREMENT_RULES` and `STAGE_ORDER`.
- `src/ai/a2_source_status.py`: `ExostimSourceStatusOverlay` (`non_completion`, `last_result_carry_forward`, `observed`).
- `src/ai/a2_data.py`: `PatientIsolationError`.

## Time Windows, Non-Completion, Discordance, & Telemetry
- **Time windows (never mixed):** Each measure reports `first_vs_last` (earliest real assessment vs latest real assessment) and, separately when both `interim` and `followup` are real assessments, `interim_vs_last`. Assessments with `source_last_result_carry_forward` are excluded as not real assessments.
- **Non-completion:** `source_non_completion` is never treated as a number. `non_completion` followed by a valid real measurement emits `BECAME_ABLE_TO_COMPLETE` (`"became able to complete"`, counted as improvement); `non_completion` at both checkpoints emits `STILL_UNABLE_TO_COMPLETE` (`"still unable to complete"`, not an improvement).
- **Threshold rounding:** Numeric changes are rounded to 6 decimal places before comparing against MCID thresholds so exact-threshold changes (such as `0.4 -> 0.5` vs `0.10 m/s`) meet the threshold without modifying `src/clinical/mcid.py`.
- **Discordance (per window):**
  - `WALKING_NOT_ASSESSABLE`: emitted when no walking test has data in that window.
  - `WALKING_MEASURES_DISAGREE`: emitted when walking measures (`walk_10m_speed_ms`, `walk_6m_dist_m`, `tug_sec`) in the same window point in opposite directions.
  - `STRENGTH_WALKING_DISCORDANT`: emitted when `lems` is `meaningful_improvement` AND no walking test improved in that same window.
  - `STRENGTH_MEETS_THRESHOLD_WALKING_BELOW_OR_UNTHRESHOLDED`: emitted as a `note` when `lems` is `meaningful_improvement` and walking measures improve only below their MCID threshold or without a threshold (such as `tug_sec` `improved_raw`).
- **Telemetry states (`provenance="calculated"`):** `has_telemetry`, `no_telemetry` (`"no device telemetry for this patient"`), or `telemetry_status_not_provided`.

## Thresholds & Direction Conventions
All insights carry `"verification_status"` (`"repo_sourced_not_independently_verified"` or `"no_citation_in_repo"`) and `"unverified": true` because none currently has an independently checked literature citation.

Note: `knowledge/clinical_assessments_manual.json` lists 10MWT MDC ~`0.13` m/s and SCI TUG MDC ~`10.8` s, which this code does not use (thresholds remain unchanged).

| Rule / Measure | Value | File & Line | Citation / Note in Source File | Verification Status | Unverified |
|---|---|---|---|---|---|
| `walk_10m_speed_ms` MCID | `0.10 m/s`, `higher_is_better` | `src/clinical/mcid.py:19-23` | `knowledge/clinical_assessments_manual.json` (`src/clinical/mcid.py:135`) | `repo_sourced_not_independently_verified` | `true` |
| `walk_6m_dist_m` MCID | `45.8 meters`, `higher_is_better` | `src/clinical/mcid.py:34-38` | `knowledge/clinical_assessments_manual.json` (`src/clinical/mcid.py:135`) | `repo_sourced_not_independently_verified` | `true` |
| `lems` MCID | `4.0 points`, `higher_is_better` | `src/clinical/mcid.py:44-48` | `knowledge/clinical_assessments_manual.json` (`src/clinical/mcid.py:135`) | `repo_sourced_not_independently_verified` | `true` |
| `OUTCOME_DIRECTIONS` (`tug_sec`, `mas_score`, `scim_iii`, `wisci_ii`) | `lower_is_better` (`tug_sec`, `mas_score`); `higher_is_better` (`scim_iii`, `wisci_ii`) | `src/ai/a2_analysis.py:45-53` | no citation in repo | `no_citation_in_repo` | `true` |
| Ceiling / floor proximity (`lems` 50, `wisci_ii` 20, `scim_iii` 100) | `0.10` (`10%` of scale max) | `config/a2_context_rules.json:21-29` | no citation in repo (`UNVERIFIED: 10% ceiling/floor proximity heuristic`) | `no_citation_in_repo` | `true` |
| History reliability (`min_observed_checkpoints`) | `3` observed checkpoints | `config/a2_context_rules.json:31-36` | no citation in repo (`UNVERIFIED: minimum 3-checkpoint heuristic`) | `no_citation_in_repo` | `true` |
| Walking disagreement & strength-walking discordance | `walk_10m_speed_ms`, `walk_6m_dist_m`, `tug_sec` vs `lems` | `config/a2_context_rules.json:38-44` | no citation in repo (`UNVERIFIED: walking-domain disagreement...`) | `no_citation_in_repo` | `true` |
| Time since injury windows (`early_window_days`, `late_window_days`) | `null`, `null` | `config/a2_context_rules.json:14-19` | `"UNVERIFIED: to be filled from a cited source"` | `no_citation_in_repo` | `true` |

## Limitations
Every output includes:
- Not validated against held-out observations.
- No treatment effect estimated.
- Safety filtering belongs to AI 4.
