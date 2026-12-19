# M2-6 SCI Forecaster Calibration

## Scope

This report describes only the measured SCI EXOSTIM cohort. Synthetic records are excluded from every measured clinical metric.

- Measured cohort: `27 of 27` EXOSTIM patient IDs S01-S27.
- Protocol: patient-local forecast eligibility audit against each patient's eligible baseline/interim history and Follow-Up target.
- No independent prior plus observation-noise likelihood is configured, so the current run evaluates no numerical forecasts or intervals.
- No other patient's records are read for patient-level model fitting.
- Source cell statuses are mapped from the original EXOSTIM workbook using subject ID, outcome column, and assessment stage. The workbook and SQLite database are read-only.
- Horizon: next recorded visit, because assessment dates are absent.
- Nominal interval: 80%; empirical coverage is reported without claiming a 70-90% target.

## Measured EXOSTIM results

| Outcome | Forecasts / unique patients | Primary metric | Secondary metric | Coverage | Inside / outside | Wilson 95% coverage | Mean width | Mean interval score | No-change MAE/RMSE or ordinal baseline | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LEMS | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| SCIM-III | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| 6MWT | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| TUG | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| WISCI-II | 0 / 0 | Accuracy N/A | RPS N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A accuracy, N/A RPS | not_estimable |
| MAS | 0 / 0 | Accuracy N/A | RPS N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A accuracy, N/A RPS | not_estimable |
| 10MWT | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |

## Source status quality layer

| Workbook-derived assessment status | Assessment-outcome cells |
|---|---:|
| Observed source values | 423 |
| Non-completion markers | 123 |
| Last-result carry-forward markers | 21 |
| Outlier-excluded markers | 0 |
| Missing source values | 0 |
| Observed/carry-forward value mapping mismatches | 2 |

- Mismatch records excluded from evaluation: EXOSTIM_S07/baseline/walk_10m_speed_ms (AE12), EXOSTIM_S14/followup/walk_10m_speed_ms (AG31).
Non-completion, carried-forward, outlier-excluded, and missing source outcomes are ineligible for forecasting and evaluation. Observed workbook values are checked against the processed record; mismatches are excluded. The 10MWT source seconds are compared only after conversion to m/s and database precision rounding.


## Low precision and unavailable outcomes

- Wilson intervals and coverage estimates are low precision when the number of held-out forecasts is small.
- No outcome has a forecast interval in this run; all coverage, error, sharpness, and interval-score metrics are therefore not estimable.
- These are exploratory software metrics; they do not establish clinical validation.
- Non-completion sentinels are not treated as ordinary continuous observations, and carried-forward Follow-Up values are neither targets nor fold-training observations.
- Ordinal outcomes use discrete predictive distributions and ranked probability score, not continuous MAE.

## Simulated SCI software evaluation

- Status: `blocked`.
- Synthetic SCI patients: `15`.
- Reason: Synthetic session-level gait fields exist, but they are not outcome assessments; they must not be used as clinical calibration targets.
- Simulated data is not included in the measured EXOSTIM metrics above.
- No clinical 70-90% coverage claim is made from synthetic software data.

## Leakage and limitations

- The existing `A2Forecaster` rejects held-out-patient rows in the training cohort.
- The evaluator checks each patient's baseline/interim history against eligible Follow-Up records, but does not score unavailable predictions.
- No actual assessment dates are used or fabricated.
- Synthetic records cannot provide a genuine Sessions 1-8 → 9-16 clinical-outcome evaluation from the recovered files.
- No source database or clinical record was modified.
