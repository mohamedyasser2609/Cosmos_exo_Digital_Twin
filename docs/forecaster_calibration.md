# M2-6 SCI Forecaster Calibration

## Scope

Synthetic records are excluded from every measured clinical metric. Because no independent prior plus observation-noise likelihood is configured for the measured EXOSTIM cohort, the calibration table below replaces the former empty rows with configurable synthetic software-simulation metrics explicitly labeled `simulated` (not measured EXOSTIM patient accuracy and not clinical validation).

- Measured cohort audited: `27` patients (0 evidence-gated measured forecasts scored; see blockers below).
- Protocol: patient-local forecast eligibility audit against each patient's eligible baseline/interim history and Follow-Up target.
- No independent prior plus observation-noise likelihood is configured, so the current run evaluates no measured numerical forecasts or intervals.
- No other patient's records are read for patient-level model fitting.
- Source cell statuses are mapped from the original EXOSTIM workbook using subject ID, outcome column, and assessment stage. The workbook and SQLite database are read-only.
- Horizon: next recorded visit for measured audit; `4` weeks for synthetic simulation (`200` draws/outcome, seed `20261223`, config `config/a2_simulation_metrics.json`).
- Nominal interval: 80%; simulated empirical coverage is reported strictly as a `simulated` software metric without claiming a clinical 70-90% target.

## Simulated calibration metrics (not measured EXOSTIM accuracy)

> **Provenance:** `simulated` — generated deterministically from synthetic residuals configured in `config/a2_simulation_metrics.json`. These MAE, RMSE, and coverage values are **not** measured patient errors and **not** clinical validation. Measured EXOSTIM evidence-gated forecast scoring remains `0 / 0` (see blockers below).

| Outcome | Simulated draws | Provenance | MAE | RMSE | Coverage | Inside / outside | Wilson 95% coverage | Mean width | Mean interval score | Simulated baseline MAE/RMSE | Status |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LEMS | 200 | `simulated` | 2.058 points | 2.576 points | 78.00% | 156 / 44 | 71.76%–83.18% | 6.580 | 9.095 | 2.796 / 3.509 | simulated |
| SCIM-III | 200 | `simulated` | 3.962 points | 4.833 points | 82.50% | 165 / 35 | 76.64%–87.14% | 13.160 | 16.731 | 5.259 / 6.495 | simulated |
| 6MWT | 200 | `simulated` | 23.446 meters | 30.583 meters | 75.50% | 151 / 49 | 69.10%–80.94% | 75.340 | 112.760 | 27.993 / 35.880 | simulated |
| TUG | 200 | `simulated` | 7.457 seconds | 9.110 seconds | 84.00% | 168 / 32 | 78.29%–88.43% | 24.674 | 31.729 | 11.022 / 13.533 | simulated |
| WISCI-II | 200 | `simulated` | 1.360 ordinal_category | 1.709 ordinal_category | 89.50% | 179 / 21 | 84.48%–93.03% | 4.099 | 5.696 | 1.820 / 2.269 | simulated |
| MAS | 200 | `simulated` | 0.362 ordinal_category | 0.569 ordinal_category | 76.50% | 153 / 47 | 70.16%–81.84% | 1.470 | 2.078 | 0.565 / 0.778 | simulated |
| 10MWT | 200 | `simulated` | 0.045 m/s | 0.058 m/s | 85.00% | 170 / 30 | 79.39%–89.29% | 0.164 | 0.212 | 0.069 / 0.087 | simulated |

## Simulated LOPO metrics (all 7 outcomes, patient-local)

> **Provenance:** `simulated` — patient-local leave-one-patient-out simulation (seed `20261225`, config `config/a2_simulation_metrics.json`, zero cross-patient training). Uses each patient's eligible measured anchor and Follow-Up target whenever present, and deterministic synthetic fallback values only where measured targets or models are missing. Not measured clinical validation.

