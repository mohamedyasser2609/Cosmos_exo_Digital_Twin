# A2 Step 3.1: Forecasting Data and Prior Blockers

## Status and decision

This is a data/prior feasibility review only. No forecasting model, prediction, clinical recommendation, plan ranking, data transformation, or patient-level analysis was performed.

**Decision: forecasting remains blocked for every outcome.** The active SCI SQLite database and processed data are not present in this workspace. The local documentation also does not provide defensible, outcome-specific regression-prior distributions or observation-noise variances. Counts below are explicitly marked **unknown**, not zero, unless a condition/documentation rule establishes zero eligibility.

This report updates the design in [A2 Step 3 feasibility](a2_step3_forecasting_feasibility.md) with checks that require the data bundle and a more explicit audit of the available measurement evidence.

## Available evidence and data availability

The local copy contains [the schema](../schema/schema.sql), [the assessment manual](clinical_assessments_manual.json), [the A2 loader](../src/ai/a2_data.py), [the A2 preparer](../src/ai/a2_preparation.py), and project documentation. It does **not** contain:

- `data/exo_digital_twin.db`
- `data/processed/sci_active/`
- `data/patients/` or `data/raw/`
- `knowledge/evidence_table.csv` (referenced by the README)

The database and evidence-table paths were checked directly and do not exist. No patient rows, patient identifiers, or clinical values were read.

The README describes 42 patients in the active SCI bundle and refers to EXOSTIM and synthetic SCI data. A prior metadata-only audit reported 27 measured EXOSTIM patients with three assessment records each and missing real assessment dates. These are cohort/record-slot descriptions, **not outcome counts**. The README's repository-layout example also lists 30 simulated-patient folders, so active-bundle membership and provenance counts cannot be independently reconciled from this copy. No slot count is used as a measurement count below.

### Outcome-level count audit

The table covers every assessment outcome in the local clinical assessment manual and schema. Except where noted, all requested counts require querying the missing database and applying the Step 2 preparation rules to each row. “Excluded” counts would need to be assigned by actual row-level reasons; the rules alone do not establish how many rows meet each reason.

| Outcome | Measured patients | Non-missing measurements | Clinically eligible observations | Excluded observations / reasons | Patients with >=2 valid observations | Do available records support ordinal trend? |
|---|---:|---:|---:|---|---:|---|
| 10MWT speed | Unknown | Unknown | Unknown | Count unknown. Possible flags include missing/invalid value, duplicate or ordering conflict, non-measured provenance, and recorded zero whose interpretation requires confirmation; zero is not an ordinary Gaussian observation. | Unknown | Not verifiable. Could be assessed across at least two valid, ordered, measured positive-speed visits; actual eligible counts/order are unavailable. |
| 6MWT distance | Unknown | Unknown | Unknown | Count unknown; missing/invalid values, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. Conditional on at least two valid measured observations and usable visit order. |
| BBS | Unknown | Unknown | Unknown | Count unknown; missing/invalid values, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. A bounded score can be compared over ordered visits, but the count and suitability of records are unavailable. |
| FMA-LE | Unknown | Unknown | **0 eligible for the active SCI cohort by documented applicability** (manual lists stroke only). | Count unknown; any recorded SCI value is not applicable under the documented rule and requires review rather than clinical forecasting. | **0 eligible SCI patients** | No SCI trend is supported: the outcome is not applicable to this cohort. |
| TUG | Unknown | Unknown | Unknown | Count unknown; missing/non-positive or invalid values, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. Conditional on at least two valid measured observations and usable visit order. |
| MAS | Unknown | Unknown | Unknown | Count unknown; missing/invalid grades, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. It is ordinal, so ordered-category trend is conceptually possible; actual eligible records are unknown. |
| FAC | Unknown | Unknown | Unknown | Count unknown; missing/invalid categories, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. It is ordinal, so ordered-category trend is conceptually possible; actual eligible records are unknown. |
| LEMS | Unknown | Unknown | Unknown | Count unknown; missing/out-of-range values, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. Conditional on at least two valid measured observations and usable visit order. |
| SCIM-III | Unknown | Unknown | Unknown | Count unknown; missing/out-of-range values, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. Conditional on at least two valid measured observations and usable visit order. |
| WISCI-II | Unknown | Unknown | Unknown | Count unknown; missing/invalid levels, duplicate/order issues, or non-measured provenance cannot be counted. | Unknown | Not verifiable. It is ordinal, so ordered-category trend is conceptually possible; actual eligible records are unknown. |
| `sensory_score` | Unknown | Unknown | **0 eligible under the current documentation gate**: no unit, scale, range, or applicability is specified in the local manual. | Count unknown; any recorded value remains visible but is unvalidated/review-required. | **0 under the current documentation gate** | Not verifiable and not eligible for trend analysis until the measure is documented. |

