# A2 Real Data Acquisition and Integration Plan

## Completed in this change

### Public files acquired

The acquisition script retrieved the following source files from official Zenodo content URLs, preserving the original bytes:

- EXOSTIM original clinical workbook, DOI `10.5281/zenodo.10995944`.
- Institut Guttmann tSCS original CSV and its README, DOI `10.5281/zenodo.21930798`.
- HNPT original patient pre/post workbook and README, DOI `10.5281/zenodo.24371659`.
- Thoracic SCI supplementary workbook, DOI `10.5281/zenodo.14713156` (retained as aggregate-only; not used as patient rows).

All four Zenodo records declare open access and CC BY 4.0. Files are stored under `data/raw/real_sci_acquired/zenodo_<record_id>/`. The acquisition script checks file size and Zenodo MD5 before an atomic write, refuses to overwrite an existing mismatch, computes SHA-256, and writes `data/raw/real_sci_acquired/provenance_registry.json`. The separate original downloads already present in the workspace were left untouched.

### Reproduce

From the repository root, with the project Python environment:

```powershell
python scripts\acquire_real_sci_datasets.py
python scripts\validate_real_sci_datasets.py
python scripts\ingest_exostim_real_data.py
python scripts\evaluate_exostim_real_baseline.py
```

The acquisition command is idempotent for a verified destination; it does not fetch private records, request approval, or bypass a DUA. It downloads only the selected source files needed for this discovery (not every control, code, or large biomechanics file in a record). The public source record remains authoritative for later versions and terms.

## Separate real-SCI ingestion

`scripts\ingest_exostim_real_data.py` reads the original EXOSTIM workbook and writes:

- `data/processed/real_sci/exostim_patients.csv` — one source-recorded row per SCI subject, with recorded age, sex, injury level, AIS, time since injury, etiology, intervention arm, height, and weight.
- `data/processed/real_sci/exostim_assessments.csv` — long-form patient × outcome × assessment-stage rows, retaining source status, source cell, original 10MWT seconds, calculated 10MWT speed, units, and source SHA-256.

The original XLSX is not modified. No visit date, elapsed days, missing value, or new measurement is imputed. The stage labels are limited to baseline, post-intervention, and one-month follow-up; the data do not establish exact calendar dates or exact day intervals. The copied 10MWT speed is explicitly `calculated`; original scale/test values retain `measured` provenance. Carried-forward and non-completion rows remain represented but have `eligible_for_forecasting=false`.

The strict reader in `src\ai\a2_real_data.py` accepts only the configured SCI source, validates provenance and row uniqueness, and provides a deterministic patient-level split. It refuses Stroke, simulated, published-aggregate, and unprovenanced records. The evaluation script assigns every record from one patient to the same partition, holds the one-month follow-up as the test target, and fits its mean-change benchmark separately by recorded intervention arm using training patients only.

## What is deliberately not integrated

- No new values are inserted into the existing SQLite database or `v_sci_*` views.
- No changes are made to the existing A2 forecasting model or simulation behavior.
- No tSCS, HNPT, aggregate, animal, or credentialed-access data are mixed into EXOSTIM.
- No group summaries or graph values are transformed into pretend patient rows.
- No result is represented as clinical validation or treatment effectiveness.
- No changes are made to `src\clinical\safety_rules.py` or AI4 safety filtering.

The separate path allows real-data analysis without altering the established simulation path. A future adapter into the SQLite A2 views should be a separately reviewed change after source harmonization, cohort decisions, and approval for any restricted collection.

## Restricted-source action plan

### PhysioNet SCAI-SCI Gait

1. Create/verify the required PhysioNet account and credentialing.
2. Submit the data-use agreement for the SCAI-SCI Gait release and have the investigator/institution accept the no-identification/no-linkage terms.
3. Confirm whether the proposed gait-feature work and local ethics/privacy review satisfy the current PhysioNet and institutional requirements.
4. Download the clinical table and dictionary first; defer multi-gigabyte biomechanics files unless the analysis needs them.
5. Keep this release separate from A2 outcome forecasts: one row per participant in the clinical table does not supply longitudinal follow-up targets.

No access attempt was made without authorization, and no SCAI files were acquired.

### FITBIR, SCIMS and NSCISC

1. Ask the relevant custodian for the specific SCI collection, dictionary, longitudinal schedule, patient count, source provenance, and permitted outcome fields.
2. Obtain the current application, institutional/ethics documentation, data-access committee decision, and DUA before receiving files.
3. Ask whether data sharing permits this project's intended research use and whether redistribution or derived-data retention is restricted.
4. Do not use any patient-level file before the access decision and provenance review.

The current portal-specific requirements must be confirmed directly with each custodian; no credentials or private patient data were requested or accessed in this task.

## Provenance and reproducibility contract

For every future source file:

1. Record the canonical source URL, DOI, exact record/version, retrieval date, license, custodian, approval/DUA state, file name/size, and SHA-256.
2. Preserve the source file byte-for-byte; never replace it with a cleaned or converted file.
3. Keep converted outputs in a separate processed-data directory and retain a direct source file/cell/row reference for every observation.
4. Mark each value as measured, calculated, published aggregate, or simulated; never use aggregate or simulated observations as measured targets.
5. Keep populations and cohorts separate. In particular, never combine SCI and Stroke.
6. Partition by patient before fitting any learned transform/model. Keep all visits, arms, and repeated measures for one patient in the same partition.
7. For longitudinal testing, use earlier visits as model inputs and a later recorded visit as the target; report only observed target values and the eligible patient count per outcome/horizon.
8. Treat a missing field as missing. Preserve status codes for non-completion, carried-forward values, and source exclusions.

## Legal / ethics checks

The public Zenodo files carry CC BY 4.0 and can be used in the project subject to attribution, license terms, and applicable institutional data-protection review. Public availability is not a license to identify participants, link records to identify people, or present the output as clinically validated. The PhysioNet SCAI-SCI release is not a public unrestricted download; it requires credentialed access and its DUA. FITBIR/SCIMS/NSCISC are not acquired and must follow custodian approval/DUA terms.

## Files and outputs

- Discovery and access review: `docs\a2_real_clinical_data_sources.md`
- Field meanings and units: `docs\a2_real_data_dictionary.md`
- Outcome support and limitations: `docs\a2_real_data_gap_analysis.md`
- Actual holdout results: `docs\a2_real_data_evaluation.md`
- Source hashes and acquisition lineage: `data\raw\real_sci_acquired\provenance_registry.json`
- Machine-readable structural checks: `data\processed\real_sci\validation_summary.json`
- Acquisition: `scripts\acquire_real_sci_datasets.py`
- Validation: `scripts\validate_real_sci_datasets.py`
- EXOSTIM normalization: `scripts\ingest_exostim_real_data.py`
- Isolated baseline evaluation: `scripts\evaluate_exostim_real_baseline.py`

Raw and processed patient-level files are local workspace data and are not committed or pushed by this change.
