# CWRU Bearing Improvement Experiment

## Purpose
Evaluate whether fixed Hilbert-envelope features, training-time augmentation, and Paderborn training data improve leave-one-fault-size-out generalization over the baseline 12-feature Random Forest (`V0`), without tuning or modifying the deployed model.

## Protocol Summary
- **Folds:** Leave-one-fault-size-out on CWRU (`007`, `014`, `021`), split by `.mat` file before slicing 2,048-sample windows at 12 kHz (`028` stays in train). Normal test files: `97_Normal_0.mat` (`007`), `98_Normal_1.mat` (`014`), `99_Normal_2.mat` (`021`).
- **Model:** `RandomForestClassifier(n_estimators=200, class_weight='balanced', random_state=42)`.
- **Variants:** `V0` (12 base features), `V1` (`V0` + 8 envelope-spectrum features at 1x/2x `BPFO/BPFI/BSF/FTF`), `V2` (`V0` + training-time scale/noise augmentation), `V3` (`V0` + up to 1,000 Paderborn windows/class for `Normal`/`IR`/`OR`), `V4` (`V1 + V2 + V3`).
- **Improvement Rule:** Mean 4-class macro-F1 >= `V0 + 0.05` AND 99% paired file-level bootstrap CI (10,000 resamples) entirely above `0.0`.

## Results: 5 Variants x 3 Folds + Mean

| Variant | Fold 007 (4-cls / 3-cls) | Fold 014 (4-cls / 3-cls) | Fold 021 (4-cls / 3-cls) | Mean 4-class Macro-F1 | Mean 3-class Macro-F1 | Mean IR Recall |
| :--- | :---: | :---: | :---: | ---: | ---: | ---: |
| `V0` | 0.4945 / 0.4048 | 0.5337 / 0.3838 | 0.4146 / 0.2194 | **0.4809** | 0.3360 | 0.0854 |
| `V1` | 0.7525 / 0.7408 | 0.5926 / 0.4623 | 0.8110 / 0.7480 | **0.7187** | 0.6504 | 0.6660 |
| `V2` | 0.3589 / 0.4799 | 0.5361 / 0.3873 | 0.3463 / 0.1420 | **0.4138** | 0.3364 | 0.3944 |
| `V3` | 0.4927 / 0.4519 | 0.5272 / 0.3752 | 0.4654 / 0.2927 | **0.4951** | 0.3733 | 0.1345 |
| `V4` | 0.5487 / 0.7342 | 0.7462 / 0.6645 | 0.7552 / 0.6923 | **0.6834** | 0.6970 | 0.9101 |

## Mean Per-Class F1 (Across 3 Folds)

| Variant | Normal F1 | IR F1 | B F1 | OR F1 |
| :--- | ---: | ---: | ---: | ---: |
| `V0` | 0.9164 | 0.0904 | 0.4807 | 0.4361 |
| `V1` | 0.9250 | 0.5910 | 0.5923 | 0.7666 |
| `V2` | 0.6475 | 0.4166 | 0.2828 | 0.3083 |
| `V3` | 0.8619 | 0.1334 | 0.5275 | 0.4577 |
| `V4` | 0.6452 | 0.8945 | 0.4921 | 0.7018 |

## Paired Bootstrap (99% CI) & Verdict vs V0

| Variant | Delta Macro-F1 (4-cls) | Mean File Acc Diff | 99% Bootstrap CI | Verdict |
| :--- | ---: | ---: | :---: | :--- |
| `V1` | +0.2378 | +0.3297 | [+0.2436, +0.4193] | **improved** |
| `V2` | -0.0671 | -0.0540 | [-0.1377, +0.0329] | **no demonstrated improvement** |
| `V3` | +0.0142 | +0.0280 | [-0.0202, +0.0762] | **no demonstrated improvement** |
| `V4` | +0.2025 | +0.3334 | [+0.2226, +0.4435] | **improved** |

## Limitations
- Only 3 leave-one-fault-size-out folds (`007`, `014`, `021`) are available for 4-class evaluation.
- `Normal` is tested on a single file per fold (`97_Normal_0.mat`, `98_Normal_1.mat`, `99_Normal_2.mat`).
- 2,048-sample windows at 12 kHz give coarse raw frequency resolution (`12000 / 2048 = 5.86 Hz` per raw bin).
- Nominal load-speed fallback (`1797/1772/1750/1730 RPM`) was used for the 10 files without an `X*RPM` variable: `12k_Drive_End_Bearing_Fault_Data/B/028/3005_0.mat`, `12k_Drive_End_Bearing_Fault_Data/B/028/3006_1.mat`, `12k_Drive_End_Bearing_Fault_Data/B/028/3007_2.mat`, `12k_Drive_End_Bearing_Fault_Data/B/028/3008_3.mat`, `12k_Drive_End_Bearing_Fault_Data/IR/028/3001_0.mat`, `12k_Drive_End_Bearing_Fault_Data/IR/028/3002_1.mat`, `12k_Drive_End_Bearing_Fault_Data/IR/028/3003_2.mat`, `12k_Drive_End_Bearing_Fault_Data/IR/028/3004_3.mat`, `Normal/98_Normal_1.mat`, `Normal/99_Normal_2.mat`.
- Paderborn (`K001..K004`, `KA01/03/04/16`, `KI01/03/04/18`) comes from a different test rig and has no Ball (`B`) class.
- Four comparisons (`V1`–`V4` vs `V0`) are evaluated on one dataset.
- Exploratory only; no deployed model or `models/cwru_metrics.json` is changed.
