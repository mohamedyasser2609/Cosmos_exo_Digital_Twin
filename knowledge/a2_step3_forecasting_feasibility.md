# A2 Step 3: Bayesian Forecasting Design and Feasibility

## Status

Design and feasibility only. No forecasting model, prediction, clinical recommendation, or plan ranking is implemented by this report.

## Executive assessment

The local workspace is the minimal code/documentation copy: it has no `data/` directory, SQLite database, processed assessment CSVs, or raw patient files. Therefore, exact non-missing measured observation counts by outcome cannot be computed here. No patient-level values were read or reproduced for this report.

Repository documentation describes 42 patients in the active SCI bundle: 27 EXOSTIM participants and 15 synthetic SCI participants. A prior metadata-only audit reported three assessment records per measured EXOSTIM patient, giving at most 81 assessment slots per outcome, not 81 confirmed measurements. Outcome missingness and the exact number of usable measured observations remain unverified in this checkout. Synthetic observations are excluded from clinical evidence.

The prior audit also found missing real EXOSTIM assessment dates and zero-valued 10MWT records. Consequently, the current evidence supports neither a verified per-outcome clinical ordinal readiness count nor calendar-based 4–8 week forecasting. The Step 2 `calendar_input_ready` flag is only a timestamp metadata check; it is not model sufficiency or forecast validation.

## Data contract and eligibility

- [The A2 loader](../src/ai/a2_data.py) opens SQLite read-only and loads one patient at a time from the `v_sci_*` views. It retains database values and provenance.
- [The A2 preparer](../src/ai/a2_preparation.py) enforces outcome-condition applicability, measurement quality, and explicit provenance eligibility. `measured` observations can be clinical evidence; `simulated` observations are for demonstrations only. Other provenance types are not eligible under its current policy.
- [The schema](../schema/schema.sql) defines the assessment columns, `assessment_date`, `assessment_stage`, `session_number`, and provenance values. [The clinical assessment manual](clinical_assessments_manual.json) documents the scales, ranges, directions, and applicability cited below.
- A value is a forecasting candidate only if it is applicable to the patient condition, present, valid, non-duplicate, associated with measured provenance, and supported by usable time information for the requested horizon. These gates do not establish clinical validity.

### Outcomes

The “measured count” column distinguishes verified observation counts from documented cohort size. The database and rows are absent locally, so the exact count for every measure is unknown.

| Outcome | SCI applicability and documented scale | Direction in the manual | Measured observations available to verify here | Ordinal trend potential | Calendar 4–8 week support now | Normal–Normal suitability |
|---|---|---|---|---|---|---|
| 10MWT speed | Stroke and SCI; 0–about 2.5 m/s | Higher is better | Unknown; up to 81 assessment slots, with zero values requiring confirmation | Conditional on at least two valid measured, ordered positive-speed observations | No; real dates were reported missing | Candidate only for confirmed positive speeds; zero is not an ordinary Gaussian value. A log-speed model would require separate justification. |
| 6MWT distance | Stroke and SCI; 0–about 700 m | Higher is better | Unknown; up to 81 slots | Conditional on valid measured values and ordered visits | No; dates unavailable | Continuous-valued, but nonnegative and bounded approximately; check residuals and boundary behavior before use. |
| BBS | Stroke and SCI; 0–56 points | Higher is better | Unknown; up to 81 slots | Conditional on valid measured values and ordered visits | No; dates unavailable | Bounded integer scale; Gaussian likelihood is only a possible approximation, not assumed suitable. |
| FMA-LE | Stroke only; 0–34 points | Higher is better | Not applicable to the active SCI cohort | No SCI trajectory | No SCI forecast | Excluded for SCI; retained visibly as not applicable by Step 2. |
| TUG | Stroke and SCI; greater than 0 seconds | Lower is better | Unknown; up to 81 slots | Conditional on valid measured values and ordered visits | No; dates unavailable | Positive and often skewed; a log-time Normal model is a candidate only after validation. |
| MAS | Stroke and SCI; ordinal grades 0, 1, 1.5, 2, 3, 4 | Lower is better | Unknown; up to 81 slots | Conditional ordinal outcome trend only | No; dates unavailable | Not an ordinary Gaussian target; an ordinal likelihood would be more appropriate and would be a different model. |
| FAC | Stroke and SCI; ordinal categories 0–5 | Higher indicates less assistance | Unknown; up to 81 slots | Conditional ordinal outcome trend only | No; dates unavailable | Not an ordinary Gaussian target; an ordinal likelihood would be more appropriate. |
| LEMS | SCI only; 0–50 points | Higher is better | Unknown; up to 81 slots | Conditional on valid measured values and ordered visits | No; dates unavailable | Bounded integer total; Normal approximation needs empirical justification and could yield out-of-range intervals. |
| SCIM-III | SCI only; 0–100 points | Higher is better | Unknown; up to 81 slots | Conditional on valid measured values and ordered visits | No; dates unavailable | Bounded score; Normal approximation needs empirical justification and could yield out-of-range intervals. |
| WISCI-II | SCI only; ordinal levels 0–20 | Higher indicates more independent walking | Unknown; up to 81 slots | Conditional ordinal outcome trend only | No; dates unavailable | Not an ordinary Gaussian target; an ordinal likelihood would be more appropriate. |
| `sensory_score` | No documented unit, scale, range, or applicability in the local assessment manual | Unknown | Unknown | Not eligible until documented | No | Excluded from forecasting until its meaning and scoring are specified. |