For FMA-LE, zero means **zero eligible SCI observations by condition**, not zero measurements in the database. For `sensory_score`, zero means **zero eligible observations under the current documentation policy**, not a claim that no values are stored. All other outcome-level counts, including exclusion counts by reason, are unknown.

The actual ordinal-readiness result is **not established for any applicable outcome**. The prior audit's three assessment records per measured patient are slots; they do not prove non-missing values, measured provenance, valid ranges, unique records, or consistent order. The Step 2 `ordinal_trajectory_ready` rule can only be evaluated from the missing rows.

### Exact checks blocked by the missing SQLite database

The following checks cannot be performed from this workspace:

1. Count unique patients with at least one measured, non-missing value for each outcome.
2. Count non-missing values and their measured/simulated/other provenance for each outcome.
3. Apply condition applicability, documented range/type checks, and Step 2 status rules to count clinically eligible observations.
4. Count exclusions by reason, including missing/invalid values, zero 10MWT values requiring interpretation, not-applicable measures, unapproved provenance, duplicate IDs/visits, timestamp errors, and assessment-order conflicts.
5. Count patients with at least two distinct valid, measured observations per target and determine each patient's ordinal readiness.
6. Inspect actual stage/session ordering and check whether it conflicts with recorded dates.
7. Count target-specific usable timestamps, distinct elapsed calendar intervals, and patients with calendar input readiness.
8. Reconcile active SCI cohort membership and per-record provenance against the README's aggregate and folder-layout descriptions.
9. Estimate patient-specific measurement variability or residual noise from repeated measures. This would require an appropriate repeatability design and must not be inferred from visit-to-visit change alone.

## Time-axis decision

**Ordinal visit trend:** `assessment_stage` or `session_number` can establish order when valid and consistent. They do not measure elapsed time. With the database absent, target-specific ordinal readiness cannot be counted. If restored, descriptive within-patient trends may be considered only for valid measured observations with a coherent order; they must remain labeled by visit order.

**Calendar-based 4–8 week forecast:** Not supported. The prior metadata audit found real EXOSTIM assessment dates missing, and this cannot be recounted here. Pre/interim/follow-up labels and visit numbers must not be converted to days or weeks. Simulated time-series records cannot establish clinical calendar-time readiness. Even sufficient timestamps would establish only time inputs—not statistical or clinical forecast sufficiency.

## Published evidence for priors and observation noise

The local [clinical assessment manual](clinical_assessments_manual.json) provides ranges, direction, some MCID values, and some approximate MDC values. Its top-level references are Moore et al. (2018), DOI `10.1097/npt.0000000000000229`, and Hornby et al. (2020), DOI `10.1097/npt.0000000000000303`; the JSON does not give a per-threshold source, derivation, or study-specific uncertainty distribution. The README describes a 624-row evidence table, but that file is absent. Its records and the referenced papers were not available for a parameter-level audit.

No available local source supplies an outcome-specific prior mean and variance/covariance for patient intercepts/slopes, or a usable observation-noise variance. No expected treatment-effect distribution with uncertainty was identified. Therefore no outcome has defensible Normal–Normal parameters from the available evidence.

These quantities are not interchangeable:

- **MCID** is a threshold for a change considered clinically meaningful in a specified population/context. It is not an expected treatment effect, regression slope, prior mean, or variance.
- **MDC** is a threshold intended to distinguish change from measurement error at a stated confidence level. The manual's approximate MDC values are useful measurement-change references, but without the underlying reliability design, standard error, confidence definition, and population, they are not a directly usable observation variance.
- **Measurement error/noise** requires a suitable estimate such as test-retest error/SEM or a justified residual variance. Such estimates are not provided in the local manual.
- **Expected treatment effect** requires outcome-specific treatment-response evidence and uncertainty under the relevant population/intervention/time horizon. A clinical-change threshold cannot substitute for it.
- **Bayesian prior mean/variance** must describe the modeled patient-level intercept/slope (or another explicitly defined parameter). A threshold alone cannot define either prior parameter.

### Outcome-specific evidence inventory and forecast status

“No prior/noise parameter” below means none was found in the **available local sources**, not that no such study exists anywhere. The manual's listed values are reported as given and are not converted into priors or noise variances.

