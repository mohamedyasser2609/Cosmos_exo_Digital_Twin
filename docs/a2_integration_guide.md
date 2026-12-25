# A2 Integration Guide (SCI-Only)

This guide documents the public A2 interfaces (`M2-1` through `M2-6`), their JSON-serializable input/output schemas, AI4 safety integration, AI5 clinical-reporting compatibility, and remaining external dependencies.

## 1. Database & Provenance Defaults

- **Runtime dependency:** Install the AI4 safety-rule YAML parser with
  `python -m pip install -r requirements-a2.txt`.
- **Default database:** `src.ai.a2_data.DEFAULT_DB_PATH` automatically resolves to `external_data/github_snapshot/data/exo_digital_twin.db` (read-only URI `?mode=ro` + `PRAGMA query_only = ON`) when root `data/exo_digital_twin.db` is absent or 0 bytes.
- **SCI-only scope:** All A2 modules operate strictly on `condition = "sci"` via `v_sci_patients`, `v_sci_assessments`, and `v_sci_sessions`. Stroke records are never read or pooled.
- **Source-status overlay:** `A2Service` and `PatientIsolatedForecaster` attach `ExostimSourceStatusOverlay` by default when `PUBLIC DATASET EXOSTIM_clean.xlsx` is present, preserving `non_completion`, `last_result_carry_forward`, and `source_mapping_mismatch` exclusions without modifying SQLite.

## 2. Public Interfaces & Contracts (M2-1 through M2-6)

| Module | Entry Point(s) | Key Outputs / Schema | Current Status |
|---|---|---|---|
| **M2-1** (`src.ai.build_priors`) | `build_clean_priors()`, `write_clean_priors()`, `load_clean_priors()`, `load_active_reviewed_evidence()`, `lookup_keyed_prior(...)` | `knowledge/priors_clean.json` (`active_prior_count=0`, `70` `(sci, ais_grade, outcome, plan_id)` slots with `status="unavailable"`, independent HANK WISCI-II contrast, `descriptive_only` EXOSTIM AIS-by-arm summary) | Evidence-gated |
| **M2-2** (`src.clinical.mcid`) | `compare_sci_mcid(outcome, before, after, patient_id=...)`, `convert_10mwt_seconds_to_speed(...)`, `build_day1_80_prior_band(...)` | `MCIDResult.to_dict()` (`status`, `meaningful_change`, `delta`, `threshold`, `provenance`, `limitation`) & `PriorBand.to_dict()` (`status="unavailable"` without independent parameters) | Evidence-gated |
| **M2-3** (`src.ai.forecaster`, `src.ai.a2_service`) | `PatientIsolatedForecaster.forecast_next_visit(...)`, `forecast_calendar_weeks(...)`, `fit_single_patient_log_time(...)`, `A2Service.forecast(...)`, `A2Service.outcome_trajectory(...)` | `ForecastResult.to_dict()` (`status`, `reason_code`, `point_estimate`, `prediction_interval={lower, upper, nominal_level: 0.80, calibration_status}`, `evidence_refs`, `limitations`); `LogTimeForecastResult.to_dict()` | Next-visit fold research-only; calendar 4–8w blocked; log-time `simulated_demo` only |
| **M2-4** (`src.ai.plan_ranker`, `src.ai.a2_service`) | `load_sci_fitt_catalog()`, `SciPlanRanker.rank(safety_context, ...)`, `A2Service.get_sci_fitt_catalog()`, `A2Service.rank_sci_plans(...)` | `SciPlanRankingResult.to_dict()` (`safety_status`, `ranking_status`, `safety_alerts`, `allowed_plans`, `blocked_plans`, `ranked_plans`, `plan_advisories`, `clinical_recommendation=False`, `clinician_signoff_required=True`) | AI4 filters first; complete contexts can be numerically ranked by the labeled sessions/week burden proxy; missing safety inputs still fail closed |
| **M2-5** (`scripts.prove_same_injury_divergence`) | `evaluate_proof(...)`, CLI `scripts\prove_same_injury_divergence.py` | `docs/same_injury_proof.md`, `docs/same_injury_divergence.svg` (measured S01/S03 and deterministic simulated twins; numeric assumption-based forecast means and 80% bounds) | Prototype assumptions are separate from evidence-gated forecasts; measured and twin plan comparisons remain blocked without patient-specific gait/telemetry |
| **M2-6** (`scripts.evaluate_forecaster`, `src.ai.a2_evaluation`) | `evaluate_leave_one_patient_out(...)`, `evaluate_calibration_matrix(...)`, `A2Service.evaluate_calibration()` | `EvaluationResult.to_dict()`, `docs/forecaster_calibration.md` (evidence-gated calibration metrics remain `not_estimable`; separate numeric prototype forecasts cover all seven outcomes) | Exploratory, not clinical validation; assumptions do not create fabricated accuracy metrics |

