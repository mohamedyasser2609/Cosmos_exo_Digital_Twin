# CWRU Bearing Improvement Experiment Protocol

**Status:** Fixed before running the experiment (do not modify after running).  
**Scope:** Exploratory evaluation only. Nothing from this experiment modifies `src/maintenance/bearing_classifier.py`, any deployed model, or `models/cwru_metrics.json`.

---

## 1. Source of Defect Frequencies & Nominal Motor Speeds

### Defect Frequencies
Source: Case Western Reserve University (CWRU) Bearing Data Center — Bearing Information  
Exact URL: `https://engineering.case.edu/bearingdatacenter/bearing-information`

**Drive end bearing: `6205-2RS JEM SKF`, deep groove ball bearing**  
Defect frequencies (multiple of running speed in Hz):

| Inner Ring (`BPFI`) | Outer Ring (`BPFO`) | Cage Train (`FTF`) | Rolling Element (`BSF`) |
| ---: | ---: | ---: | ---: |
| `5.4152` | `3.5848` | `0.39828` | `4.7135` |

**Fan end bearing: `6203-2RS JEM SKF`, deep groove ball bearing**  
Defect frequencies (multiple of running speed in Hz):

| Inner Ring (`BPFI`) | Outer Ring (`BPFO`) | Cage Train (`FTF`) | Rolling Element (`BSF`) |
| ---: | ---: | ---: | ---: |
| `4.9469` | `3.0530` | `0.3817` | `3.9874` |

### Nominal Motor Speeds (0 to 3 HP)
Source: Case Western Reserve University (CWRU) Bearing Data Center — Normal Baseline Data (`https://engineering.case.edu/bearingdatacenter/normal-baseline-data`) and 12k Drive End Bearing Fault Data (`https://engineering.case.edu/bearingdatacenter/12k-drive-end-bearing-fault-data`):

| Motor Load (HP) | Approx. Motor Speed (RPM) |
| ---: | ---: |
| `0` | `1797` |
| `1` | `1772` |
| `2` | `1750` |
| `3` | `1730` |

---

## 2. Folds (Split by File Before Windowing)

Three leave-one-fault-size-out folds over CWRU:
- **Fold `0.007` (`007`):** Test = all `007` files across all channel groups (`12k_Drive_End`, `12k_Fan_End`, `48k_Drive_End`) + `97_Normal_0.mat`. Train = all `014`, `021`, `028` files + `98_Normal_1.mat`, `99_Normal_2.mat`, `100_Normal_3.mat`.
- **Fold `0.014` (`014`):** Test = all `014` files across all channel groups + `98_Normal_1.mat`. Train = all `007`, `021`, `028` files + `97_Normal_0.mat`, `99_Normal_2.mat`, `100_Normal_3.mat`.
- **Fold `0.021` (`021`):** Test = all `021` files across all channel groups + `99_Normal_2.mat`. Train = all `007`, `014`, `028` files + `97_Normal_0.mat`, `98_Normal_1.mat`, `100_Normal_3.mat`.

Every split is strictly file-disjoint before slicing 2,048-sample non-overlapping windows at 12 kHz (`load_signal`, `make_windows` imported unchanged from `src/maintenance/bearing_classifier.py`).

---

## 3. Model

For all variants and all folds, without hyperparameter tuning:
`RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42)`

---

## 4. Variants

- **`V0` (Baseline):** The original 12 features from `extract_features()` in `src/maintenance/bearing_classifier.py`.
- **`V1` (Baseline + 8 Envelope Features):** `V0` plus 8 fixed envelope-spectrum features per 2,048-sample window at 12 kHz:
  1. Band-pass filter `2000` to `5000` Hz (Butterworth order 4, `filtfilt`).
  2. Hilbert envelope (`np.abs(hilbert(...))`), subtract the mean.
  3. Multiply by a Hann window, zero-pad to `N = 8192`, compute `rfft` magnitude squared (`psd_env`).
  4. Shaft speed in Hz = file's `X*RPM` variable divided by `60`; if no `RPM` variable exists in the `.mat` file, use the nominal speed from Section 1 (`0->1797`, `1->1772`, `2->1750`, `3->1730` RPM) from the load suffix in the filename.
  5. Bearing factors: `6205-2RS` for `12k_Drive_End_Bearing_Fault_Data`, `48k_Drive_End_Bearing_Fault_Data`, and `Normal` files; `6203-2RS` for `12k_Fan_End_Bearing_Fault_Data` files.
  6. For each of `BPFO`, `BPFI`, `BSF`, `FTF`, take `1x` and `2x` multiples of `factor * shaft_hz` (8 features total). Feature value = sum of `psd_env` within `[f_center - hw, f_center + hw]` where `hw = max(0.03 * f_center, df)` (`df = 12000 / 8192` Hz), divided by total `psd_env` from `5` Hz to `1000` Hz.
  7. Band, half-width, and harmonics are fixed and not varied.
- **`V2` (Training-Time Augmentation):** `V0` with training-time augmentation only (applied to training windows before feature extraction; test windows are never augmented): random amplitude scale in `[0.5, 2.0]` and additive Gaussian noise at `[20, 40]` dB SNR with a fixed random seed.
- **`V3` (CWRU + Paderborn Training Data):** `V0` plus extra training windows from Paderborn (`D:\Documents\COSMOS PROJECT\data`): `K001..K004` as `Normal`, `KA01/KA03/KA04/KA16` as `OR`, `KI01/KI03/KI04/KI18` as `IR`; channel `Y[6]`; `resample_poly(x, 3, 16)` to 12 kHz; at most `1,000` windows per class using a fixed seed. Paderborn is training only (never in test). Paderborn has no Ball (`B`) class.
- **`V4` (Combined):** `V1 + V2 + V3` (envelope features on CWRU + Paderborn training windows, with training-time augmentation on training windows only; test windows unaugmented).

---

## 5. Metrics & Pre-Registered Improvement Rule

**Metrics per variant and fold (plus 3-fold mean):**
- Primary: Macro-F1 over all 4 classes (`Normal`, `IR`, `B`, `OR`)
- Secondary: Macro-F1 over `IR`, `B`, `OR` only (because `Normal` has only 1 test file per fold)
- Per-class F1 (`Normal`, `IR`, `B`, `OR`), `IR` recall, and test file & window counts per class

**Improvement Rule (fixed in advance):**
A variant `Vk` (`V1..V4`) counts as an improvement over `V0` **only if**:
1. Its mean primary macro-F1 over the 3 folds is at least `0.05` higher than `V0`'s mean primary macro-F1 (`mean_f1(Vk) - mean_f1(V0) >= 0.05`), **AND**
2. The 99% bootstrap confidence interval (`10,000` paired resamples of test files with fixed seed, pooled across all 3 folds, where each test file's score is the fraction of that file's windows classified correctly) of the mean paired per-file accuracy difference `(Vk - V0)` is **entirely above zero** (`ci_99_low > 0.0`).

Otherwise, the verdict is **`"no demonstrated improvement"`**. (Four comparisons are made against `V0`, which is why the interval is 99%.)
