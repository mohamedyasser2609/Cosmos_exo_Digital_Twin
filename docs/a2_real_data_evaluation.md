# EXOSTIM Real-Data Evaluation Protocol and Results

## Scope and separation

This is a distinct, real-source evaluation; it does not replace the existing A2 forecast model or simulation workflow. Source: EXOSTIM RCT workbook, Zenodo DOI [10.5281/zenodo.10995944](https://doi.org/10.5281/zenodo.10995944). The original workbook is preserved and hashed in `data/raw/real_sci_acquired/provenance_registry.json`.

Only SCI observations with workbook source status `observed` and valid normalized values are eligible. `non_completion`, `last_result_carry_forward`, `outlier_excluded`, and missing rows are not scored as new observed targets. The 10MWT time is source-measured in seconds; speed is calculated as `10 / seconds` and is retained with `provenance=calculated`.

## Evaluation design

- Forecast origin: post-intervention assessment.
- Target: one-month follow-up (labeled `FU` by the source).
- Split: deterministic SHA-256 patient-level 80/20 split, seed `20261231`; 21 training patients and 6 held out.
- All assessments for one patient stay in that patient's partition; observed overlap is zero.
- Continuous benchmark: no-change baseline and training-set mean post→follow-up change stratified by the recorded intervention arm. Arm-specific changes are fit using training patients only.
- Ordinal outcomes (WISCI II and MAS): no-change exact-category accuracy and mean absolute category error only. No ordinal model was fitted.
- Confidence intervals: 2,000 patient bootstrap samples only when test n ≥ 10; none of the outcomes met that minimum.
- External validation: none. Calibration: not estimable. Subgroup analysis: not justified at this sample size.

## Results

| Outcome | Eligible pairs (patients) | Test patients | Horizon | No-change baseline | Training mean-change predictor | CI |
|---|---:|---:|---|---|---|---|
| LEMS | 24 | 5 | Post-intervention to 1-month FU | MAE 3.80; RMSE 4.45 points | MAE 2.12; RMSE 2.66 points | Not estimated; test n < 10 |
| SCIM III | 24 | 5 | Post-intervention to 1-month FU | MAE 5.00; RMSE 6.31 points | MAE 5.06; RMSE 5.86 points | Not estimated; test n < 10 |
| 10MWT speed | 13 | 3 | Post-intervention to 1-month FU | MAE 0.093; RMSE 0.109 m/s | MAE 0.108; RMSE 0.156 m/s | Not estimated; test n < 10 |
| 6MWT distance | 13 | 3 | Post-intervention to 1-month FU | MAE 30.38; RMSE 36.98 m | MAE 27.23; RMSE 29.24 m | Not estimated; test n < 10 |
| TUG | 13 | 3 | Post-intervention to 1-month FU | MAE 9.13; RMSE 10.75 s | MAE 8.90; RMSE 9.90 s | Not estimated; test n < 10 |
| WISCI II | 24 | 5 | Post-intervention to 1-month FU | Exact accuracy 0.40; mean absolute category error 3.40 | Not evaluated (ordinal model not implemented) | Not estimated; test n < 10 |
| MAS | 24 | 5 | Post-intervention to 1-month FU | Exact accuracy 0.80; mean absolute category error 0.20 | Not evaluated (ordinal model not implemented) | Not estimated; test n < 10 |

The full machine-readable output, including eligible training-pair counts, is `data/processed/real_sci/exostim_internal_evaluation.json`.

## Separate Institut Guttmann exploratory holdout

The Guttmann source was evaluated separately; it was not pooled with EXOSTIM. Its horizon is pre-to-post around a 15-session block, not a calendar-based or one-month follow-up. All 26 participants had a paired LEMS result in at least one condition, yielding 44 patient-condition pairs; 18 participants contributed both conditions. A deterministic patient-level split placed 20 people in training and 6 in test. The 33 training condition-pairs and 11 test condition-pairs remained grouped by patient. Metrics average within each patient's available condition-pairs first, so repeated conditions do not count as independent test patients.

| Outcome | Complete source pairs | Test patients (test condition-pairs) | Horizon | No-change baseline | Training mean-change predictor | CI |
|---|---:|---:|---|---|---|---|
| LEMS | 44 pairs / 26 patients | 6 (11) | Pre to post after 15-session block | MAE 1.67; RMSE 2.80 points | MAE 1.76; RMSE 2.28 points; condition-specific training means | Not estimated; test n < 10 |
| MAS joint categories | 264 joint-pairs / 26 patients | 6 (66 joint-pairs) | Pre to post after 15-session block | Exact category accuracy 79.2%; mean absolute category error 0.128 | Not evaluated (ordinal outcomes) | Not estimated; test n < 10 |

Guttmann's MAS category result uses the six source-recorded joint ratings, with patient-level weighting across that patient's conditions/joints. Its separate `mas_overall` field is a source-derived mean of ordinal ratings and was not treated as an A2-compatible measured score. These small, single-cohort results are exploratory only.

## Interpretation limits

These figures are observed-data internal holdout errors, **not** clinical validation. Test outcome samples are only 3–6 unique people and yield no defensible precision estimate. The one-cohort splits are sensitive to which small set of patients is held out; the training mean-change predictors are simple benchmarks, not established models. No accuracy, R², MAE, RMSE, or calibrated-interval claim is made for the existing simulated forecaster. Recorded intervention groups are retained separately in the mean-change benchmarks; no treatment-effect or clinical-effectiveness claim is inferred. EXOSTIM and Guttmann remain separate because cross-study identity overlap is unresolved.

## Reproduce

```powershell
python scripts\ingest_exostim_real_data.py
python scripts\evaluate_exostim_real_baseline.py
```

The evaluator checks patient isolation, source status, finite numeric values, and required provenance through `src/ai/a2_real_data.py`; it emits no per-patient output.
