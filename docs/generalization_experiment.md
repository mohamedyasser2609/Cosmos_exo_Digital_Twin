# Bearing Healthy-vs-Damaged Generalisation Experiment

## 1. Purpose

This exploratory experiment tests whether a Random Forest trained on vibration windows can distinguish **Healthy (`0`)** from **Damaged (`1`)** rolling bearings across different rigs (CWRU <-> Paderborn) and across unseen damage mechanisms within Paderborn (artificial -> real accelerated lifetime damage).

## 2. Protocol

# Bearing Generalisation Experiment Protocol

- **Target:** Healthy (`0`) versus Damaged (`1`).
  - **CWRU:** `Normal` is Healthy (`0`); `IR`, `B`, and `OR` are Damaged (`1`).
  - **Paderborn:** `K0xx` bearings (`K001`–`K004`) are Healthy (`0`); `KAxx` and `KIxx` bearings are Damaged (`1`). `KB` bearings are not used.
- **Signals:**
  - **CWRU:** Loaded with the existing functions in `src/maintenance/bearing_classifier.py` (`list_cwru_files`, `load_signal`, `make_windows`, `extract_features`).
  - **Paderborn:** Channel `Y[6]` (`"vibration_1"`), resampled to `12 kHz` with `scipy.signal.resample_poly(x, 3, 16)`, sliced into non-overlapping `2,048`-sample windows (`make_windows`), using **all** windows (no subsampling).
- **Model:** `RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42)`, identical to the CWRU model. No other model, no hyperparameter tuning, and one run per setting.
- **Feature Versions:**
  - **Version A (`12` features):** Original `12` features from `bearing_classifier.py` (`mean`, `std`, `rms`, `peak_to_peak`, `skewness`, `kurtosis`, `crest_factor`, `shape_factor`, `dominant_freq_hz`, `spectral_centroid_hz`, `spectral_entropy`, `energy_ratio_above_3khz`).
  - **Version B (`8` scale-independent features):** Z-score each window (subtract its mean, divide by its standard deviation) before extracting features, then drop `mean`, `std`, `rms`, and `peak_to_peak`, keeping the other `8` features (`skewness`, `kurtosis`, `crest_factor`, `shape_factor`, `dominant_freq_hz`, `spectral_centroid_hz`, `spectral_entropy`, `energy_ratio_above_3khz`).
- **Splits (the unit of splitting is always the whole bearing or the whole file, never a window):**
  - **S1 (CWRU -> Paderborn):** Train on all `161` CWRU files; test on all `12` Paderborn bearings.
  - **S2 (Paderborn -> CWRU):** Train on all `12` Paderborn bearings; test on all `161` CWRU files.
  - **S3 (Within Paderborn, bearing-disjoint, artificial -> real):** Train on `K001`, `K002`, `KA01`, `KA03`, `KI01`, `KI03`; test on `K003`, `K004`, `KA04`, `KA16`, `KI04`, `KI18`.
- **Metrics (for each of the 6 runs = 3 splits x 2 feature versions):**
  - Balanced accuracy, Healthy recall, Damaged recall, confusion matrix, and train/test window counts per class (plain accuracy is not reported as the headline).
  - Per-bearing table (for Paderborn test sets in S1 and S3) or per-fault-class table (for CWRU test set in S2): fraction of windows predicted Damaged (`1`).
- **Success Rule (fixed in advance):**
  - **"generalises"** if Healthy recall `>= 0.80` AND Damaged recall `>= 0.80` on the unseen test set; otherwise **"does not generalise yet"**.
- **Reporting:** Everything is reported, including failures.

## 3. Summary Results (6 Runs)

| Split | Features | Train Win (H / D) | Test Win (H / D) | Balanced Acc | Healthy Recall | Damaged Recall | Verdict |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `S1` (CWRU -> Paderborn) | `A` (12) | 206 / 8776 | 7368 / 14751 | 0.5225 | 0.0643 | 0.9807 | **does not generalise yet** |
| `S1` (CWRU -> Paderborn) | `B` (8) | 206 / 8776 | 7368 / 14751 | 0.5000 | 0.0000 | 1.0000 | **does not generalise yet** |
| `S2` (Paderborn -> CWRU) | `A` (12) | 7368 / 14751 | 206 / 8776 | 0.8820 | 0.9903 | 0.7737 | **does not generalise yet** |
| `S2` (Paderborn -> CWRU) | `B` (8) | 7368 / 14751 | 206 / 8776 | 0.6649 | 0.4563 | 0.8735 | **does not generalise yet** |
| `S3` (Paderborn Artificial -> Real) | `A` (12) | 3685 / 7385 | 3683 / 7366 | 0.8710 | 0.8537 | 0.8884 | **generalises** |
| `S3` (Paderborn Artificial -> Real) | `B` (8) | 3685 / 7385 | 3683 / 7366 | 0.5958 | 0.7342 | 0.4574 | **does not generalise yet** |

## 4. Confusion Matrices & Per-Bearing / Per-Class Breakdowns