The 81-slot figure is only `27 patients × 3 assessment records` from the prior audit; it is not a per-outcome count. The current local copy cannot establish whether a value was measured, missing, duplicated, or otherwise unsuitable. The synthetic cohort must not be added to measured counts or used as clinical training evidence.

The schema and Step 2 preparation include BBS, FMA-LE, and FAC, but the Step 1 loader’s `ASSESSMENT_VALUE_FIELDS` list does not include those three fields for its own missing-value flags. Step 2 has its own measurement-status checks; this difference should be considered when interpreting loader-level quality flags.

## Time information

`assessment_stage` (`baseline`, `interim`, `followup`) and `session_number` provide visit ordering only. They do not encode elapsed days or weeks. An ordinal trend may be considered only when the target has sufficient valid measured values and their visit order is usable. It cannot be converted into a 4–8 week rate or horizon.

Calendar forecasting requires actual recorded dates for the target observations. The prior audit found real EXOSTIM assessment dates missing; without the database, that finding cannot be re-counted here. For those records, `calendar_input_ready` should remain false. If dates become available, the flag can indicate that there are enough distinct recorded timestamps for a calendar-time model input. It does not show that a model can forecast 4–8 weeks ahead, that the horizon is validated, or that its interval has adequate coverage.

## Proposed Bayesian approach

For an outcome that passes clinical, measurement, provenance, and calendar gates, a target-specific conjugate Normal–Normal Bayesian linear regression is a feasible starting point:

```text
z_ij = x_ij' beta_i + epsilon_ij
epsilon_ij ~ Normal(0, sigma_r^2)
beta_i ~ Normal(m_0r, V_0r)
```

Here, `i` is one patient, `j` is an assessment, `z` is either the validated outcome or a pre-specified transformation, and `x` includes an intercept and actual elapsed calendar time. For a 4–8 week forecast, the time input must be derived from recorded dates. No dates are synthesized from assessment stages or visit numbers.

For fixed, outcome-specific observation variance `sigma_r^2`, the posterior is conjugate:

```text
V_n = (V_0r^-1 + X'X / sigma_r^2)^-1
m_n = V_n (V_0r^-1 m_0r + X'z / sigma_r^2)
```

At a future time with design vector `x*`, the posterior mean is `x*'m_n`. A central 80% credible interval for the latent mean is:

```text
x*'m_n +/- 1.2816 * sqrt(x*' V_n x*)
```

An 80% posterior predictive interval for a future observation includes residual uncertainty:

```text
x*'m_n +/- 1.2816 * sqrt(x*' V_n x* + sigma_r^2)
```

