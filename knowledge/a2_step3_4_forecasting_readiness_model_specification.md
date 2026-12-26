# A2 Step 3.4 — Forecasting Readiness & Model Specification

## Status and recommendation

This is a documentation-only specification. **NO-GO for model implementation or forecast output for every outcome at present.** The measured cohort supports descriptive comparisons by ordered visit, but no outcome has verified parameters and observation noise for a forecasting likelihood. The measured assessment dates are missing, so calendar-based 4–8 week forecasting is unavailable.

This specification follows [Step 3](a2_step3_forecasting_feasibility.md), [Step 3.1](a2_step3_1_data_and_prior_blockers.md), [Step 3.2](a2_step3_2_real_sci_outcome_analysis.md), [Step 3.3](a2_step3_3_bayesian_evidence_assessment.md), the patient-scoped [loader](../src/ai/a2_data.py), [preparer](../src/ai/a2_preparation.py), and measured-only [descriptive analyzer](../src/ai/a2_analysis.py). The loader opens SQLite read-only and loads one patient per call. Preparation preserves measured and simulated eligibility separately, applies the documented target applicability and range rules, and retains the 10MWT zero warning. The analyzer reports aggregates only and excludes simulated data from clinical summaries.

The verified Step 3.2 counts are 27 measured SCI patients and 81 assessments. Eligible observations / patients with at least two eligible visits are: LEMS 81/27, SCIM-III 81/27, 6MWT 81/27, TUG 81/27, WISCI-II 81/27, MAS 68/24, and positive 10MWT 38/15. MAS has 13 recorded values outside the documented grades. The 43 zero 10MWT values remain preserved with unknown interpretation and are excluded from ordinary speed observations. All 81 measured assessment timestamps are missing. These counts establish descriptive availability, not forecast sufficiency.

## Outcome and model-family specification

“Research-only candidate” means that a future, explicitly approved exploratory prototype could be considered after the listed gaps are closed. It does not mean the target is currently ready or clinically valid.

| Outcome | Future research-only status and candidate model family | Exact missing evidence or parameters |
|---|---|---|
| **LEMS** — bounded 0–50 points; higher is better | Candidate. Outcome-specific Normal-Normal regression is conditional on evidence that a continuous Normal approximation is adequate and predictions remain meaningful at the bounds; otherwise use a separately approved bounded-score likelihood. | Independent, horizon- and SCI-stage-matched prior mean and variance; protocol-matched within-patient measurement-noise variance; source population, treatment context and timing; score distribution and ceiling/floor diagnostics; validation of interval behavior on held-out patients. |
| **SCIM-III** — bounded 0–100 points; higher is better | Candidate. Same conditional Normal-Normal approximation gate as LEMS; otherwise a bounded-score model. | Independent prior mean/variance for the defined change or trajectory parameter; SCIM-specific test-retest/measurement-error variance; outcome definition/subscale and assessment protocol; score distribution, ceiling/floor and likelihood checks; held-out interval calibration. EXOSTIM summaries are same-cohort aggregates and cannot calibrate evaluation on these patients. |
| **6MWT** — nonnegative distance; higher is better | Candidate. Test raw-scale Normal-Normal only if residual diagnostics support it; otherwise compare a positive-outcome family such as Gamma or log-Normal (Normal-Normal on a validated log scale is a candidate, not an assumed transform). | Independent, matched-horizon prior mean/variance; repeatability or SEM/noise for the same 6MWT protocol; evidence for the selected raw/transformed likelihood and bounds; actual calendar intervals for calendar forecasts; treatment/population match. Between-patient SD of change is not measurement noise. |
| **TUG** — positive time; lower is better | Candidate. Test a log-Normal model (Normal model on log time) with a Gamma alternative; use a Normal-Normal model only if its scale and residual assumptions are supported. | Independent prior mean/variance for the specified time horizon; SCI- and protocol-specific test-retest error/noise; distribution/transform justification; device/assistance and test protocol comparability. EXOSTIM arm summary has no TUG estimate. |
| **WISCI-II** — ordered levels 0–20; higher is better | Candidate only under a separately approved ordinal model, such as a longitudinal cumulative-link model with patient-specific effects. **Not** the proposed Gaussian Normal-Normal likelihood. | Ordinal category frequencies/transitions and an outcome- and horizon-specific prior; inter-rater/retest reliability; treatment/population match; category/ceiling behavior; enough held-out patients to assess ordinal calibration. Published change-score SDs do not establish equal intervals or observation noise. |
| **MAS** — documented ordinal grades; lower is better | Candidate only under a separately approved longitudinal ordinal model (e.g. cumulative-link); **not** an ordinary Gaussian target. | Confirmed scoring target and joint/protocol represented by each value; ordinal transition evidence and prior; repeatability/inter-rater error; validated SCI population/horizon; handling of the 13 out-of-scale stored values remains review-only and must not be silently corrected or included. |
| **10MWT** — positive speed in m/s; higher is better | **Blocked pending source/clinician confirmation of zero meaning and unit reconciliation.** If zero is later established as a distinct status, a two-part status-plus-positive-speed model may be considered; the positive-speed part could test a log-Normal/Gamma family. Do not treat unknown zeros as ordinary speeds or infer inability to walk. | Zero coding and clinical interpretation; reconciliation of the published “seconds” statistic with the processed m/s field; independent positive-speed prior mean/variance at a defined horizon; measurement-noise evidence under a matching assistive-device/test protocol; if applicable, evidence and parameters for the separate status process. |