| Outcome | Local published change evidence (manual) | Prior mean/variance and direct noise evidence available? | Forecast status |
|---|---|---|---|
| 10MWT | Incomplete SCI: MCID `0.10–0.13 m/s`; MDC approximately `0.13 m/s`. | No prior distribution, expected-effect distribution, SEM, or direct noise variance. MCID/MDC are not substitutes. | **Blocked.** Additionally, zero values require source/clinician interpretation and cannot be modeled as ordinary Gaussian speeds. |
| 6MWT | Incomplete SCI: MCID `45.8 m`; MDC approximately `45.8 m`. | No prior distribution or direct noise variance/SEM. | **Blocked.** The change thresholds do not define a Normal–Normal prior or likelihood variance. |
| BBS | Incomplete SCI: MDC approximately `4–6 points`; no SCI MCID specified in the manual. | No prior distribution or direct noise variance/SEM. | **Blocked.** Bounded integer scale; a Gaussian likelihood also needs empirical justification. |
| FMA-LE | Stroke chronic: MCID `6 points`; MDC approximately `3.6–4.0 points`. | No SCI prior/noise evidence; the listed thresholds concern stroke. | **Blocked and not applicable** to the active SCI cohort. |
| TUG | Incomplete SCI: MDC approximately `10.8 s` or `30%`. | No prior distribution or direct noise variance/SEM. | **Blocked.** Positive/skewed scale may require a justified transformation, which cannot supply missing parameters. |
| MAS | Manual describes a one-grade reduction as clinically meaningful for stroke/SCI; no MDC listed. | No prior distribution or direct noise estimate. | **Blocked.** Ordinal likelihood required; do not apply a continuous Normal–Normal model by default. |
| FAC | Stroke MCID: one-level improvement; no SCI-specific MCID/MDC listed. | No prior distribution or direct noise estimate. | **Blocked.** Ordinal likelihood required; the cited threshold is stroke-specific. |
| LEMS | SCI MCID `3.66–5 points`; no MDC listed. | No prior distribution or direct noise variance/SEM. | **Blocked.** Bounded integer scale; Gaussian approximation and intervals need evidence. |
| SCIM-III | SCI total-score MCID: `4 points` (small), `10 points` (substantial); no MDC listed. | No prior distribution or direct noise variance/SEM. | **Blocked.** Bounded score; Gaussian approximation and intervals need evidence. |
| WISCI-II | SCI MCID: one-level change; no MDC listed. | No prior distribution or direct noise estimate. | **Blocked.** Ordinal likelihood required. |
| `sensory_score` | No scale or change threshold in the local manual. | No prior, noise, or interpretable measurement evidence. | **Blocked** pending definition of the measure, unit, range, and applicability. |

The manual reports some values under a shared `mcid` key even when the text itself identifies an MDC. The classifications above follow the value's explicit wording; the original key is not treated as proof that an MDC is an MCID.

## Validation design, if blockers are resolved

1. **Keep the patient as the split unit.** Never split assessment rows from one patient across train/test. Use only measured provenance for clinical evaluation; report simulated pipeline checks separately.
2. **Use leave-one-patient-out (LOPO) for a small cohort when enough eligible patients exist.** For each held-out patient, hold out all that patient's records from any cohort-derived fitting, tuning, preprocessing, threshold selection, or calibration. With the repository's stated no-cross-patient-learning policy, use externally fixed, pre-specified parameters and update each patient's posterior only from that patient's pre-forecast observations. LOPO then evaluates the procedure across held-out patients; it must not be used to pool their private measurements into an individual forecast.
3. **Respect time within each held-out patient.** At each forecast origin, use only observations available by that origin. Assess a 4–8 week horizon only where actual recorded dates establish the elapsed interval. Do not treat ordinal stages as elapsed time.
4. **Compare with a no-change baseline.** Predict the last valid measured value unchanged. Report target-specific error (e.g., MAE) against this baseline using the same patients, forecast origins, and horizons. Do not choose or tune the model on the held-out patient's future values.
5. **Evaluate predictive intervals, not only credible intervals.** For each eligible future observation, record whether it falls within the model's 80% posterior predictive interval; report empirical coverage, interval width, and patient-level uncertainty around coverage. A credible interval for a latent mean is not a prediction interval for a future measurement.
6. **Respect small-sample uncertainty.** At most 27 measured patients are described by the prior audit, and the number with eligible repeated observations for any target is unknown and may be much smaller. LOPO estimates will be unstable; patient-level coverage uncertainty will be wide, and repeated origins within a patient are correlated. Report the number of patients and forecasts per outcome/horizon and patient-level confidence intervals. Nominal 80% intervals are not evidence of 80% empirical coverage.

No validation results can be computed without the measured rows and verified dates.

## Resolution required before model implementation

Restore an authorized local data bundle containing the SQLite database and the evidence table (or provide documented source papers/parameter extractions) without downloading unrelated large files. Then run a patient-isolated, read-only, outcome-by-outcome audit that produces the counts above without exposing patient records. For any candidate that remains under consideration, establish a traceable, population-appropriate prior and noise model—or keep it blocked. Do not use simulated observations, arbitrary defaults, inferred dates, MCID values, or visit-to-week conversions to fill these gaps.

No code tests were run: this deliverable changes documentation only. No clinical data was modified.
