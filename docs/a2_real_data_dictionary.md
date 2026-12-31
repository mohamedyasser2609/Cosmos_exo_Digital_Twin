# A2 Real SCI Data Dictionary

This dictionary describes the acquired sources and the EXOSTIM normalized sidecar. It does not redefine the original trial dictionaries; cite and retain each source README/workbook when using its fields. Empty values remain empty. No aggregate values are expanded into records.

## Canonical EXOSTIM assessment rows

Output: `data/processed/real_sci/exostim_assessments.csv`
Source: `PUBLIC DATASET EXOSTIM_clean.xlsx`, Zenodo DOI [10.5281/zenodo.10995944](https://doi.org/10.5281/zenodo.10995944)

| Field | Type / units | Meaning and provenance |
|---|---|---|
| `patient_id` | pseudonymous string | Source subject code normalized to `EXOSTIM_Snn`; no identity mapping is available or created. |
| `condition` | category | Always `sci` for this source. Stroke cannot enter this reader. |
| `source_dataset` | string | Stable source key `zenodo_10995944_exostim_sci_rct`. |
| `intervention_group` | source category | Original workbook's `INTERVENTION` assignment (tSCS or sham label as recorded); not inferred from outcome changes. |
| `assessment_stage` | category | `baseline`, `interim` (post-intervention), or `followup`. |
| `timepoint_order` | integer | 0, 1, 2 in source stage order; an ordering index, not elapsed time. |
| `timepoint_label` | category | `pre_intervention`, `post_intervention`, or `one_month_followup`, based on source study metadata. |
| `time_since_baseline_days` | optional integer; blank | Exact day interval is not in the source and is not generated. |
| `target_field` | category | A2 target name listed below. |
| `raw_value` | number or blank | Source workbook value. For `walk_10m_speed_ms`, this is the measured 10MWT time in seconds. Other outcomes retain their source score/distance. |
| `raw_unit` | unit string | For 10MWT, `s`; for other outcomes, the same unit/category as `unit`. |
| `value` | number or blank | Source value after the documented 10MWT conversion; otherwise the original source score. |
| `unit` | unit/category | Outcome unit described in the next table. |
| `provenance` | `measured` / `calculated` | Direct source assessments use `measured`; 10MWT speed is `calculated` from measured time using `10 / seconds`. |
| `source_status` | category | Workbook-derived status: `observed`, `non_completion`, `last_result_carry_forward`, `outlier_excluded`, or `missing`. It is not inferred from numeric values. |
| `eligible_for_forecasting` | boolean string | `true` only for `observed` rows with a valid normalized value. Carried-forward and non-completion records are retained but are not new follow-up targets. |
| `source_file` | filename | Original workbook name. |
| `source_sha256` | 64-character hex | SHA-256 of the original workbook used to build the row. |
| `source_cell` | Excel cell coordinate | Direct workbook location for the source outcome cell. |

### EXOSTIM outcomes and source units

| `target_field` | Source assessment | `unit` | Score/data interpretation |
|---|---|---|---|
| `lems` | Lower Extremity Motor Score | points | ISNCSCI lower-extremity motor score, 0–50. |
| `scim_iii` | Spinal Cord Independence Measure III | points | Source SCIM III total; do not substitute SCIM mobility bands from another dataset. |
| `wisci_ii` | Walking Index for Spinal Cord Injury II | ordinal level | Ordinal walking-assistance level; not a continuous Gaussian target. |
| `walk_10m_speed_ms` | 10-Meter Walk Test | m/s | **Calculated** from source test time in seconds (`10 / raw_value`); nonpositive times do not yield a speed. |
| `walk_6m_dist_m` | 6-Minute Walk Test | m | Distance in meters. |
| `tug_sec` | Timed Up and Go | s | Duration in seconds. |
| `mas_score` | Modified Ashworth Scale | ordinal category | Preserve source category/coding; do not treat as a continuous interval scale without justification. |

The original workbook also contains patient characteristics (`AGE (years)`, `SEX`, `SCI LEVEL`, `AIS SCORE`, `TIME FROM INJURY (days)`, `AETIOLOGY`, `INTERVENTION`, `HEIGHT (m)`, `WEIGHT (Kg)`) and dynamometry measures for quadriceps/tibialis anterior. They are retained in the separate patient file rather than repeated as fabricated outcomes.

## EXOSTIM patient characteristics

Output: `data/processed/real_sci/exostim_patients.csv`

| Field | Source field | Meaning |
|---|---|---|
| `patient_id` | `SUBJECT` | Pseudonymous study code; normalized to `EXOSTIM_Snn`. |
| `condition` | derived from source cohort | `sci`. |
| `source_dataset` | source record | Zenodo dataset key. |
| `provenance` | source classification | `source_recorded_patient_characteristics`; characteristics are copied, not treated as outcome measurements. |
| `age_years` | `AGE (years)` | Age as recorded by the study. |
| `sex` | `SEX` | Source category, unchanged. |
| `injury_level` | `SCI LEVEL` | Neurological injury level as recorded. |
| `ais_grade` | `AIS SCORE` | Source AIS grade, unchanged. |
| `time_since_injury_days` | `TIME FROM INJURY (days)` | Source days value; no conversion or categorization applied. |
| `etiology` | `AETIOLOGY` | Source etiology category. |
| `intervention_group` | `INTERVENTION` | Original assigned intervention label. |
| `height_m` | `HEIGHT (m)` | Height in meters where supplied. |
| `weight_kg` | `WEIGHT (Kg)` | Weight in kilograms where supplied. |
| `source_file`, `source_sha256`, `source_row` | source workbook | Provenance to the original file and row. |

## Other acquired patient-level sources

### Institut Guttmann tSCS CSV

Original: `tSCS_dataset_tidy_v2.csv`, DOI [10.5281/zenodo.21930798](https://doi.org/10.5281/zenodo.21930798). The accompanying `tSCS_dataset_README.txt` is the authoritative data dictionary.

| Fields | Meaning / units |
|---|---|
| `subject_id` | Anonymous study code; 26 distinct participants. |
| `condition` | `control` (gait training alone) or `tSCS` (gait training plus 30 Hz multisegmental stimulation). |
| `timepoint` | `pre` or `post` for a 15-session block; no later follow-up. |
| `age_years`, `sex`, `tsi_months`, `nli`, `ais_grade` | Recorded demographics/injury characteristics; time since injury is months. |
| `walk_training`, `start_month` | Gait-training modality and month/year where recorded. `start_month` is not an exact assessment date. |
| `total_motor_score`, `lems` | ISNCSCI total motor score (0–100) and LEMS (0–50), points. |
| `hmax_uV`, `mmax_h_uV`, `hmax_mmax_ratio`, `h_latency_ms` | Soleus H-reflex amplitude (µV), M-wave amplitude (µV), ratio, and latency (ms). |
| `fwave_uV`, `mmax_f_uV`, `fwave_mmax_ratio`, `f_latency_ms`, `f_persistence_pct` | Abductor hallucis F-wave/M-wave values, ratios, latency (ms), and persistence (%). |
| `mas_left_*`, `mas_right_*` | Joint-level MAS categories (hip/knee/ankle, 0–4); means are derived in the source as labeled. |

The tidy file has 88 rows for 26 people across partial-crossover conditions and pre/post timepoints. Blank cells mean missing. Change scores are not source fields and must be calculated with explicit provenance if needed. The README reports lower paired n for neurophysiology and some motor scores.

### HNPT REHAB-IMMERSIVE patient workbook

Original: `PrePost_assessments_patients.xlsx`, DOI [10.5281/zenodo.24371659](https://doi.org/10.5281/zenodo.24371659). The adjacent README defines columns. Six SCI participants, T0/T1. These measures are genuine but upper-limb/cognitive/usability outcomes: physical Box and Block (blocks/min), Jebsen-Taylor task times (s), GRASSP, MoCA, BDI, FSS, and QUEST. Do not map them onto locomotor outcomes. Raw per-frame session records are explicitly not released.

## Aggregate-only and restricted sources

- The thoracic SCI workbook, DOI [10.5281/zenodo.14713156](https://doi.org/10.5281/zenodo.14713156), consists of 58 figure/source-data worksheets. The record's human n=15 and reported outcomes do not license construction of 15 patient rows; file-level IDs and per-person follow-up linkage were not found.
- PhysioNet SCAI-SCI Gait, DOI [10.13026/rjsm-p475](https://doi.org/10.13026/rjsm-p475), documents 240 participants and 300 gait trials. Clinical categorical bands and calculated trial-level gait parameters are defined by the PhysioNet dictionary. Access is credentialed with a DUA; the patient clinical table is not a set of dated repeated outcomes.

## Provenance values used in this pipeline

| Provenance | Meaning | Eligible as measured clinical target? |
|---|---|---|
| `measured` | Source-recorded clinical test/scale value at an `observed` source cell. | Yes, only with `source_status=observed` and a valid value. |
| `calculated` | A transparent transform from a recorded measurement (EXOSTIM 10MWT time to speed). | May be evaluated as a derived target; report it as calculated, not directly measured. |
| `published_aggregate` | Group-level summary or figure-derived value. | No patient-level training/evaluation. |
| `simulated` | Generated for software/simulation workflows. | Never evidence of clinical accuracy. |
| `source_recorded_patient_characteristics` | Demographic/injury/treatment attributes copied from the original source. | Covariates only; not outcome measurements. |

No field in these dictionaries should be inferred from aggregate tables, imputed from another patient, or silently changed to fit an A2 schema.