## 3. Integrating with AI4 (Safety Rules & Plateau)

1. **Plan Filtering (`SciPlanRanker` / `A2Service.rank_sci_plans`):**
   - Callers must supply a complete `SafetyContext` (`patient_id`, `profile`, `latest_assessment`, `gait_metrics` with asymmetry/fatigue/plateau keys, and `telemetry` list/dict with `motor_temp_c`, `motor_current_a`, `error_code`, `provenance="measured"`, `complete=True`).
   - Missing or non-measured inputs fail closed (`safety_status="unavailable"`, `ranking_status="blocked"`, all plans in `blocked_plans`).
   - When complete, A2 executes `src.clinical.safety_rules.check_patient(...)` and `filter_safe_plans(...)` **first**. Blocking alerts (`CONTRA_01..05`, `FLAG_ACTUATOR_THERMAL_CURRENT`) move exoskeleton plans (`SCI_PLAN_01..04`) to `blocked_plans` while keeping `SCI_PLAN_05` in `allowed_plans`. Precaution alerts (`FLAG_FATIGUE`, `FLAG_SPASTICITY`, etc.) populate `safety_alerts` and `plan_advisories`.
2. **Plateau Assessment (`A2Service.assess_plateau`):**
   - Pass at least 3 measured `walk_10m_speed_ms` forecast-vs-actual records (`patient_id`, `target_field="walk_10m_speed_ms"`, `input_provenance="measured"`, `interval_type="posterior_predictive"`, `nominal_level=0.80`, `actual > 0`, `ci_lower_80`).
   - Delegates directly to AI4 `check_patient(forecast_history=...)` and returns `source="AI4"`, `clinician_review_required=True`.

## 4. Integrating with AI5 (Clinical Report Copilot & Schema Persistence)

- **Read-only A2 outputs:** A2 never writes to `model_predictions` or `doctor_reports`; AI5 / API callers persist validated outputs if required.
- **Mapping to `schema/schema.sql`:**
  - `model_predictions`: map `patient_id`, `model_version` -> `model_name`, `target_field` -> `target_metric`, `horizon_weeks`, `point_estimate` -> `predicted_mean`, `prediction_interval["lower"]` -> `ci_lower_80`, `prediction_interval["upper"]` -> `ci_upper_80`, `evidence_refs`, `provenance="calculated"`. Only persist predictions when `status == "available_research_only"`.
  - `doctor_reports`: preserve `clinician_status="pending_review"`, surface `limitations`, `reason_code` / `reason` whenever `status` is `unavailable` or `blocked`, and never present `clinical_recommendation=False` outputs as autonomous clinical orders.
- **Citation discipline:** AI5 must cite only DOIs/references present in `evidence_refs`, `priors_clean.json` (`independent_evidence_registry`), `fitt_plans_sci.json`, or `mcid.py` `provenance`.

## 5. Remaining Dependencies Outside A2

1. **RAG corpus (`tests/test_retriever.py`):** `data/processed/rag/chunks.jsonl`, `papers/metadata.csv`, `papers/fulltext/`, and a populated root `data/exo_digital_twin.db` are required before AI4 RAG / AI5 citation retrieval tests pass.
2. **Runtime clinical inputs for AI4 plan filtering:** Real-time or session-level measured gait asymmetry/fatigue signals and exoskeleton telemetry (`motor_temp_c`, `motor_current_a`, `error_code`) are not populated for EXOSTIM participants.
3. **Clinical evidence gaps:** Independent SCI `(prior_mean, prior_variance, observation_noise_variance)` packages, patient-level assessment timestamps, per-session 1–12 outcome logs, and validated 8-week FITT plan effects remain unavailable.
4. **Locally supplied measured data:** The A2 demo and measured-cohort evaluation require the populated read-only SCI SQLite database and EXOSTIM workbook. These clinical source files are intentionally not included in this branch.