FMA-LE is not applicable to the active SCI cohort under the documented condition rule. BBS and FAC were not among the seven outcomes assessed in Steps 3.2–3.3, so there is no Step 3.4 evidence package supporting them. `sensory_score` remains undocumented. These are NO-GO and must not be silently added to the candidate set.

For every candidate, the evidence package must distinguish prior mean, prior variance, and observation-noise variance. MCID/MDC thresholds and between-patient change SDs are not substitutes. EXOSTIM arm summaries and the likely overlapping EXOSTIM publication cannot be used to calibrate a prior and then validate forecasts on the same cohort. Simulated records remain excluded from clinical evidence.

## Forecast target and time-axis gates

### Next recorded visit

- Define the estimand as the outcome at the **next eligible recorded visit**, not a number of days or weeks. `baseline`, `interim`, `followup`, and session numbers establish order only.
- Step 2’s `ordinal_trajectory_ready` is a minimum two-observation, patient/target ordering gate. It does not prove a stable trajectory, a common interval between visits, a valid likelihood, or forecast sufficiency.
- A next-visit model still needs the target-specific prior mean/variance, observation-noise variance, supported likelihood, and outcome-specific held-out evaluation. If visit intervals are unknown or differ, a visit-step effect must not be described as a calendar-time rate.
- Current status: descriptive ordered comparisons are possible for eligible outcomes, but **no next-visit model passes the parameter and likelihood gates**.

### Calendar-based 4–8 week forecast

- Require actual, valid assessment timestamps for the patient's history and a recorded outcome at an actual target time in the prespecified 4–8 week window. Do not infer dates or elapsed time from stages/session numbers.
- `calendar_input_ready` only confirms that Step 2 found at least two distinct eligible timestamps with no detected order conflict. It is an input gate, not evidence that the calendar-time model is statistically sufficient or valid.
- Also require an independently supported time-scaled trajectory, matching-horizon prior/noise evidence, and held-out outcomes observed in the same prespecified horizon/window. Do not interpolate or relabel an unobserved follow-up as four or eight weeks.
- Current status: **NO-GO for every outcome** because measured timestamps are missing. A future timestamp-ready patient would still need all model and validation gates.

## Leakage-safe evaluation and baseline