### S1 · Feature Version A (`does not generalise yet`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 474 | 6894 |
| `Damaged (1)` | 285 | 14466 |

| Bearing | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `K001` | Healthy | 1840 | 1840 | 1.0000 |
| `K002` | Healthy | 1845 | 1831 | 0.9924 |
| `K003` | Healthy | 1843 | 1843 | 1.0000 |
| `K004` | Healthy | 1840 | 1380 | 0.7500 |
| `KA01` | Damaged | 1844 | 1844 | 1.0000 |
| `KA03` | Damaged | 1856 | 1856 | 1.0000 |
| `KA04` | Damaged | 1841 | 1841 | 1.0000 |
| `KA16` | Damaged | 1841 | 1841 | 1.0000 |
| `KI01` | Damaged | 1840 | 1840 | 1.0000 |
| `KI03` | Damaged | 1845 | 1560 | 0.8455 |
| `KI04` | Damaged | 1841 | 1841 | 1.0000 |
| `KI18` | Damaged | 1843 | 1843 | 1.0000 |

### S1 · Feature Version B (`does not generalise yet`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 0 | 7368 |
| `Damaged (1)` | 0 | 14751 |

| Bearing | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `K001` | Healthy | 1840 | 1840 | 1.0000 |
| `K002` | Healthy | 1845 | 1845 | 1.0000 |
| `K003` | Healthy | 1843 | 1843 | 1.0000 |
| `K004` | Healthy | 1840 | 1840 | 1.0000 |
| `KA01` | Damaged | 1844 | 1844 | 1.0000 |
| `KA03` | Damaged | 1856 | 1856 | 1.0000 |
| `KA04` | Damaged | 1841 | 1841 | 1.0000 |
| `KA16` | Damaged | 1841 | 1841 | 1.0000 |
| `KI01` | Damaged | 1840 | 1840 | 1.0000 |
| `KI03` | Damaged | 1845 | 1845 | 1.0000 |
| `KI04` | Damaged | 1841 | 1841 | 1.0000 |
| `KI18` | Damaged | 1843 | 1843 | 1.0000 |

### S2 · Feature Version A (`does not generalise yet`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 204 | 2 |
| `Damaged (1)` | 1986 | 6790 |

| Fault Class | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `B` | Damaged | 2268 | 1408 | 0.6208 |
| `IR` | Damaged | 2235 | 2000 | 0.8949 |
| `Normal` | Healthy | 206 | 2 | 0.0097 |
| `OR` | Damaged | 4273 | 3382 | 0.7915 |

### S2 · Feature Version B (`does not generalise yet`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 94 | 112 |
| `Damaged (1)` | 1110 | 7666 |

| Fault Class | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `B` | Damaged | 2268 | 1644 | 0.7249 |
| `IR` | Damaged | 2235 | 2132 | 0.9539 |
| `Normal` | Healthy | 206 | 112 | 0.5437 |
| `OR` | Damaged | 4273 | 3890 | 0.9104 |

### S3 · Feature Version A (`generalises`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 3144 | 539 |
| `Damaged (1)` | 822 | 6544 |

| Bearing | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `K003` | Healthy | 1843 | 0 | 0.0000 |
| `K004` | Healthy | 1840 | 539 | 0.2929 |
| `KA04` | Damaged | 1841 | 1841 | 1.0000 |
| `KA16` | Damaged | 1841 | 1841 | 1.0000 |
| `KI04` | Damaged | 1841 | 1339 | 0.7273 |
| `KI18` | Damaged | 1843 | 1523 | 0.8264 |

### S3 · Feature Version B (`does not generalise yet`)

| True \ Pred | `Healthy (0)` | `Damaged (1)` |
| :--- | ---: | ---: |
| `Healthy (0)` | 2704 | 979 |
| `Damaged (1)` | 3997 | 3369 |

| Bearing | True Label | Windows | Pred Damaged | Fraction Pred Damaged |
| :--- | :--- | ---: | ---: | ---: |
| `K003` | Healthy | 1843 | 0 | 0.0000 |
| `K004` | Healthy | 1840 | 979 | 0.5321 |
| `KA04` | Damaged | 1841 | 480 | 0.2607 |
| `KA16` | Damaged | 1841 | 833 | 0.4525 |
| `KI04` | Damaged | 1841 | 1248 | 0.6779 |
| `KI18` | Damaged | 1843 | 808 | 0.4384 |

## 5. Limitations

- Only `4` bearings per class exist in the downloaded Paderborn subset (`K001`–`K004`, `KA01/03/04/16`, `KI01/03/04/18`).
- Only `2` healthy bearings per side are available in Split `S3` (`K001`–`K002` in train, `K003`–`K004` in test).
- CWRU has only `4` healthy (`Normal`) files.
- Rotational speeds differ between rigs (Paderborn `900` and `1500` rpm vs. CWRU about `1730` to `1797` rpm), which may affect frequency features, and this was not tested.
- Results are from a single fixed random seed (`random_state=42`).
- This experiment is exploratory and is not used to change any deployed model.
