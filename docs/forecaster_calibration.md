# M2-6 SCI Forecaster Calibration

## Scope

This report describes only the measured SCI EXOSTIM cohort. Synthetic records are excluded from every measured clinical metric.

- Measured cohort: `27 of 27` EXOSTIM patient IDs S01-S27.
- Protocol: measured-patient leave-one-patient-out, baseline/Post history → held-out Follow-Up target.
- Training input: baseline and interim observations plus fold-local observations from other measured patients.
- Held-out target: the patient’s Follow-Up observation.
- The held-out patient and Follow-Up target never enter fitting, prior construction, preprocessing, or interval calculation.
- Source cell statuses are mapped from the original EXOSTIM workbook using subject ID, outcome column, and assessment stage. The workbook and SQLite database are read-only.
- Horizon: next recorded visit, because assessment dates are absent.
- Nominal interval: 80%; empirical coverage is reported without claiming a 70-90% target.

## Measured EXOSTIM results

| Outcome | Forecasts / unique patients | Primary metric | Secondary metric | Coverage | Inside / outside | Wilson 95% coverage | Mean width | Mean interval score | No-change MAE/RMSE or ordinal baseline | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LEMS | 24 / 24 | MAE 2.292 | RMSE 3.021 | 83.33% | 20 / 4 | 64.15%–93.32% | 7.333 | 10.250 | 2.625 / 3.385 | insufficient_precision_for_10_percentage_point_margin |
| SCIM-III | 24 / 24 | MAE 4.667 | RMSE 5.408 | 91.67% | 22 / 2 | 74.15%–97.68% | 16.292 | 19.208 | 3.708 / 5.466 | insufficient_precision_for_10_percentage_point_margin |
| 6MWT | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| TUG | 0 / 0 | N/A | N/A | N/A | 0 / 0 | N/A | N/A | N/A | N/A / N/A | not_estimable |
| WISCI-II | 24 / 24 | Accuracy 0.208 | RPS 0.140 | 95.83% | 23 / 1 | 79.76%–99.26% | 16.417 | 17.250 | 0.625 accuracy, 0.635 RPS | descriptive_only_not_independently_validated |
| MAS | 15 / 15 | Accuracy 0.600 | RPS 0.143 | 100.00% | 15 / 0 | 79.61%–100.00% | 3.733 | 3.733 | 0.800 accuracy, 0.813 RPS | insufficient_precision_for_10_percentage_point_margin |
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
- Outcomes without sufficient source-eligible same-arm training patients are reported as not estimable rather than assigned metrics.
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
- The evaluator rebuilds each held-out patient with baseline/Post history only and reads an observed Follow-Up value only after the forecast.
- No actual assessment dates are used or fabricated.
- Synthetic records cannot provide a genuine Sessions 1-8 → 9-16 clinical-outcome evaluation from the recovered files.
- No source database or clinical record was modified.