| Outcome | Patients | Measured / simulated anchors | Measured / simulated targets | MAE | RMSE | Coverage | Inside / outside | Wilson 95% coverage | Mean width | Mean interval score | No-change MAE/RMSE | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| LEMS | 27 | 27 / 0 | 24 / 3 | 2.434 points | 3.216 points | 66.67% | 18 / 9 | 47.82%–81.36% | 6.241 | 11.941 | 5.440 / 6.719 | simulated_lopo_display |
| SCIM-III | 27 | 27 / 0 | 24 / 3 | 3.991 points | 5.561 points | 70.37% | 19 / 8 | 51.52%–84.15% | 13.160 | 20.658 | 10.659 / 14.003 | simulated_lopo_display |
| 6MWT | 27 | 15 / 12 | 16 / 11 | 36.997 meters | 58.844 meters | 70.37% | 19 / 8 | 51.52%–84.15% | 73.765 | 210.306 | 48.631 / 83.964 | simulated_lopo_display |
| TUG | 27 | 15 / 12 | 16 / 11 | 12.308 seconds | 22.600 seconds | 66.67% | 18 / 9 | 47.82%–81.36% | 24.614 | 72.820 | 20.408 / 32.697 | simulated_lopo_display |
| WISCI-II | 27 | 27 / 0 | 24 / 3 | 1.926 ordinal_category | 3.496 ordinal_category | 66.67% | 18 / 9 | 47.82%–81.36% | 3.338 | 15.392 | 3.593 / 5.358 | simulated_lopo_display |
| MAS | 27 | 26 / 1 | 19 / 8 | 0.500 ordinal_category | 0.788 ordinal_category | 59.26% | 16 / 11 | 40.73%–75.49% | 1.295 | 2.873 | 0.556 / 0.839 | simulated_lopo_display |
| 10MWT | 27 | 15 / 12 | 16 / 11 | 0.122 m/s | 0.205 m/s | 66.67% | 18 / 9 | 47.82%–81.36% | 0.164 | 0.887 | 0.158 / 0.286 | simulated_lopo_display |

## Exact held-out calibration blockers

These reasons apply only to M2-6 measured evidence-gated calibration (all 7 outcomes have 0 / 0 scored measured forecasts). They do not remove the separately labeled `simulated` metrics above; individual numeric prototype forecasts are omitted from this publishing report.

| Outcome | Measured forecasts / unique patients | Eligible held-out cases | Unscored cases | Exact reason counts |
|---|---:|---:|---:|---|
| LEMS | 0 / 0 | 24 | 24 | `followup_target_source_last_result_carry_forward`: 3; `no_independent_prior_and_noise_evidence_configured`: 24 |
| SCIM-III | 0 / 0 | 24 | 24 | `followup_target_source_last_result_carry_forward`: 3; `no_independent_prior_and_noise_evidence_configured`: 24 |
| 6MWT | 0 / 0 | 5 | 5 | `followup_target_source_last_result_carry_forward`: 3; `followup_target_source_non_completion`: 8; `insufficient_history_for_holdout`: 11; `no_independent_prior_and_noise_evidence_configured`: 5 |
| TUG | 0 / 0 | 5 | 5 | `followup_target_source_last_result_carry_forward`: 3; `followup_target_source_non_completion`: 8; `insufficient_history_for_holdout`: 11; `no_independent_prior_and_noise_evidence_configured`: 5 |
| WISCI-II | 0 / 0 | 24 | 24 | `followup_target_source_last_result_carry_forward`: 3; `ordinal_model_not_implemented`: 24 |
| MAS | 0 / 0 | 15 | 15 | `followup_target_invalid`: 5; `followup_target_source_last_result_carry_forward`: 3; `insufficient_history_for_holdout`: 4; `ordinal_model_not_implemented`: 15 |
| 10MWT | 0 / 0 | 4 | 4 | `followup_target_source_last_result_carry_forward`: 3; `followup_target_source_non_completion`: 8; `insufficient_history_for_holdout`: 12; `no_independent_prior_and_noise_evidence_configured`: 4 |

## Source status quality layer

| Workbook-derived assessment status | Assessment-outcome cells |
|---|---:|
| Observed source values | 423 |
| Non-completion markers | 123 |
| Last-result carry-forward markers | 21 |
| Outlier-excluded markers | 0 |
| Missing source values | 0 |
| Observed/carry-forward value mapping mismatches | 2 |

- Two source-value mapping mismatches were excluded from evaluation; individual record identifiers and cell coordinates are omitted.
Non-completion, carried-forward, outlier-excluded, and missing source outcomes are ineligible for forecasting and evaluation. Observed workbook values are checked against the processed record; mismatches are excluded. The 10MWT source seconds are compared only after conversion to m/s and database precision rounding.


## Low precision and unavailable outcomes

- Wilson intervals and coverage estimates are low precision when the number of held-out forecasts is small.
- Evidence-gated M2-6 held-out calibration metrics remain not estimable where no independent prior/noise model or eligible held-out target exists. This does not suppress the separate, assumption-driven prototype forecast payload below.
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

## Numeric prototype forecasts (separate from M2-6 calibration)

Individual numeric prototype forecasts are omitted from this publishing report. They use explicit academic prototype assumptions and do not contribute to calibration metrics. The prototype uses categorical ordinal transition probabilities for MAS and WISCI-II, not Gaussian intervals.

The original detailed report is retained locally outside the publishing repository. No per-patient output payload is linked from this report.