These are different intervals and should be labelled separately. For a validated monotonic transform such as log-time, interval endpoints must be transformed back to the original units; that produces asymmetric intervals on the original scale. The model must retain each target’s correct direction and must not interpret every increase as improvement.

### Priors and patient variation

The regression coefficients are patient-specific. The posterior for a patient is updated only with that patient’s eligible measured observations; no simulated records or other patients’ private outcome histories are pooled into that patient’s fit. This follows the repository’s stated no-cross-patient-learning guardrail.

The prior mean/covariance and observation variance must be outcome-specific, stratified only where published evidence supports it, versioned, and sourced from independent published evidence or an explicitly approved prior-elicitation process. The local clinical manual provides scales and MCID/MDC references, but this checkout contains no numerical regression priors or observation variances. Those quantities must not be guessed. If defensible external parameters cannot be identified, the model must not emit a forecast or claim calibrated uncertainty.

The Normal–Normal formulation is most plausible for approximately continuous outcomes after appropriate, pre-specified transformations. It is not automatically suitable for bounded scores or ordinal outcomes. Do not silently clip a Normal interval to a clinical scale range; that changes its probabilistic interpretation. BBS, LEMS, and SCIM-III need demonstrated approximation adequacy or a separately approved bounded-outcome model. MAS, FAC, and WISCI-II require an ordinal model if they are to be forecast.

## Validation and leakage controls

1. Use measured provenance only for clinical model fitting and clinical evaluation. Keep simulated demonstrations separate and label their results as software tests, never clinical validation.
2. Split by patient, not by assessment row. For leave-one-patient-out evaluation, hold out every row for a patient. Do not use the held-out patient to set priors, variances, transformations, thresholds, or calibration.
3. Within a held-out patient, use only measurements available at the forecast origin. Compare a future dated observation only when its actual date establishes the requested 4–8 week horizon.
4. If any cohort-derived calibration is later proposed, it conflicts with the repository’s no-cross-patient-learning statement and requires explicit approval. At minimum it must be estimated within each training fold, with the held-out patient excluded.
5. Compare against simple per-patient baselines such as last observed value and no-change prediction. Report target-specific MAE/RMSE, interval width, and empirical 80% predictive-interval coverage. Estimate uncertainty in coverage at the patient level; do not claim 80% coverage from the nominal interval alone.
6. Report measured and simulated results separately. Synthetic results can verify code behavior but cannot demonstrate clinical generalization.

## Minimum evidence and safe behavior

Proposed minimum data gate before a calendar forecast is even considered:

- The outcome is documented and applicable to the patient’s condition.
- Every included observation is measured, has valid provenance metadata, passes documented range/type checks, and is not a duplicate.
- At least three valid target observations have distinct actual dates and usable order. Two points can determine a line, but do not provide a meaningful check for patient-specific deviation from that line; three remains only a conservative engineering gate, not evidence of clinical sufficiency.
- The recorded history and evaluation design can test the requested 4–8 week horizon on held-out patients.
- An outcome-specific prior and residual variance have a defensible independent source, and posterior/predictive intervals remain clinically interpretable.

This gate is not met for calendar-based EXOSTIM forecasting while real assessment dates remain missing. Exact per-target measured counts are also not verifiable in this workspace. The implementation should return an explicit not-ready reason for missing data, unsupported scale, provenance, or time information. It must not substitute simulated observations, impute a value, infer a date, or return a success-shaped forecast. Any later output remains clinician-reviewed decision support, not a treatment decision.

## Feasibility conclusion

There is a narrow path to an interpretable Normal–Normal calendar forecaster for validated continuous outcomes, potentially 6MWT, positive confirmed-ambulatory 10MWT, or transformed TUG, after the measured assessment data and external prior/noise evidence are available. Current evidence does not establish per-outcome observation sufficiency or calendar-time readiness. Bounded and ordinal scores need additional model justification or a different likelihood. FMA-LE is out of scope for the active SCI cohort; `sensory_score` is undocumented.

Deep learning is not justified: the documented measured SCI cohort is small and sparse (27 participants, approximately three assessment records each), and synthetic longitudinal patients are not clinical evidence. The immediate blocker is data and prior feasibility, not model capacity.