1. Prespecify the outcome, estimand, model family, forecast origin, horizon/window, eligible records, and acceptance criteria before inspecting held-out outcomes.
2. Use outer patient-level leave-one-patient-out evaluation where sample size permits. Hold out every record for one patient from population-level calibration, model selection, preprocessing, and tuning. Within that held-out patient, use only measurements available before the forecast origin; keep later outcomes unseen until scoring.
3. Use independent, non-overlapping external evidence for priors/noise. If any cohort-derived calibration is separately approved, estimate it inside each training fold only and exclude the held-out patient's entire record. Never use EXOSTIM arm summaries to evaluate the overlapping EXOSTIM patients. Never include simulated data in clinical training or validation.
4. Compare with a **same-horizon no-change baseline**: predict the last valid measured value unchanged. For next-visit evaluation, score the next eligible recorded visit; for calendar evaluation, score only a prespecified actual dated observation in the 4–8 week window. Model and baseline must use identical patients, origins, eligibility rules, and target observations.
5. Report target-specific error (at least MAE; RMSE where interpretable), patient-level paired comparison with uncertainty, and predictive-interval coverage and width. A posterior credible interval for a latent mean is not a predictive interval for a future measurement. Do not claim 80% coverage from the nominal interval; give uncertainty for observed coverage and account for repeated origins within patients.
6. Report the number of unique held-out patients and scored forecasts per outcome and horizon. The cohort has at most 27 patients, with only 24 MAS-eligible and 15 with at least two eligible positive 10MWT visits; coverage and performance estimates will be imprecise. The required sample-size/precision threshold and acceptable comparison with baseline must be prespecified, not invented from this dataset.

## Explicit implementation gates

**GO to an approved research-only implementation for a specific target only when every item below is satisfied:**

1. Step 2 confirms applicable condition, measured provenance, valid target values, patient isolation, and coherent ordering; all exclusions and warnings remain visible.
2. The estimand and time horizon are explicit: next recorded visit or calendar horizon. Calendar forecasts have actual dates and eligible observations in the prespecified 4–8 week evaluation window.
3. The target's model family is approved and supported by outcome-specific distribution, bounds/ordinal, and measurement-protocol evidence.
4. Traceable, independent evidence supplies the required prior mean and variance and a **separate** observation-noise variance, matched to the population, outcome, protocol, treatment context, and horizon. No arbitrary defaults or same-cohort leakage.
5. A patient-level holdout design, same-horizon no-change baseline, performance/coverage metrics, precision requirement, and acceptance thresholds are agreed before implementation.
6. The forecast contract distinguishes posterior credible from posterior predictive intervals and surfaces a no-forecast reason whenever any target gate fails. No claim of clinical validation or treatment recommendation is made.

**NO-GO** if any prerequisite is unresolved; if any simulated observation is treated as clinical evidence; if dates are inferred; if an unresolved 10MWT zero is modeled as speed; if a Gaussian likelihood is imposed on ordinal data; if priors/noise are arbitrary, MCID/MDC-derived, or leaked from evaluation patients; or if the held-out sample cannot meet the prespecified precision criteria.

### Current gate result

| Forecast scope | Result |
|---|---|
| Next recorded visit, LEMS / SCIM-III / 6MWT / TUG | **NO-GO**: research-only candidates, but prior/noise and likelihood evidence are insufficient. |
| Next recorded visit, WISCI-II / MAS | **NO-GO**: requires an approved ordinal model and its own parameter/reliability evidence. |
| Next recorded visit, 10MWT | **NO-GO**: zero interpretation and unit reconciliation unresolved; other parameters also missing. |
| Calendar-based 4–8 weeks, all outcomes | **NO-GO**: measured timestamps unavailable, in addition to the outcome-specific evidence gaps. |
| Clinical use / treatment decisions | **NO-GO**: no clinical validation; any future prototype would remain research-only and clinician-reviewed. |

No models, training, predictions, plan ranking, data changes, or previous-step modifications are part of this stage.
