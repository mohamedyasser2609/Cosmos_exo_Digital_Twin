# Track 5 Hardware ML Metrics & Evaluation (`M5-5`)

## 1. Purpose

This report documents the offline evaluation of Track 5 (`AI 3`) hardware models:
- **What the bearing benchmark tests:** Whether a Random Forest trained on vibration features can classify bearing condition (`Normal`, `IR` inner race, `B` ball, `OR` outer race) on a rotating-machinery test rig.
- **What it does not test:** It is a public industrial bearing test rig (Case Western Reserve University), **not** COSMOS Bionics exoskeleton hardware and **not** OEM actuator validation.

## 2. CWRU Bearing Dataset & Feature Pipeline

- **Files:** `161` `.mat` recordings across `4` classes (`Normal`, `IR`, `B`, `OR`).
- **Channel selection:** `FE` (fan-end accelerometer) for `12k_Fan_End_Bearing_Fault_Data` files, and `DE` (drive-end accelerometer) for `12k_Drive_End_Bearing_Fault_Data`, `48k_Drive_End_Bearing_Fault_Data`, and `Normal` files (matching each variable key to the file's numeric ID).
- **Sampling rate normalization:** Every `48 kHz` recording (`48k_Drive_End_Bearing_Fault_Data` and `Normal`) is downsampled to `12 kHz` with `scipy.signal.decimate(x, 4)` before windowing so all windows share the same duration and frequency axis.
- **Windowing:** Non-overlapping `2048`-sample windows at `12,000` Hz.
- **20 Extracted Features (`v1_envelope`):** `mean`, `std`, `rms`, `peak_to_peak`, `skewness`, `kurtosis`, `crest_factor`, `shape_factor`, `dominant_freq_hz`, `spectral_centroid_hz`, `spectral_entropy`, `energy_ratio_above_3khz`, `env_BPFO_1x`, `env_BPFO_2x`, `env_BPFI_1x`, `env_BPFI_2x`, `env_BSF_1x`, `env_BSF_2x`, `env_FTF_1x`, `env_FTF_2x`.

## 3. CWRU Bearing Classifier Results

### Split (a) - Stratified 80/20 by File

- **Macro-F1:** `0.9310`
- **Train / Test Totals:** `128` train files (`7123` windows) | `33` test files (`1859` windows)

| Class | Test Files | Test Windows | Precision | Recall | F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `Normal` | 1 | 59 | 1.0000 | 1.0000 | 1.0000 |
| `IR` | 8 | 473 | 1.0000 | 0.9302 | 0.9639 |
| `B` | 8 | 442 | 0.7351 | 0.9796 | 0.8400 |
| `OR` | 16 | 885 | 0.9883 | 0.8610 | 0.9203 |

**Confusion Matrix** (rows = true class, columns = predicted class):

| True \ Pred | `Normal` | `IR` | `B` | `OR` |
| :--- | ---: | ---: | ---: | ---: |
| `Normal` | 59 | 0 | 0 | 0 |
| `IR` | 0 | 440 | 33 | 0 |
| `B` | 0 | 0 | 433 | 9 |
| `OR` | 0 | 0 | 123 | 762 |

### Split (b) - Unseen Fault Size 0.014 in (Normal Split by File)

- **Macro-F1:** `0.5885`
- **Train / Test Totals:** `123` train files (`6864` windows) | `38` test files (`2118` windows)

| Class | Test Files | Test Windows | Precision | Recall | F1 |
| :--- | ---: | ---: | ---: | ---: | ---: |
| `Normal` | 1 | 59 | 0.9672 | 1.0000 | 0.9833 |
| `IR` | 12 | 643 | 1.0000 | 0.0140 | 0.0276 |
| `B` | 12 | 679 | 0.4502 | 0.9779 | 0.6165 |
| `OR` | 13 | 737 | 0.8307 | 0.6459 | 0.7267 |

**Confusion Matrix** (rows = true class, columns = predicted class):

| True \ Pred | `Normal` | `IR` | `B` | `OR` |
| :--- | ---: | ---: | ---: | ---: |
| `Normal` | 59 | 0 | 0 | 0 |
| `IR` | 0 | 9 | 550 | 84 |
| `B` | 2 | 0 | 664 | 13 |
| `OR` | 0 | 0 | 261 | 476 |

### Previous V0 Baseline (12 Time + FFT Features, Archived Reference)

- **Split (a) Macro-F1:** `0.9039`
- **Split (b) Macro-F1:** `0.5368` (unseen `0.014 in` inner-race `IR` F1: `0.0000`, `0.00`)

## 4. Limitations

- **Single `Normal` test file:** The `Normal` class has only `4` files total, so it was tested on a **single file** (`59` windows) in both Split (a) and Split (b).
- **Unseen fault size inner-race weakness:** In Split (b) (holding out fault size `0.014 in`), inner-race (`IR`) F1 is `0.0276` (improved from `0.00` in V0, but still very low).
- **Fault detection vs. fault naming:** The model separates faulty from healthy bearings well (`Normal` F1 `1.0000` in Split (a) and `0.9833` in Split (b)), but names the exact fault type poorly on an unseen bearing.
- **Untested mechanism hypothesis:** The likely reason (different physical bearing installations per fault size shifting vibration spectra) is a hypothesis that was not tested.
- **Small test set:** The `0.90` Macro-F1 target was reached (`0.9310`) on a small `33`-file test set.
- **Rig scope:** The classifier has not been shown to work outside the CWRU rig.

## 5. Joint Health Score (`M5-3`)

The Joint Health Score (`0-100%` per joint: `hip_l`, `hip_r`, `knee_l`, `knee_r`) combines three components read from `src/maintenance/motor_health.py`:
- **Wear (`IsolationForest` on `0-360 h` normal bench data):** weight `0.40` (`40%`)
- **Thermal margin (against `65.0 °C` limit):** weight `0.35` (`35%`)
- **Current margin (against `12.0 A` limit):** weight `0.25` (`25%`)

- **Peak-based scoring:** Evaluates the peak (`max`) temperature and current over a bout rather than the mean so transient thermal/current spikes are not hidden.
- **Safety ceiling:** Whenever peak temperature exceeds `65.0 °C`, peak current exceeds `12.0 A`, or an unsafe `error_code` is active, a safety ceiling caps the score into `Critical` (`< 40%`).
- **Validation status:** This score is a **demo heuristic calibrated on simulated bench data, not clinically validated**.

### Four Simulated 50 Hz Scenarios

| Scenario | Score (%) | Status | Wear (%) | Thermal (%) | Current (%) | Safety Ceiling |
| :--- | ---: | :--- | ---: | ---: | ---: | :---: |
| `normal` | 92.79 | Healthy | 81.97 | 100.00 | 100.00 | False |
| `asymmetry` | 92.79 | Healthy | 81.97 | 100.00 | 100.00 | False |
| `fatigue` | 92.79 | Healthy | 81.97 | 100.00 | 100.00 | False |
| `thermal` | 0.00 | Critical | 49.11 | 0.00 | 100.00 | True |

### Four Bench Degradation Segments (`data/simulated/actuator_degradation.csv`)

| Segment | Rows | Mean (%) | Min (%) | Max (%) | Fraction < 40% |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 0-360 h (normal fit) | 181 | 94.22 | 61.98 | 100.00 | 0.000 |
| 362-418 h (late normal) | 29 | 50.45 | 43.19 | 74.35 | 0.000 |
| 420-528 h (early wear / warning) | 55 | 37.41 | 29.76 | 43.84 | 0.709 |
| 530-598 h (critical wear) | 35 | 20.70 | 4.08 | 30.96 | 1.000 |

## 6. External checks (exploratory, not used to tune any model)

The following were **one-off exploratory runs on external datasets and are not reproducible from this repository** (the external files are not tracked in Git):

- **Paderborn K001 (healthy, 80 files, 64 kHz):** 10 files were resampled to 12 kHz and scored with the unchanged CWRU Random Forest; all 230 windows (10 of 10 files) were predicted as inner race instead of Normal.
- **NASA IMS second test, bearing 1 (run-to-failure with no per-file labels; stages chosen by position in the run and by RMS level, not by annotation):** 20 files per stage, 20 kHz downsampled to 12 kHz, 120 windows per stage. Early: 70.8% Normal, 29.2% outer race. Mid: 72.5% Normal, 27.5% outer race. A later stage where RMS had risen: 96.7% outer race. Last 20 files: 90% flagged faulty, but only 22.5% as outer race and 65% as ball.
- **Kaggle Electric Motor Temperature:** Not meaningful (a high-power traction motor running at 139 to 361 A, so every session scored 0 percent against the 12 A exoskeleton limit); not used.
- **Conclusion:** The classifier transfers inconsistently across rigs; these are single-bearing, single-run checks with limited sample size.

## 7. How to Reproduce

Run these commands from the repository root in Windows PowerShell:

```powershell
# 1. Retrain the CWRU bearing classifier and regenerate models/cwru_metrics.json
.\.venv\Scripts\python.exe src\maintenance\bearing_classifier.py

# 2. Regenerate this metrics report
.\.venv\Scripts\python.exe scripts\export_hardware_metrics.py

# 3. Run the full test suite
.\.venv\Scripts\python.exe -m pytest -q
```
