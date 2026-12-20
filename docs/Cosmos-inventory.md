# Cosmos file guide

Main 3cbecc3 · 1023 tracked files · A2 3e7c8bb · 62 branch changes

![Workflow](Cosmos-map.svg)

Inventory based on main 3cbecc3 and A2 branch 3e7c8bb. The current main contains the data pipeline, gait features and Unity bridge, maintenance models, safety rules, diagnosis support, BM25 and clinical copilot, and a four-tab Streamlit cockpit. The separate A2 branch adds forecasting and plan-comparison functionality.

Start with EXOSTIM_S01 profile, assessments and sessions, then load the SCI patient through src/ui/data_access.py. Inspect measured outcomes and provenance. The trial checkpoints do not contain continuous joint-angle logs. The 42 SCI profiles include 27 measured and 15 simulated cases.

Use src/gait/telemetry_features.py and unity_bridge.py for gait metrics and replay. The database frames belong to SIM_P001; its prototype telemetry is simulated. The named scenario CSVs provide independent simulated examples through src/maintenance/load_scenarios.py. Treat hardware thresholds and CWRU scores as demonstration and benchmark outputs.

Clinical workflow: check_patient → filter_safe_plans; analyze_clinical_patterns uses available measurements and research evidence. RAG chunks and retriever support generate_clinical_report and ask_clinical_copilot. Review sources, missing patient signals and citation verification before clinical interpretation.

Run the cockpit with streamlit run src/ui/app.py once dependencies are installed. It has four tabs and uses patient-scoped data access; the recovery tab displays MCID changes and prior bands. The separate A2 service requires integration for forecasting and ranking, and clinical sign-off persistence, shared API contracts and full end-to-end validation remain to be verified. The map indicates intended module dependencies, including components that are separately callable.

Before rebuilding, resolve the fixed roots in the four original scripts and use a staging copy. Prepare synthetic inputs and literature, build evidence, ingest base data, prepare SCI views, rebuild RAG. Ingestion deletes the target DB. The evidence builder rewrites the archive. Keep missing large sources and provenance explicit.

Use v0.2 paper collection as the current workflow, retaining useful v0.1 query coverage. The 614 XML files include two historical papers. The 2,030-row SQL research view and 1,769-row paper CSV use different filters.

A2 comparison at 3e7c8bb: 62 changed or added paths relative to its merge base with main. Review integration guide, prototype assumptions, output coverage and tests. Preserve evidence gating and separate held-out cohort evaluation from single-patient runtime. Compare overlaps in safety rules and tests before merging A2.

## Orientation

### ./

Project entry points and build settings. Begin with README.md.

- [.gitignore](<../.gitignore>) — Excludes caches, environments and large downloads. Consult before diagnosing missing raw files or committing rebuilt indexes.

- [DATA_DICTIONARY_AND_USAGE.md](<../DATA_DICTIONARY_AND_USAGE.md>) — Look up dataset meanings and field conventions before joining source tables. Compare with schema.sql for stored types.

- [README.md](<../README.md>) — Start here for the SCI goal, team assignments and proposed architecture. Check each milestone against the source tree.

### docs/

Team plans and history. Compare milestones with code.

- [docs/AGENT_CONTEXT.md](<../docs/AGENT_CONTEXT.md>) — Technical handoff with demo IDs, parser quirks and import examples. Verify historical counts against SQLite.

- [docs/CHAT_HISTORY_README.md](<../docs/CHAT_HISTORY_README.md>) — Trace earlier scope and design decisions. Check current code before adopting a historical proposal.

- [docs/TEAM_TASKS_README.md](<../docs/TEAM_TASKS_README.md>) — Use the six tracks and acceptance criteria to assign work. Start integration with shared contracts and single-patient access.

- [docs/demo_cases.md](<../docs/demo_cases.md>) — Audited SCI showcase patients and expected demo behavior. Use to select cases and acknowledge limitations.

- [pyproject.toml](<../pyproject.toml>) — Pytest project configuration. Check the separate runtime dependencies before running tests.

### src/

Importable Python modules for rules and retrieval.

- [src/__init__.py](<../src/__init__.py>) — Marks src as a Python package. Use module imports from the project root.

## Source data

### data/raw/

External source datasets. Check availability before rebuilding.

- [data/raw/DATASET_ACCESS_GUIDE.md](<../data/raw/DATASET_ACCESS_GUIDE.md>) — Find archive names, expected locations and team access instructions. Compare the local inventory before rebuilding.

### data/raw/biomech_georgia_tech/

Container for the local PhysioNet gait subset.

### data/raw/biomech_georgia_tech/physionet_gaitndd/

Pair subject metadata with time series for comparison gait records.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/RECORDS](<../data/raw/biomech_georgia_tech/physionet_gaitndd/RECORDS>) — Source record list. Compare against local .ts stems to identify which recordings are actually present.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als1.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als1.hea>) — als1 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als1.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als1.ts>) — als1 · 194 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als10.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als10.hea>) — als10 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als10.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als10.ts>) — als10 · 246 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als11.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als11.hea>) — als11 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als11.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als11.ts>) — als11 · 229 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als12.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als12.hea>) — als12 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als12.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als12.ts>) — als12 · 122 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als13.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als13.hea>) — als13 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als13.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als13.ts>) — als13 · 183 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als2.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als2.hea>) — als2 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als2.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als2.ts>) — als2 · 242 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als3.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als3.hea>) — als3 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als3.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als3.ts>) — als3 · 215 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als4.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als4.hea>) — als4 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als4.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als4.ts>) — als4 · 135 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als5.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als5.hea>) — als5 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als5.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als5.ts>) — als5 · 205 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als6.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als6.hea>) — als6 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als6.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als6.ts>) — als6 · 176 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als7.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als7.hea>) — als7 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als7.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als7.ts>) — als7 · 159 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als8.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als8.hea>) — als8 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als8.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als8.ts>) — als8 · 232 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als9.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als9.hea>) — als9 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/als9.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/als9.ts>) — als9 · 212 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control1.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control1.hea>) — control1 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control1.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control1.ts>) — control1 · 259 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control10.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control10.hea>) — control10 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control10.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control10.ts>) — control10 · 277 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control11.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control11.hea>) — control11 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control11.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control11.ts>) — control11 · 269 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control12.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control12.hea>) — control12 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control12.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control12.ts>) — control12 · 244 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control13.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control13.hea>) — control13 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control13.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control13.ts>) — control13 · 251 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control14.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control14.hea>) — control14 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control14.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control14.ts>) — control14 · 249 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control15.hea](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control15.hea>) — control15 recording header. Check sampling and left/right channel references. The importer uses .ts instead of raw waveforms.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/control15.ts](<../data/raw/biomech_georgia_tech/physionet_gaitndd/control15.ts>) — control15 · 198 timing rows. The importer derives gait measures from this series using subject-description.txt.

- [data/raw/biomech_georgia_tech/physionet_gaitndd/subject-description.txt](<../data/raw/biomech_georgia_tech/physionet_gaitndd/subject-description.txt>) — Subject group and characteristics. The importer matches the first column to .ts names. Check original group because it stores ALS under healthy_control too.

### data/raw/sci_rct_zenodo_10995944/

Source for the measured SCI cohort.

- [data/raw/sci_rct_zenodo_10995944/PUBLIC DATASET EXOSTIM_clean.xlsx](<../data/raw/sci_rct_zenodo_10995944/PUBLIC DATASET EXOSTIM_clean.xlsx>) — Measured SCI trial workbook. prepare_sci_active.py reads the first sheet for baseline, post and follow-up. Preserve non-completion status when reviewing the 138.6-second sentinel. Sheets — CLINICAL DATA, MEPs DATA

### data/raw/sci_scai_physionet/

Reserved for a separately acquired SCI dataset.

- [data/raw/sci_scai_physionet/.gitkeep](<../data/raw/sci_scai_physionet/.gitkeep>) — Empty placeholder preserving the destination for a separate download. No observations are available here.

### data/raw/stroke_fullbody_figshare/

Reserved for separately acquired stroke motion data.

- [data/raw/stroke_fullbody_figshare/.gitkeep](<../data/raw/stroke_fullbody_figshare/.gitkeep>) — Empty placeholder preserving the destination for a separate download. No observations are available here.

### data/raw/stroke_imu_zenodo/

Stroke wearable recordings retained outside the SCI views.

- [data/raw/stroke_imu_zenodo/folder_structure-simple.pdf](<../data/raw/stroke_imu_zenodo/folder_structure-simple.pdf>) — Dataset layout reference. Use it to locate IMU subjects, visits and processed foot files.

### data/raw/stroke_imu_zenodo/processed/

Source archive nesting. The importer expects both processed levels.

### data/raw/stroke_imu_zenodo/processed/processed/

Source archive nesting. The importer expects both processed levels.

### data/raw/stroke_imu_zenodo/processed/processed/imu0001/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/

Visit measurements for imu0001. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/aggregate_params.csv>) — imu0001/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/left_foot_aggregate_params.csv>) — imu0001/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/left_foot_core_params.csv>) — imu0001/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 45 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/right_foot_aggregate_params.csv>) — imu0001/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit1/right_foot_core_params.csv>) — imu0001/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 45 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/

Visit measurements for imu0001. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/aggregate_params.csv>) — imu0001/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/left_foot_aggregate_params.csv>) — imu0001/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/left_foot_core_params.csv>) — imu0001/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 61 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/right_foot_aggregate_params.csv>) — imu0001/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0001/visit2/right_foot_core_params.csv>) — imu0001/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 59 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0002/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/

Visit measurements for imu0002. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/aggregate_params.csv>) — imu0002/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/left_foot_aggregate_params.csv>) — imu0002/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/left_foot_core_params.csv>) — imu0002/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 114 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/right_foot_aggregate_params.csv>) — imu0002/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit1/right_foot_core_params.csv>) — imu0002/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 105 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/

Visit measurements for imu0002. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/aggregate_params.csv>) — imu0002/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/left_foot_aggregate_params.csv>) — imu0002/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/left_foot_core_params.csv>) — imu0002/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 89 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/right_foot_aggregate_params.csv>) — imu0002/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0002/visit2/right_foot_core_params.csv>) — imu0002/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 90 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0003/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/

Visit measurements for imu0003. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/aggregate_params.csv>) — imu0003/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/left_foot_aggregate_params.csv>) — imu0003/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/left_foot_core_params.csv>) — imu0003/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 97 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/right_foot_aggregate_params.csv>) — imu0003/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit1/right_foot_core_params.csv>) — imu0003/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 100 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/

Visit measurements for imu0003. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/aggregate_params.csv>) — imu0003/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/left_foot_aggregate_params.csv>) — imu0003/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/left_foot_core_params.csv>) — imu0003/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 105 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/right_foot_aggregate_params.csv>) — imu0003/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0003/visit2/right_foot_core_params.csv>) — imu0003/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 106 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0006/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/

Visit measurements for imu0006. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/aggregate_params.csv>) — imu0006/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/left_foot_aggregate_params.csv>) — imu0006/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/left_foot_core_params.csv>) — imu0006/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 116 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/right_foot_aggregate_params.csv>) — imu0006/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit1/right_foot_core_params.csv>) — imu0006/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 102 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/

Visit measurements for imu0006. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/aggregate_params.csv>) — imu0006/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/left_foot_aggregate_params.csv>) — imu0006/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/left_foot_core_params.csv>) — imu0006/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 163 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/right_foot_aggregate_params.csv>) — imu0006/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0006/visit2/right_foot_core_params.csv>) — imu0006/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 156 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0007/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/

Visit measurements for imu0007. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/aggregate_params.csv>) — imu0007/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/left_foot_aggregate_params.csv>) — imu0007/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/left_foot_core_params.csv>) — imu0007/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 95 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/right_foot_aggregate_params.csv>) — imu0007/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit1/right_foot_core_params.csv>) — imu0007/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 96 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/

Visit measurements for imu0007. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/aggregate_params.csv>) — imu0007/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/left_foot_aggregate_params.csv>) — imu0007/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/left_foot_core_params.csv>) — imu0007/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 106 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/right_foot_aggregate_params.csv>) — imu0007/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0007/visit2/right_foot_core_params.csv>) — imu0007/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 114 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0008/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/

Visit measurements for imu0008. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/aggregate_params.csv>) — imu0008/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/left_foot_aggregate_params.csv>) — imu0008/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/left_foot_core_params.csv>) — imu0008/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 100 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/right_foot_aggregate_params.csv>) — imu0008/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit1/right_foot_core_params.csv>) — imu0008/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 90 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/

Visit measurements for imu0008. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/aggregate_params.csv>) — imu0008/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/left_foot_aggregate_params.csv>) — imu0008/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/left_foot_core_params.csv>) — imu0008/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 67 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/right_foot_aggregate_params.csv>) — imu0008/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0008/visit2/right_foot_core_params.csv>) — imu0008/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 62 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0009/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/

Visit measurements for imu0009. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/aggregate_params.csv>) — imu0009/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/left_foot_aggregate_params.csv>) — imu0009/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/left_foot_core_params.csv>) — imu0009/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 97 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/right_foot_aggregate_params.csv>) — imu0009/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit1/right_foot_core_params.csv>) — imu0009/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 103 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/

Visit measurements for imu0009. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/aggregate_params.csv>) — imu0009/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/left_foot_aggregate_params.csv>) — imu0009/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/left_foot_core_params.csv>) — imu0009/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 130 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/right_foot_aggregate_params.csv>) — imu0009/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0009/visit2/right_foot_core_params.csv>) — imu0009/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 131 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0011/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/

Visit measurements for imu0011. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/aggregate_params.csv>) — imu0011/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/left_foot_aggregate_params.csv>) — imu0011/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/left_foot_core_params.csv>) — imu0011/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 97 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/right_foot_aggregate_params.csv>) — imu0011/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit1/right_foot_core_params.csv>) — imu0011/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 120 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/

Visit measurements for imu0011. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/aggregate_params.csv>) — imu0011/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/left_foot_aggregate_params.csv>) — imu0011/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/left_foot_core_params.csv>) — imu0011/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 98 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/right_foot_aggregate_params.csv>) — imu0011/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0011/visit2/right_foot_core_params.csv>) — imu0011/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 109 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0012/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/

Visit measurements for imu0012. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/aggregate_params.csv>) — imu0012/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/left_foot_aggregate_params.csv>) — imu0012/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/left_foot_core_params.csv>) — imu0012/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 156 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/right_foot_aggregate_params.csv>) — imu0012/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit1/right_foot_core_params.csv>) — imu0012/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 157 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/

Visit measurements for imu0012. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/aggregate_params.csv>) — imu0012/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/left_foot_aggregate_params.csv>) — imu0012/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/left_foot_core_params.csv>) — imu0012/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 142 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/right_foot_aggregate_params.csv>) — imu0012/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0012/visit2/right_foot_core_params.csv>) — imu0012/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 127 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0013/

Stroke IMU subject. Compare the two visits.

### data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/

Visit measurements for imu0013. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/aggregate_params.csv>) — imu0013/visit1 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/left_foot_aggregate_params.csv>) — imu0013/visit1 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/left_foot_core_params.csv>) — imu0013/visit1 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 69 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/right_foot_aggregate_params.csv>) — imu0013/visit1 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit1/right_foot_core_params.csv>) — imu0013/visit1 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 73 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/

Visit measurements for imu0013. Inspect both feet together.

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/aggregate_params.csv>) — imu0013/visit2 · both feet · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/left_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/left_foot_aggregate_params.csv>) — imu0013/visit2 · left · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/left_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/left_foot_core_params.csv>) — imu0013/visit2 · left · Individual strides. The importer skips outliers and summarizes speed, length and stance. 118 rows · stride_index, timestamp, stride_length, clearance, stride_time …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/right_foot_aggregate_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/right_foot_aggregate_params.csv>) — imu0013/visit2 · right · Summary statistics. Cross-check the averages against the stride records. 1 rows · stride_length_avg, clearance_avg, stride_time_avg, swing_time_avg, stance_time_avg …

- [data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/right_foot_core_params.csv](<../data/raw/stroke_imu_zenodo/processed/processed/imu0013/visit2/right_foot_core_params.csv>) — imu0013/visit2 · right · Individual strides. The importer skips outliers and summarizes speed, length and stance. 128 rows · stride_index, timestamp, stride_length, clearance, stride_time …

### data/simulated/

Synthetic development inputs for database ingestion.

- [data/simulated/actuator_degradation.csv](<../data/simulated/actuator_degradation.csv>) — Synthetic bench readings by operating hour, including heat, current, vibration and fault labels. Follow these into maintenance_events for hardware experiments. 300 rows · event_id, device_id, timestamp_sec, operating_hours, signal_source …

- [data/simulated/cosmos_telemetry.csv](<../data/simulated/cosmos_telemetry.csv>) — Simulated joint angles, pressure, current, heat and fault codes at 50 Hz. Group by session_id and sort by timestamp_sec. Only SIM_P001 has frames here. 2400 rows · telemetry_id, session_id, patient_id, timestamp_sec, robot_hip_angle_l_deg …

- [data/simulated/longitudinal_assessments.csv](<../data/simulated/longitudinal_assessments.csv>) — Synthetic outcome checkpoints. Match patient and assessment stage to clinical_assessments for progression tests. 90 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/simulated/longitudinal_patient_profiles.csv](<../data/simulated/longitudinal_patient_profiles.csv>) — Synthetic cohort definitions. Load before sessions and select SCI IDs SIM_P016 through SIM_P030 for Phase 1. 30 rows · patient_id, condition, age, sex, height_cm …

- [data/simulated/longitudinal_sessions.csv](<../data/simulated/longitudinal_sessions.csv>) — Synthetic treatment history. Join by patient_id and order by session_number to reconstruct individual timelines. 480 rows · session_id, patient_id, session_number, session_date, duration_min …

### papers/data/

Reference gait spreadsheets separate from the literature index.

- [papers/data/MATdatafiles_description_v1.3_LST.xlsx](<../papers/data/MATdatafiles_description_v1.3_LST.xlsx>) — MAT dataset description. Use to interpret variables if the separate gait arrays are obtained. Sheets — MAT data Struct, Stride normalized data

- [papers/data/NrStrides.xlsx](<../papers/data/NrStrides.xlsx>) — Stride counts for the gait reference material. Check recording coverage before choosing a reference trial. Sheets — Sheet1

- [scripts/generate_simulated_data.py](<../scripts/generate_simulated_data.py>) — Creates the synthetic cohort, per-patient exports, telemetry and wear series. Run in a staging copy before base ingestion.

## Literature

- [knowledge/evidence_table.csv](<../knowledge/evidence_table.csv>) — Extracted intervention, outcome and effect candidates. prepare_sci_active.py filters this table. Verify extraction against the original paper. 624 rows · uid, doi, year, journal, journal_quartile …

- [knowledge/evidence_table.json](<../knowledge/evidence_table.json>) — Structured evidence export for programmatic inspection. Regenerate with its CSV counterpart to keep records aligned.

### papers/

Research acquisition, journal selection and paper metadata.

- [papers/README.md](<../papers/README.md>) — Guide to papers. Check expected exports and selection criteria against the files below.

- [papers/archive_2005_2015_q1q2.csv](<../papers/archive_2005_2015_q1q2.csv>) — Older papers retained for historical review. Preserve a copy before running the year filter on already filtered data. 119 rows · uid, doi, pmid, pmcid, title …

- [papers/collect_papers.py](<../papers/collect_papers.py>) — Original v0.1 API collector. Review its Europe PMC and OpenAlex queries when restoring coverage. Keep its outputs separate from curated metadata.

- [papers/core_papers.csv](<../papers/core_papers.csv>) — Shortlist based on publication type and query tags. Start manual evidence review here and check each study design. 2128 rows · uid, doi, pmid, pmcid, title …

- [papers/expand_and_filter_q1q2.py](<../papers/expand_and_filter_q1q2.py>) — v0.2 loads existing metadata, adds queries, deduplicates, checks SJR and synchronizes XML. Use a staging copy because it can remove files.

### papers/fulltext/

JATS articles. Match each filename to fulltext_path before indexing.

- [papers/fulltext/PMC10024861.xml](<../papers/fulltext/PMC10024861.xml>) — Robust walking control of a lower limb rehabilitation exoskeleton coupled with a musculoskeletal model via deep reinforcement learning. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01147-2 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10025461.xml](<../papers/fulltext/PMC10025461.xml>) — Markerless motion tracking to quantify behavioral changes during robot-assisted gait training: A validation study. • 2023 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2023.1155542 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10036220.xml](<../papers/fulltext/PMC10036220.xml>) — Robotic-Assisted Gait Training (RAGT) in Stroke Rehabilitation: A Pilot Study. • 2023 · Q1 · other · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2023.100255 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10037786.xml](<../papers/fulltext/PMC10037786.xml>) — Technology Assisted Rehabilitation Patient Perception Questionnaire (TARPP-Q): development and implementation of an instrument to evaluate patients' perception during training. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01146-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10039497.xml](<../papers/fulltext/PMC10039497.xml>) — Exoskeleton-based training improves walking independence in incomplete spinal cord injury patients: results from a randomized controlled trial. • 2023 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01158-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10046548.xml](<../papers/fulltext/PMC10046548.xml>) — Does Music Therapy Improve Gait after Traumatic Brain Injury and Spinal Cord Injury? A Mini Systematic Review and Meta-Analysis. • 2023 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci13030522 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10057915.xml](<../papers/fulltext/PMC10057915.xml>) — Use of Lower Limb Exoskeletons as an Assessment Tool for Human Motor Performance: A Systematic Review. • 2023 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s23063032 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10076722.xml](<../papers/fulltext/PMC10076722.xml>) — A systematic review: Virtual-reality-based techniques for human exercises and health improvement. • 2023 · Q1 · meta-analysis/systematic review · Frontiers in public health · 10.3389/fpubh.2023.1143947 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10091314.xml](<../papers/fulltext/PMC10091314.xml>) — Multicentric investigation on the safety, feasibility and usability of the ABLE lower-limb robotic exoskeleton for individuals with spinal cord injury: a framework towards the standardisation of clinical evaluations. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01165-0 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10091329.xml](<../papers/fulltext/PMC10091329.xml>) — A case study of percutaneous epidural stimulation to enable motor control in two men after spinal cord injury. • 2023 · Q1 · other · Nature communications · 10.1038/s41467-023-37845-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10106590.xml](<../papers/fulltext/PMC10106590.xml>) — Comparative efficacy of gait training for balance outcomes in patients with stroke: A systematic review and network meta-analysis. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2023.1093779 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10111693.xml](<../papers/fulltext/PMC10111693.xml>) — Satisfaction analysis of overground gait exoskeletons in people with neurological pathology. a systematic review. • 2023 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01161-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10127119.xml](<../papers/fulltext/PMC10127119.xml>) — Robotic rehabilitation therapy using Hybrid Assistive Limb (HAL) for patients with spinal cord lesions: a narrative review. • 2023 · Q1 · other · North American Spine Society journal · 10.1016/j.xnsj.2023.100209 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10136719.xml](<../papers/fulltext/PMC10136719.xml>) — Feasibility of an Intelligent Algorithm Based on an Assist-as-Needed Controller for a Robot-Aided Gait Trainer (Lokomat) in Neurological Disorders: A Longitudinal Pilot Study. • 2023 · Q2 · other · Brain sciences · 10.3390/brainsci13040612 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10137235.xml](<../papers/fulltext/PMC10137235.xml>) — Neurophysiological and Clinical Effects of Upper Limb Robot-Assisted Rehabilitation on Motor Recovery in Patients with Subacute Stroke: A Multicenter Randomized Controlled Trial Study Protocol. • 2023 · Q2 · RCT · Brain sciences · 10.3390/brainsci13040700 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10142511.xml](<../papers/fulltext/PMC10142511.xml>) — Effects of Virtual Reality on the Limb Motor Function, Balance, Gait, and Daily Function of Patients with Stroke: Systematic Review. • 2023 · Q2 · meta-analysis/systematic review · Medicina (Kaunas, Lithuania) · 10.3390/medicina59040813 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10148551.xml](<../papers/fulltext/PMC10148551.xml>) — Gait training with a wearable powered robot during stroke rehabilitation: a randomized parallel-group trial. • 2023 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01168-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10149024.xml](<../papers/fulltext/PMC10149024.xml>) — Data-driven characterization of walking after a spinal cord injury using inertial sensors. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01178-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10160081.xml](<../papers/fulltext/PMC10160081.xml>) — Exercise with a wearable hip-assist robot improved physical function and walking efficiency in older adults. • 2023 · Q1 · other · Scientific reports · 10.1038/s41598-023-32335-8 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10164515.xml](<../papers/fulltext/PMC10164515.xml>) — Feasibility and Usability of a Robot-Assisted Complex Upper and Lower Limb Rehabilitation System in Patients with Stroke: A Pilot Study. • 2023 · Q1 · other · Annals of rehabilitation medicine · 10.5535/arm.23017 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10164524.xml](<../papers/fulltext/PMC10164524.xml>) — Virtual reality-based gait rehabilitation intervention for stroke individuals: a scoping review. • 2023 · Q2 · other · Journal of exercise rehabilitation · 10.12965/jer.2346114.057 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10178257.xml](<../papers/fulltext/PMC10178257.xml>) — Gait Training with Functional Electrical Stimulation Improves Mobility in People Post-Stroke. • 2023 · Q1 · RCT · International journal of environmental research and public health · 10.3390/ijerph20095728 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10179520.xml](<../papers/fulltext/PMC10179520.xml>) — Rehabilitation of Gait and Balance in Cerebral Palsy: A Scoping Review on the Use of Robotics with Biomechanical Implications. • 2023 · Q2 · other · Journal of clinical medicine · 10.3390/jcm12093278 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10215135.xml](<../papers/fulltext/PMC10215135.xml>) — Therapeutic Effects of Robotic-Exoskeleton-Assisted Gait Rehabilitation and Predictive Factors of Significant Improvements in Stroke Patients: A Randomized Controlled Trial. • 2023 · Q2 · RCT · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering10050585 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10216369.xml](<../papers/fulltext/PMC10216369.xml>) — Gait Recovery in Spinal Cord Injury: A Systematic Review with Metanalysis Involving New Rehabilitative Technologies. • 2023 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci13050703 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10238910.xml](<../papers/fulltext/PMC10238910.xml>) — Mobile and wearable technologies for the analysis of Ten Meter Walk Test: A concise systematic review. • 2023 · Q1 · meta-analysis/systematic review · Heliyon · 10.1016/j.heliyon.2023.e16599 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10248244.xml](<../papers/fulltext/PMC10248244.xml>) — Evidence-based management and motor rehabilitation of cerebral palsy children and adolescents: a systematic review. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2023.1171224 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10249611.xml](<../papers/fulltext/PMC10249611.xml>) — Lower extremity robotic exoskeleton devices for overground ambulation recovery in acquired brain injury-A review. • 2023 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2023.1014616 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10252491.xml](<../papers/fulltext/PMC10252491.xml>) — Impact of Robotic-Assisted Gait Training in Subacute Spinal Cord Injury Patients on Outcome Measure. • 2023 · Q2 · other · Diagnostics (Basel, Switzerland) · 10.3390/diagnostics13111966 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10283166.xml](<../papers/fulltext/PMC10283166.xml>) — Within- and between-therapist agreement on personalized parameters for robot-assisted gait therapy: the challenge of adjusting robotic assistance. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01176-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10285061.xml](<../papers/fulltext/PMC10285061.xml>) — Long-term effects of the gait treatment using a wearable cyborg hybrid assistive limb in a patient with spinal and bulbar muscular atrophy: a case report with 5 years of follow-up. • 2023 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2023.1143820 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10291847.xml](<../papers/fulltext/PMC10291847.xml>) — A systematic review of the determinants of implementation of a locomotor training program using a powered exoskeleton for individuals with a spinal cord injury. • 2023 · Q1 · meta-analysis/systematic review · Clinical rehabilitation · 10.1177/02692155231164092 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10295999.xml](<../papers/fulltext/PMC10295999.xml>) — The Application of Soft Robotic Gloves in Stroke Patients: A Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2023 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci13060900 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10314454.xml](<../papers/fulltext/PMC10314454.xml>) — Acupuncture for gait disturbance of patients with subacute and chronic stroke: a systematic review and meta-analysis protocol. • 2023 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2023-071590 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10314463.xml](<../papers/fulltext/PMC10314463.xml>) — Ankle-targeted exosuit resistance increases paretic propulsion in people post-stroke. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01204-w • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10326393.xml](<../papers/fulltext/PMC10326393.xml>) — Influence of Robot-Assisted Gait Training on Lower-Limb Muscle Activity in Patients With Stroke: Comparison With Conventional Gait Training. • 2023 · Q1 · other · Annals of rehabilitation medicine · 10.5535/arm.22147 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10327556.xml](<../papers/fulltext/PMC10327556.xml>) — Balance and gait in progressive supranuclear palsy: a narrative review of objective metrics and exercise interventions. • 2023 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2023.1212185 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10346672.xml](<../papers/fulltext/PMC10346672.xml>) — Effect of Music Based Therapy Rhythmic Auditory Stimulation (RAS) Using Wearable Device in Rehabilitation of Neurological Patients: A Systematic Review. • 2023 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s23135933 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10350518.xml](<../papers/fulltext/PMC10350518.xml>) — Review of adaptive control for stroke lower limb exoskeleton rehabilitation robot based on motion intention recognition. • 2023 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2023.1186175 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10351300.xml](<../papers/fulltext/PMC10351300.xml>) — Motor and autonomic concomitant health improvements with neuromodulation and exercise (MACHINE) training: a randomised controlled trial in individuals with spinal cord injury. • 2023 · Q1 · RCT · BMJ open · 10.1136/bmjopen-2022-070544 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10354142.xml](<../papers/fulltext/PMC10354142.xml>) — mHealth Impact on Gait and Dynamic Balance Outcomes in Neurorehabilitation: Systematic Review and Meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · Journal of medical systems · 10.1007/s10916-023-01963-y • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10355131.xml](<../papers/fulltext/PMC10355131.xml>) — Enhanced Rehabilitation Outcomes of Robotic-Assisted Gait Training with EksoNR Lower Extremity Exoskeleton in 19 Stroke Patients. • 2023 · Q2 · other · Medical science monitor : international medical journal of experimental and clinical research · 10.12659/msm.940511 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10361304.xml](<../papers/fulltext/PMC10361304.xml>) — Advances on mechanical designs for assistive ankle-foot orthoses. • 2023 · Q1 · other · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2023.1188685 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10368956.xml](<../papers/fulltext/PMC10368956.xml>) — The advantages of artificial intelligence-based gait assessment in detecting, predicting, and managing Parkinson's disease. • 2023 · Q1 · other · Frontiers in aging neuroscience · 10.3389/fnagi.2023.1191378 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10400781.xml](<../papers/fulltext/PMC10400781.xml>) — A review of combined neuromodulation and physical therapy interventions for enhanced neurorehabilitation. • 2023 · Q1 · other · Frontiers in human neuroscience · 10.3389/fnhum.2023.1151218 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10401799.xml](<../papers/fulltext/PMC10401799.xml>) — Utilization of overground exoskeleton gait training during inpatient rehabilitation: a descriptive analysis. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01220-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10418390.xml](<../papers/fulltext/PMC10418390.xml>) — Assistive Technology Involving Postural Control and Gait Performance for Adults with Stroke: A Systematic Review and Meta-Analysis. • 2023 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare11152225 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10451271.xml](<../papers/fulltext/PMC10451271.xml>) — Neural Plasticity Changes Induced by Motor Robotic Rehabilitation in Stroke Patients: The Contribution of Functional Neuroimaging. • 2023 · Q2 · other · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering10080990 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10464347.xml](<../papers/fulltext/PMC10464347.xml>) — Vestibular rehabilitation therapy on balance and gait in patients after stroke: a systematic review and meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · BMC medicine · 10.1186/s12916-023-03029-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10474762.xml](<../papers/fulltext/PMC10474762.xml>) — Effects of a soft robotic exosuit on the quality and speed of overground walking depends on walking ability after stroke. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01231-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10478336.xml](<../papers/fulltext/PMC10478336.xml>) — Effects of soft robotic exosuit on ambulation ability in stroke patients: a systematic review. • 2023 · Q1 · meta-analysis/systematic review · Biomedical engineering online · 10.1186/s12938-023-01150-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10482434.xml](<../papers/fulltext/PMC10482434.xml>) — The effect of robot-assisted gait training for patients with spinal cord injury: a systematic review and meta-analysis. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neuroscience · 10.3389/fnins.2023.1252651 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10496243.xml](<../papers/fulltext/PMC10496243.xml>) — Cost-effectiveness analysis of robot-assisted gait training in patients with bilateral spastic cerebral palsy. • 2023 · Q2 · other · Cost effectiveness and resource allocation : C/E · 10.1186/s12962-023-00475-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10503387.xml](<../papers/fulltext/PMC10503387.xml>) — Effect of exoskeleton robot-assisted training on gait function in chronic stroke survivors: a systematic review of randomised controlled trials. • 2023 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2023-074481 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10515081.xml](<../papers/fulltext/PMC10515081.xml>) — Assessing walking ability using a robotic gait trainer: opportunities and limitations of assist-as-needed control in spinal cord injury. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01226-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10533792.xml](<../papers/fulltext/PMC10533792.xml>) — Effect of robotic-assisted gait training on gait and motor function in spinal cord injury: a protocol of a systematic review with meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2022-070675 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10537628.xml](<../papers/fulltext/PMC10537628.xml>) — The Application of Wearable Sensors and Machine Learning Algorithms in Rehabilitation Training: A Systematic Review. • 2023 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s23187667 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10542412.xml](<../papers/fulltext/PMC10542412.xml>) — A rehabilitative approach beyond the acute stroke event: a scoping review about functional recovery perspectives in the chronic hemiplegic patient. • 2023 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2023.1234205 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10552424.xml](<../papers/fulltext/PMC10552424.xml>) — Feasibility and outcomes of supplemental gait training by robotic and conventional means in acute stroke rehabilitation. • 2023 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01243-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10570202.xml](<../papers/fulltext/PMC10570202.xml>) — Systematic review and network meta-analysis of robot-assisted gait training on lower limb function in patients with cerebral palsy. • 2023 · Q1 · meta-analysis/systematic review · Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology · 10.1007/s10072-023-06964-w • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10575211.xml](<../papers/fulltext/PMC10575211.xml>) — The Effect of Using a Rehabilitation Robot for Patients with Post-Coronavirus Disease (COVID-19) Fatigue Syndrome. • 2023 · Q1 · RCT · Sensors (Basel, Switzerland) · 10.3390/s23198120 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10583355.xml](<../papers/fulltext/PMC10583355.xml>) — A qualitative study to elicit user requirements for lower limb wearable exoskeletons for gait rehabilitation in spinal cord injury. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01264-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10589508.xml](<../papers/fulltext/PMC10589508.xml>) — End-effector lower limb robot-assisted gait training effects in subacute stroke patients: A randomized controlled pilot trial. • 2023 · Q2 · RCT · Medicine · 10.1097/md.0000000000035568 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10604078.xml](<../papers/fulltext/PMC10604078.xml>) — Prediction of Gait Kinematics and Kinetics: A Systematic Review of EMG and EEG Signal Use and Their Contribution to Prediction Accuracy. • 2023 · Q2 · meta-analysis/systematic review · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering10101162 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10606667.xml](<../papers/fulltext/PMC10606667.xml>) — Rehabilitation Technologies for Chronic Conditions: Will We Sink or Swim? • 2023 · Q1 · other · Healthcare (Basel, Switzerland) · 10.3390/healthcare11202751 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10629136.xml](<../papers/fulltext/PMC10629136.xml>) — Effects of high-intensity gait training with and without soft robotic exosuits in people post-stroke: a development-of-concept pilot crossover trial. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01267-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10653323.xml](<../papers/fulltext/PMC10653323.xml>) — The effect of balance and gait training on specific balance abilities of survivors with stroke: a systematic review and network meta-analysis. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2023.1234017 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10654913.xml](<../papers/fulltext/PMC10654913.xml>) — Mirror therapy combined with neuromuscular electrical stimulation for poststroke lower extremity motor function recovery: a systematic review and meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-023-47272-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10655429.xml](<../papers/fulltext/PMC10655429.xml>) — Effects of overground gait training assisted by a wearable exoskeleton in patients with Parkinson's disease. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-023-01280-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10673427.xml](<../papers/fulltext/PMC10673427.xml>) — Ankle and Foot Arthroplasty and Prosthesis: A Review on the Current and Upcoming State of Designs and Manufacturing. • 2023 · Q2 · other · Micromachines · 10.3390/mi14112081 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10687139.xml](<../papers/fulltext/PMC10687139.xml>) — Auditory attention measured by EEG in neurological populations: systematic review of literature and meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-023-47597-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10703891.xml](<../papers/fulltext/PMC10703891.xml>) — Cortico-muscular connectivity is modulated by passive and active Lokomat-assisted Gait. • 2023 · Q1 · other · Scientific reports · 10.1038/s41598-023-48072-x • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10706181.xml](<../papers/fulltext/PMC10706181.xml>) — Robot-Aided Motion Analysis in Neurorehabilitation: Benefits and Challenges. • 2023 · Q2 · other · Diagnostics (Basel, Switzerland) · 10.3390/diagnostics13233561 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10706871.xml](<../papers/fulltext/PMC10706871.xml>) — The Impact of Machine Learning and Robot-Assisted Gait Training on Spinal Cord Injury: A Systematic Review and Meta-Analysis. • 2023 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm12237230 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10708691.xml](<../papers/fulltext/PMC10708691.xml>) — Transcranial Direct Current Stimulation in the Treatment of Gait Disturbance in Post-Stroke Patients: An Overview of Systematic Reviews. • 2023 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s23239301 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10730677.xml](<../papers/fulltext/PMC10730677.xml>) — The effect of the Lokomat ® robotic-orthosis system on lower extremity rehabilitation in patients with stroke: a systematic review and meta-analysis. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2023.1260652 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10739305.xml](<../papers/fulltext/PMC10739305.xml>) — A systematic review on functional electrical stimulation based rehabilitation systems for upper limb post-stroke recovery. • 2023 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2023.1272992 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10740274.xml](<../papers/fulltext/PMC10740274.xml>) — Cortico-cortical stimulation and robot-assisted therapy (CCS and RAT) for upper limb recovery after stroke: study protocol for a randomised controlled trial. • 2023 · Q2 · RCT · Trials · 10.1186/s13063-023-07849-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10740927.xml](<../papers/fulltext/PMC10740927.xml>) — fNIRS-EEG BCIs for Motor Rehabilitation: A Review. • 2023 · Q2 · other · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering10121393 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10762955.xml](<../papers/fulltext/PMC10762955.xml>) — Cycling using functional electrical stimulation therapy to improve motor function and activity in post-stroke individuals in early subacute phase: a systematic review with meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Biomedical engineering online · 10.1186/s12938-023-01195-8 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10780020.xml](<../papers/fulltext/PMC10780020.xml>) — Effects of Immersive Virtual Reality on Upper-Extremity Stroke Rehabilitation: A Systematic Review with Meta-Analysis. • 2023 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm13010146 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10781370.xml](<../papers/fulltext/PMC10781370.xml>) — Human-Robot Joint Misalignment, Physical Interaction, and Gait Kinematic Assessment in Ankle-Foot Orthoses. • 2023 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24010246 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10799403.xml](<../papers/fulltext/PMC10799403.xml>) — Powered single hip joint exoskeletons for gait rehabilitation: a systematic review and Meta-analysis. • 2024 · Q2 · meta-analysis/systematic review · BMC musculoskeletal disorders · 10.1186/s12891-024-07189-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10799424.xml](<../papers/fulltext/PMC10799424.xml>) — The effects of rhythmic auditory stimulation on functional ambulation after stroke: a systematic review. • 2024 · Q1 · meta-analysis/systematic review · BMC complementary medicine and therapies · 10.1186/s12906-023-04310-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10813858.xml](<../papers/fulltext/PMC10813858.xml>) — Effectiveness of Partial Body Weight-Supported Treadmill Training on Various Outcomes in Different Contexts among Children and Adolescents with Cerebral Palsy: A Systematic Review and Meta-Analysis. • 2023 · Q1 · meta-analysis/systematic review · Children (Basel, Switzerland) · 10.3390/children11010009 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10836287.xml](<../papers/fulltext/PMC10836287.xml>) — Exploring the efficacy of virtual reality-based rehabilitation in stroke: a narrative review of current evidence. • 2023 · Q1 · other · Annals of medicine · 10.1080/07853890.2023.2285907 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10851848.xml](<../papers/fulltext/PMC10851848.xml>) — Uptake of Technology for Neurorehabilitation in Clinical Practice: A Scoping Review. • 2024 · Q1 · other · Physical therapy · 10.1093/ptj/pzad140 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10853410.xml](<../papers/fulltext/PMC10853410.xml>) — Optimizing lower limb rehabilitation: the intersection of machine learning and rehabilitative robotics. • 2024 · Q2 · other · Frontiers in rehabilitation sciences · 10.3389/fresc.2024.1246773 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10873320.xml](<../papers/fulltext/PMC10873320.xml>) — Therapeutic effect of knee extension exercise with single-joint hybrid assistive limb following total knee arthroplasty: a prospective, randomized controlled trial. • 2024 · Q1 · RCT · Scientific reports · 10.1038/s41598-024-53891-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10886543.xml](<../papers/fulltext/PMC10886543.xml>) — Improving Outcomes in People with Spinal Cord Injury: Encouraging Results from a Multidisciplinary Advanced Rehabilitation Pathway. • 2024 · Q2 · other · Brain sciences · 10.3390/brainsci14020140 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10888564.xml](<../papers/fulltext/PMC10888564.xml>) — Effectiveness of Body Weight-Supported Gait Training on Gait and Balance for Motor-Incomplete Spinal Cord Injuries: A Systematic Review with Meta-Analysis. • 2024 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm13041105 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10888628.xml](<../papers/fulltext/PMC10888628.xml>) — Brain Plasticity in Patients with Spinal Cord Injuries: A Systematic Review. • 2024 · Q1 · meta-analysis/systematic review · International journal of molecular sciences · 10.3390/ijms25042224 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10889415.xml](<../papers/fulltext/PMC10889415.xml>) — Epidural Spinal Cord Stimulation for Spinal Cord Injury in Humans: A Systematic Review. • 2024 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm13041090 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10889575.xml](<../papers/fulltext/PMC10889575.xml>) — The effect of moderate and vigorous aerobic exercise training on the cognitive and walking ability among stroke patients during different periods: A systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0298339 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10891044.xml](<../papers/fulltext/PMC10891044.xml>) — Simultaneous high-definition transcranial direct current stimulation and robot-assisted gait training in stroke patients. • 2024 · Q1 · RCT · Scientific reports · 10.1038/s41598-024-53482-6 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10918848.xml](<../papers/fulltext/PMC10918848.xml>) — Design and motion control of exoskeleton robot for paralyzed lower limb rehabilitation. • 2024 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2024.1355052 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10932333.xml](<../papers/fulltext/PMC10932333.xml>) — Current Trends in Gait Rehabilitation for Stroke Survivors: A Scoping Review of Randomized Controlled Trials. • 2024 · Q2 · RCT · Journal of clinical medicine · 10.3390/jcm13051358 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10954296.xml](<../papers/fulltext/PMC10954296.xml>) — Therapeutic robots for post-stroke rehabilitation. • 2024 · Q1 · other · Medical review (2021) · 10.1515/mr-2023-0054 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10967170.xml](<../papers/fulltext/PMC10967170.xml>) — The effects of visual skills training on cognitive and executive functions in stroke patients: a systematic review with meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01338-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10971291.xml](<../papers/fulltext/PMC10971291.xml>) — Economic Cost of Rehabilitation with Robotic and Virtual Reality Systems in People with Neurological Disorders: A Systematic Review. • 2024 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm13061531 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10976852.xml](<../papers/fulltext/PMC10976852.xml>) — Enhancing walking efficiency of adolescents with neurological impairments using an exosuit for ambulatory activities of daily living. • 2024 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2024.1335733 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC10988973.xml](<../papers/fulltext/PMC10988973.xml>) — NSF DARE-Transforming modeling in neurorehabilitation: Four threads for catalyzing progress. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01324-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11000807.xml](<../papers/fulltext/PMC11000807.xml>) — Modulations in neural pathways excitability post transcutaneous spinal cord stimulation among individuals with spinal cord injury: a systematic review. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neuroscience · 10.3389/fnins.2024.1372222 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11014060.xml](<../papers/fulltext/PMC11014060.xml>) — A State-of-the-Art of Exoskeletons in Line with the WHO's Vision on Healthy Aging: From Rehabilitation of Intrinsic Capacities to Augmentation of Functional Abilities. • 2024 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s24072230 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11018935.xml](<../papers/fulltext/PMC11018935.xml>) — Global research trends and hotspots of artificial intelligence research in spinal cord neural injury and restoration-a bibliometrics and visualization analysis. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2024.1361235 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11040835.xml](<../papers/fulltext/PMC11040835.xml>) — Human-centered design of a novel soft exosuit for post-stroke gait rehabilitation. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01356-3 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11049723.xml](<../papers/fulltext/PMC11049723.xml>) — Robotic exoskeletons and total knee arthroplasty: The future of knee rehabilitation and replacement - A meta-analysis. • 2024 · Q2 · meta-analysis/systematic review · Medicine · 10.1097/md.0000000000037876 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11052168.xml](<../papers/fulltext/PMC11052168.xml>) — Advancements in Sensor Technologies and Control Strategies for Lower-Limb Rehabilitation Exoskeletons: A Comprehensive Review. • 2024 · Q2 · other · Micromachines · 10.3390/mi15040489 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11052271.xml](<../papers/fulltext/PMC11052271.xml>) — A Comprehensive Review: Robot-Assisted Treatments for Gait Rehabilitation in Stroke Patients. • 2024 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina60040620 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11070073.xml](<../papers/fulltext/PMC11070073.xml>) — Exoskeleton-based exercises for overground gait and balance rehabilitation in spinal cord injury: a systematic review of dose and dosage parameters. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01365-2 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11070493.xml](<../papers/fulltext/PMC11070493.xml>) — Critical review of the evidence for Vojta Therapy: a systematic review and meta-analysis. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2024.1391448 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11086333.xml](<../papers/fulltext/PMC11086333.xml>) — Advanced Home-Based Shoulder Rehabilitation: A Systematic Review of Remote Monitoring Devices and Their Therapeutic Efficacy. • 2024 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s24092936 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11092154.xml](<../papers/fulltext/PMC11092154.xml>) — Effects of robot-assisted gait training using the Welwalk on gait independence for individuals with hemiparetic stroke: an assessor-blinded, multicenter randomized controlled trial. • 2024 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01370-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11097615.xml](<../papers/fulltext/PMC11097615.xml>) — Efficacy of Walking Adaptability Training on Walking Capacity in Ambulatory People With Motor Incomplete Spinal Cord Injury: A Multicenter Pragmatic Randomized Controlled Trial. • 2024 · Q1 · RCT · Neurorehabilitation and neural repair · 10.1177/15459683241248088 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11110587.xml](<../papers/fulltext/PMC11110587.xml>) — Traditional versus progressive robot-assisted gait training in people with multiple sclerosis and severe gait disability: study protocol for the PROGR-EX randomised controlled trial. • 2024 · Q1 · RCT · BMJ open sport & exercise medicine · 10.1136/bmjsem-2024-002039 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11111022.xml](<../papers/fulltext/PMC11111022.xml>) — Clinical study on the safety and feasibility of AiWalker-K for lower limbs exercise rehabilitation in children with cerebral palsy. • 2024 · Q1 · RCT · PloS one · 10.1371/journal.pone.0303517 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11116829.xml](<../papers/fulltext/PMC11116829.xml>) — Whole-Body Vibration to Improve Physical Function Parameters in Nursing Home Residents Older Than 80 Years: A Systematic Review With Meta-Analysis. • 2024 · Q1 · meta-analysis/systematic review · Physical therapy · 10.1093/ptj/pzae025 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11117498.xml](<../papers/fulltext/PMC11117498.xml>) — A Systematic Review of the Effects of Interactive Telerehabilitation with Remote Monitoring and Guidance on Balance and Gait Performance in Older Adults and Individuals with Neurological Conditions. • 2024 · Q2 · meta-analysis/systematic review · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering11050460 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11118818.xml](<../papers/fulltext/PMC11118818.xml>) — Efficacy of a Soft Robotic Exoskeleton to Improve Lower Limb Motor Function in Children with Spastic Cerebral Palsy: A Single-Blinded Randomized Controlled Trial. • 2024 · Q2 · RCT · Brain sciences · 10.3390/brainsci14050425 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11123276.xml](<../papers/fulltext/PMC11123276.xml>) — General Treatments Promoting Independent Living in Parkinson's Patients and Physical Therapy Approaches for Improving Gait-A Comprehensive Review. • 2024 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina60050711 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11138000.xml](<../papers/fulltext/PMC11138000.xml>) — Effect of robot-assisted gait training on improving cardiopulmonary function in stroke patients: a meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01388-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11140054.xml](<../papers/fulltext/PMC11140054.xml>) — Robotic exoskeleton-assisted walking rehabilitation for stroke patients: a bibliometric and visual analysis. • 2024 · Q1 · other · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2024.1391322 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11146002.xml](<../papers/fulltext/PMC11146002.xml>) — Effectiveness of digital home rehabilitation and supervision for stroke survivors: A systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Digital health · 10.1177/20552076241256861 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11157893.xml](<../papers/fulltext/PMC11157893.xml>) — Clinical indications and protocol considerations for selecting initial body weight support levels in gait rehabilitation: a systematic review. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01389-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11162020.xml](<../papers/fulltext/PMC11162020.xml>) — Exoskeleton rehabilitation robot training for balance and lower limb function in sub-acute stroke patients: a pilot, randomized controlled trial. • 2024 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01391-0 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11165292.xml](<../papers/fulltext/PMC11165292.xml>) — Advances in the Application of AI Robots in Critical Care: Scoping Review. • 2024 · Q1 · other · Journal of medical Internet research · 10.2196/54095 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11187276.xml](<../papers/fulltext/PMC11187276.xml>) — Exploring ChatGPT's potential in the clinical stream of neurorehabilitation. • 2024 · Q1 · other · Frontiers in artificial intelligence · 10.3389/frai.2024.1407905 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11192188.xml](<../papers/fulltext/PMC11192188.xml>) — Adaptive Gait Training of a Lower Limb Rehabilitation Robot Based on Human-Robot Interaction Force Measurement. • 2024 · Q1 · other · Cyborg and bionic systems (Washington, D.C.) · 10.34133/cbsystems.0115 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11207423.xml](<../papers/fulltext/PMC11207423.xml>) — DE-AFO: A Robotic Ankle Foot Orthosis for Children with Cerebral Palsy Powered by Dielectric Elastomer Artificial Muscle. • 2024 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24123787 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11215087.xml](<../papers/fulltext/PMC11215087.xml>) — Effects of exoskeleton-assisted walking on bowel function in motor-complete spinal cord injury patients: involvement of the brain-gut axis, a pilot study. • 2024 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2024.1395671 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11217760.xml](<../papers/fulltext/PMC11217760.xml>) — Robot-Assisted Gait Training in Individuals With Spinal Cord Injury: A Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2024 · Q1 · meta-analysis/systematic review · Annals of rehabilitation medicine · 10.5535/arm.230039 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11222064.xml](<../papers/fulltext/PMC11222064.xml>) — Effects of robot rehabilitation on the motor function and gait in children with cerebral palsy: a systematic review and meta-analysis. • 2024 · Q2 · meta-analysis/systematic review · Journal of exercise rehabilitation · 10.12965/jer.2448186.093 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11230837.xml](<../papers/fulltext/PMC11230837.xml>) — Comparing the effects of dual-task training and single-task training on walking, balance and cognitive functions in individuals with Parkinson's disease: A systematic review. • 2024 · Q1 · meta-analysis/systematic review · Chinese medical journal · 10.1097/cm9.0000000000002999 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11256417.xml](<../papers/fulltext/PMC11256417.xml>) — Implementation of a unilateral hip flexion exosuit to aid paretic limb advancement during inpatient gait retraining for individuals post-stroke: a feasibility study. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01410-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11261306.xml](<../papers/fulltext/PMC11261306.xml>) — How robot-assisted gait training affects gait ability, balance and kinematic parameters after stroke: a systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.24.08354-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11268124.xml](<../papers/fulltext/PMC11268124.xml>) — Cortical intermittent theta burst stimulation on gait pathomechanics and urinary tract dysfunction in incomplete spinal cord injury patients: Protocol for a randomized controlled trial. • 2024 · Q1 · RCT · MethodsX · 10.1016/j.mex.2024.102826 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11271642.xml](<../papers/fulltext/PMC11271642.xml>) — Avoidance of specific calibration sessions in motor intention recognition for exoskeleton-supported rehabilitation through transfer learning on EEG data. • 2024 · Q1 · other · Scientific reports · 10.1038/s41598-024-65910-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11274891.xml](<../papers/fulltext/PMC11274891.xml>) — Improving Spasticity by Using Botulin Toxin: An Overview Focusing on Combined Approaches. • 2024 · Q2 · other · Brain sciences · 10.3390/brainsci14070631 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11318455.xml](<../papers/fulltext/PMC11318455.xml>) — Benefits of robotic gait assistance with ATLAS 2030 in children with cerebral palsy. • 2024 · Q1 · other · Frontiers in pediatrics · 10.3389/fped.2024.1398044 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11322617.xml](<../papers/fulltext/PMC11322617.xml>) — Physiotherapy-assisted overground exoskeleton use: mixed methods feasibility study protocol quantifying the user experience, as well as functional, neural, and muscular outcomes in children with mobility impairments. • 2024 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2024.1398459 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11337222.xml](<../papers/fulltext/PMC11337222.xml>) — Do proprioceptive training strategies with dual-task exercises positively influence gait parameters in chronic stroke? A systematic review. • 2024 · Q1 · meta-analysis/systematic review · Journal of rehabilitation medicine · 10.2340/jrm.v56.18396 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11347425.xml](<../papers/fulltext/PMC11347425.xml>) — Effect of robotic exoskeleton training on lower limb function, activity and participation in stroke patients: a systematic review and meta-analysis of randomized controlled trials. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2024.1453781 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11352614.xml](<../papers/fulltext/PMC11352614.xml>) — The Effectiveness of Overground Robot Exoskeleton Gait Training on Gait Outcomes, Balance, and Motor Function in Patients with Stroke: A Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2024 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci14080834 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11358842.xml](<../papers/fulltext/PMC11358842.xml>) — Effects of carbon versus plastic ankle foot orthoses on gait outcomes and energy cost in patients with chronic stroke. • 2024 · Q1 · RCT · Journal of rehabilitation medicine · 10.2340/jrm.v56.35213 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11373187.xml](<../papers/fulltext/PMC11373187.xml>) — Human-exoskeleton interaction portrait. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01447-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11375472.xml](<../papers/fulltext/PMC11375472.xml>) — Exoskeletal-Assisted Walking in Veterans With Paralysis: A Randomized Clinical Trial. • 2024 · Q1 · RCT · JAMA network open · 10.1001/jamanetworkopen.2024.31501 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11395122.xml](<../papers/fulltext/PMC11395122.xml>) — Robotics in Physical Rehabilitation: Systematic Review. • 2024 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare12171720 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11395184.xml](<../papers/fulltext/PMC11395184.xml>) — Simulating space walking: a systematic review on anti-gravity technology in neurorehabilitation. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01449-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11409316.xml](<../papers/fulltext/PMC11409316.xml>) — Exoskeletal-assisted walking combined with transcutaneous spinal cord stimulation to improve bone health in persons with spinal cord injury: study protocol for a prospective randomised controlled trial. • 2024 · Q1 · RCT · BMJ open · 10.1136/bmjopen-2024-086062 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11409629.xml](<../papers/fulltext/PMC11409629.xml>) — Implications of neuromuscular electrical stimulation on gait ability, balance and kinematic parameters after stroke: a systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01462-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11411785.xml](<../papers/fulltext/PMC11411785.xml>) — Efficacy of robot-assisted gait training on lower extremity function in subacute stroke patients: a systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01463-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11431302.xml](<../papers/fulltext/PMC11431302.xml>) — Quantifying Treatments as Usual and with Technologies in Neurorehabilitation of Individuals with Spinal Cord Injury. • 2024 · Q1 · other · Healthcare (Basel, Switzerland) · 10.3390/healthcare12181840 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11432212.xml](<../papers/fulltext/PMC11432212.xml>) — High-Intensity Exercise Training Impact on Cardiorespiratory Fitness, Gait Ability, and Balance in Stroke Survivors: A Systematic Review and Meta-Analysis. • 2024 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm13185498 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11432758.xml](<../papers/fulltext/PMC11432758.xml>) — Rehabilitation to Improve Outcomes after Cervical Spine Surgery: Narrative Review. • 2024 · Q2 · other · Journal of clinical medicine · 10.3390/jcm13185363 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11433178.xml](<../papers/fulltext/PMC11433178.xml>) — Effects of Haptic Feedback Interventions in Post-Stroke Gait and Balance Disorders: A Systematic Review and Meta-Analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of personalized medicine · 10.3390/jpm14090974 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11445659.xml](<../papers/fulltext/PMC11445659.xml>) — Efficacy and safety of using a unilateral lower limb exoskeleton combined with conventional treatment in post-stroke rehabilitation: a randomized controlled trial. • 2024 · Q1 · RCT · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2024.1441986 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11450271.xml](<../papers/fulltext/PMC11450271.xml>) — Vestibular Rehabilitation: Improving Symptomatic and Functional Outcomes of Persons With Vestibular Schwannoma: A Systematic Review. • 2024 · Q1 · meta-analysis/systematic review · Physical therapy · 10.1093/ptj/pzae085 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11479973.xml](<../papers/fulltext/PMC11479973.xml>) — Research trends and hotspots of post-stroke upper limb dysfunction: a bibliometric and visualization analysis. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2024.1449729 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11514920.xml](<../papers/fulltext/PMC11514920.xml>) — Effects of virtual reality rehabilitation after spinal cord injury: a systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Journal of NeuroEngineering and Rehabilitation · 10.1186/s12984-024-01492-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11514937.xml](<../papers/fulltext/PMC11514937.xml>) — Innovative technology-based interventions in Parkinson's disease: A systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · Annals of clinical and translational neurology · 10.1002/acn3.52160 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11520505.xml](<../papers/fulltext/PMC11520505.xml>) — Effects of physical therapy modalities for motor function, functional recovery, and post-stroke complications in patients with severe stroke: a systematic review update. • 2024 · Q1 · meta-analysis/systematic review · Systematic reviews · 10.1186/s13643-024-02676-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11523612.xml](<../papers/fulltext/PMC11523612.xml>) — A Falls Prevention Program for People After Stroke in Guyana: An International Collaboration. • 2024 · Q1 · other · Physical therapy · 10.1093/ptj/pzae107 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11546060.xml](<../papers/fulltext/PMC11546060.xml>) — Effectiveness of Robotic Devices for Medical Rehabilitation: An Umbrella Review. • 2024 · Q2 · other · Journal of clinical medicine · 10.3390/jcm13216616 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11548226.xml](<../papers/fulltext/PMC11548226.xml>) — A Review of Potential Exoskeletons for the Prevention of Work-Related Musculoskeletal Disorders in Agriculture. • 2024 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24217026 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11548343.xml](<../papers/fulltext/PMC11548343.xml>) — Passive and Active Exoskeleton Solutions: Sensors, Actuators, Applications, and Recent Trends. • 2024 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24217095 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11590526.xml](<../papers/fulltext/PMC11590526.xml>) — Therapeutic effects of powered exoskeletal robot-assisted gait training in inpatients in the early stage after stroke: a pilot case-controlled study. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01510-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11591689.xml](<../papers/fulltext/PMC11591689.xml>) — Advances in the Neuro-Rehabilitation of Parkinson's Disease: Insights from a Personalized Multidisciplinary Innovative Pathway. • 2024 · Q1 · other · Biomedicines · 10.3390/biomedicines12112426 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11598280.xml](<../papers/fulltext/PMC11598280.xml>) — The Use of Wearable Sensors and Machine Learning Methods to Estimate Biomechanical Characteristics During Standing Posture or Locomotion: A Systematic Review. • 2024 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s24227280 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11605871.xml](<../papers/fulltext/PMC11605871.xml>) — The effectiveness of theta burst stimulation for motor recovery after stroke: a systematic review. • 2024 · Q2 · meta-analysis/systematic review · European journal of medical research · 10.1186/s40001-024-02170-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11606590.xml](<../papers/fulltext/PMC11606590.xml>) — Design and evaluation of an independent 4-week, exosuit-assisted, post-stroke community walking program. • 2023 · Q1 · other · Annals of the New York Academy of Sciences · 10.1111/nyas.14998 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11616173.xml](<../papers/fulltext/PMC11616173.xml>) — On the role of visual feedback and physiotherapist-patient interaction in robot-assisted gait training: an eye-tracking and HD-EEG study. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01504-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11622492.xml](<../papers/fulltext/PMC11622492.xml>) — Effectiveness of unilateral lower-limb exoskeleton robot on balance and gait recovery and neuroplasticity in patients with subacute stroke: a randomized controlled trial. • 2024 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01493-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11623553.xml](<../papers/fulltext/PMC11623553.xml>) — Plantar sensory stimulation and its impact on gait and lower limb motor function in individuals with stroke: A systematic review and meta-analysis. • 2024 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0315097 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11644415.xml](<../papers/fulltext/PMC11644415.xml>) — A Linear Rehabilitative Motion Planning Method with a Multi-Posture Lower-Limb Rehabilitation Robot. • 2024 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24237506 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11645084.xml](<../papers/fulltext/PMC11645084.xml>) — Rehabilitation Technologies by Integrating Exoskeletons, Aquatic Therapy, and Quantum Computing for Enhanced Patient Outcomes. • 2024 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s24237765 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11645424.xml](<../papers/fulltext/PMC11645424.xml>) — Gait Velocity Alterations in Essential Tremor: a Meta-Analysis. • 2024 · Q1 · meta-analysis/systematic review · Cerebellum (London, England) · 10.1007/s12311-024-01763-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11651417.xml](<../papers/fulltext/PMC11651417.xml>) — Interlimb and Intralimb Synergy Modeling for Lower Limb Assistive Devices: Modeling Methods and Feature Selection. • 2024 · Q1 · other · Cyborg and bionic systems (Washington, D.C.) · 10.34133/cbsystems.0122 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11657850.xml](<../papers/fulltext/PMC11657850.xml>) — Artificial intelligence tools for engagement prediction in neuromotor disorder patients during rehabilitation. • 2024 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01519-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11665123.xml](<../papers/fulltext/PMC11665123.xml>) — Cognitive-motor dual-task training on gait and balance in stroke patients: meta-analytic report and trial sequential analysis of randomized clinical trials. • 2024 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01507-6 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11674413.xml](<../papers/fulltext/PMC11674413.xml>) — Usability and Safety of the ATLAS 2030 Robotic Gait Device in Children with Cerebral Palsy and Spinal Muscular Atrophy. • 2024 · Q1 · other · Children (Basel, Switzerland) · 10.3390/children11121500 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11689672.xml](<../papers/fulltext/PMC11689672.xml>) — Research trends and frontiers in rehabilitation after total knee arthroplasty: based on bibliometric and visualization analysis. • 2024 · Q1 · other · Journal of orthopaedic surgery and research · 10.1186/s13018-024-05377-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11698808.xml](<../papers/fulltext/PMC11698808.xml>) — Effects of treadmill training combined with transcranial direct current stimulation on mobility, motor performance, balance function, and other brain-related outcomes in stroke survivors: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology · 10.1007/s10072-024-07768-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11702026.xml](<../papers/fulltext/PMC11702026.xml>) — Overground robotic exoskeleton vs conventional therapy in inpatient stroke rehabilitation: results from a pragmatic, multicentre implementation programme. • 2025 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-024-01536-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11708444.xml](<../papers/fulltext/PMC11708444.xml>) — Limb-girdle muscular dystrophies: A scoping review and overview of currently available rehabilitation strategies. • 2025 · Q1 · other · Muscle & nerve · 10.1002/mus.28284 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11740353.xml](<../papers/fulltext/PMC11740353.xml>) — Comparing the effectiveness of different exercise interventions on quality of life in stroke patients: a randomized controlled network meta-analysis. • 2025 · Q2 · meta-analysis/systematic review · BMC neurology · 10.1186/s12883-025-04035-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11743387.xml](<../papers/fulltext/PMC11743387.xml>) — Robot-assisted upper limb therapy for personalized rehabilitation in children with cerebral palsy: a systematic review. • 2024 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2024.1499249 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11761949.xml](<../papers/fulltext/PMC11761949.xml>) — Acceptability of Overground Wearable Powered Exoskeletons for People with Spinal Cord Injury: A Multicenter Qualitative Study. • 2025 · Q2 · other · Biomimetics (Basel, Switzerland) · 10.3390/biomimetics10010036 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11780808.xml](<../papers/fulltext/PMC11780808.xml>) — Transcutaneous spinal cord stimulation combined with robotic-assisted body weight-supported treadmill training enhances motor score and gait recovery in incomplete spinal cord injury: a double-blind randomized controlled clinical trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01545-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11783572.xml](<../papers/fulltext/PMC11783572.xml>) — Lower Extremity Osseointegration Postoperative Rehabilitation Protocols: A Scoping Review. • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzae139 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11812092.xml](<../papers/fulltext/PMC11812092.xml>) — Physical rehabilitation approaches for the recovery of function and mobility following stroke. • 2025 · Q1 · meta-analysis/systematic review · The Cochrane database of systematic reviews · 10.1002/14651858.cd001920.pub4 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11836830.xml](<../papers/fulltext/PMC11836830.xml>) — High-dose high-intensity Queen Square upper-limb rehabilitation for people with chronic stroke (INTENSIVE): protocol for a single-centre, randomised controlled trial. • 2025 · Q1 · RCT · BMJ open · 10.1136/bmjopen-2024-095766 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11841746.xml](<../papers/fulltext/PMC11841746.xml>) — Neurotechnology-Based, Intensive, Supplementary Upper-Extremity Training for Inpatients With Subacute Stroke: Feasibility Study. • 2025 · Q1 · other · JMIR serious games · 10.2196/56397 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11851773.xml](<../papers/fulltext/PMC11851773.xml>) — Machine Learning- and Deep Learning-Based Myoelectric Control System for Upper Limb Rehabilitation Utilizing EEG and EMG Signals: A Systematic Review. • 2025 · Q2 · meta-analysis/systematic review · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering12020144 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11875343.xml](<../papers/fulltext/PMC11875343.xml>) — Effectiveness of virtual reality technology in rehabilitation after anterior cruciate ligament reconstruction: A systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0314766 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11887137.xml](<../papers/fulltext/PMC11887137.xml>) — Non-invasive cerebral and spinal cord stimulation for motor and gait recovery in incomplete spinal cord injury: systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01557-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11897016.xml](<../papers/fulltext/PMC11897016.xml>) — Effects of different exercises on improving gait performance in patients with Parkinson's disease: a systematic review and network meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in aging neuroscience · 10.3389/fnagi.2025.1496112 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11899563.xml](<../papers/fulltext/PMC11899563.xml>) — New Technological Approaches in Occupational Therapy for Pediatric Cerebral Palsy: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare13050459 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11902703.xml](<../papers/fulltext/PMC11902703.xml>) — Machine Learning-Based Computer Vision for Depth Camera-Based Physiotherapy Movement Assessment: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s25051586 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11919461.xml](<../papers/fulltext/PMC11919461.xml>) — Methods of diagnosis and rehabilitation of dysphagia in patients with spinal cord injury: a systematic review. • 2025 · Q1 · meta-analysis/systematic review · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.24.08614-3 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11919835.xml](<../papers/fulltext/PMC11919835.xml>) — Effect of robot-assisted training for lower limb rehabilitation on lower limb function in stroke patients: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in human neuroscience · 10.3389/fnhum.2025.1549379 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11920654.xml](<../papers/fulltext/PMC11920654.xml>) — Poststroke eHealth Technologies-Based Rehabilitation for Upper Limb Recovery: Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/57957 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11925768.xml](<../papers/fulltext/PMC11925768.xml>) — Efficacy of combined non-invasive brain stimulation and robot-assisted gait training on lower extremity recovery post-stroke: a systematic review and meta-analysis of randomized controlled trials. • 2025 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2025.1500020 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11937100.xml](<../papers/fulltext/PMC11937100.xml>) — Using 3D and 4D digital human modeling in extended reality-based rehabilitation: a systematic review. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2025.1496168 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11938605.xml](<../papers/fulltext/PMC11938605.xml>) — The effect of lower limb rehabilitation robot on lower limb -motor function in stroke patients: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Systematic reviews · 10.1186/s13643-025-02759-6 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11940390.xml](<../papers/fulltext/PMC11940390.xml>) — The Impact of Visualization on Stroke Rehabilitation in Adults: A Systematic Review of Randomized Controlled Trials on Guided and Motor Imagery. • 2025 · Q1 · meta-analysis/systematic review · Biomedicines · 10.3390/biomedicines13030599 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11944267.xml](<../papers/fulltext/PMC11944267.xml>) — Efficacy of Neurorehabilitation Approaches in Traumatic Brain Injury Patients: A Comprehensive Review. • 2025 · Q1 · other · Life (Basel, Switzerland) · 10.3390/life15030503 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11972368.xml](<../papers/fulltext/PMC11972368.xml>) — Interim results of exoskeletal wearable robot for gait recovery in subacute stroke patients. • 2025 · Q1 · RCT · Scientific reports · 10.1038/s41598-025-96084-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11973393.xml](<../papers/fulltext/PMC11973393.xml>) — Current exercise-based rehabilitation impacts on poststroke exercise capacity, blood pressure, and lipid control: a meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in cardiovascular medicine · 10.3389/fcvm.2025.1457899 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11984262.xml](<../papers/fulltext/PMC11984262.xml>) — Systematic review of AI/ML applications in multi-domain robotic rehabilitation: trends, gaps, and future directions. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01605-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11988541.xml](<../papers/fulltext/PMC11988541.xml>) — Towards the Identification of Patients' Needs for Promoting Robotics and Allied Digital Technologies in Rehabilitation: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare13070828 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11989486.xml](<../papers/fulltext/PMC11989486.xml>) — Advances and New Therapies in Traumatic Spinal Cord Injury. • 2025 · Q2 · other · Journal of clinical medicine · 10.3390/jcm14072203 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC11992748.xml](<../papers/fulltext/PMC11992748.xml>) — Hands-free Atalante exoskeleton in post-stroke gait and balance rehabilitation: a safety study. • 2025 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01621-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12008600.xml](<../papers/fulltext/PMC12008600.xml>) — Traumatic spinal cord injury: a review of the current state of art and future directions - what do we know and where are we going? • 2025 · Q1 · other · North American Spine Society journal · 10.1016/j.xnsj.2025.100601 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12012404.xml](<../papers/fulltext/PMC12012404.xml>) — Effectiveness of Virtual Reality-Complemented Pulmonary Rehabilitation on Lung Function, Exercise Capacity, Dyspnea, and Health Status in Chronic Obstructive Pulmonary Disease: Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/64742 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12019081.xml](<../papers/fulltext/PMC12019081.xml>) — Consumer views of functional electrical stimulation and robotic exoskeleton in SCI rehabilitation: A mini review. • 2025 · Q2 · other · Artificial organs · 10.1111/aor.14925 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12027008.xml](<../papers/fulltext/PMC12027008.xml>) — Lokomat vs. Conventional Therapy-Impact on Gait Symmetry in Hemiparetic Patients: Preliminary Clinical Study. • 2025 · Q1 · other · Healthcare (Basel, Switzerland) · 10.3390/healthcare13080929 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12031416.xml](<../papers/fulltext/PMC12031416.xml>) — Review of sEMG for Exoskeleton Robots: Motion Intention Recognition Techniques and Applications. • 2025 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s25082448 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12041570.xml](<../papers/fulltext/PMC12041570.xml>) — Evaluation of balance and orthotic gait training techniques for rehabilitation in hemiplegic stroke patients. • 2025 · Q1 · RCT · Scientific reports · 10.1038/s41598-025-98227-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12042587.xml](<../papers/fulltext/PMC12042587.xml>) — Industrial-grade collaborative robots for motor rehabilitation after stroke and spinal cord injury: a systematic narrative review. • 2025 · Q1 · meta-analysis/systematic review · Biomedical engineering online · 10.1186/s12938-025-01362-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12044315.xml](<../papers/fulltext/PMC12044315.xml>) — Physiotherapists' User Acceptance of a Lower Limb Robotic Exoskeleton in Specialized Rehabilitation: Qualitative Exploratory Study. • 2025 · Q1 · other · JMIR rehabilitation and assistive technologies · 10.2196/68233 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12048698.xml](<../papers/fulltext/PMC12048698.xml>) — Effectiveness of technological interventions on psychosocial well-being and perception of technological interventions among people with Parkinson's disease: A systematic review. • 2025 · Q1 · meta-analysis/systematic review · Australasian journal on ageing · 10.1111/ajag.70034 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12049012.xml](<../papers/fulltext/PMC12049012.xml>) — Effects of exoskeleton rehabilitation robot training on neuroplasticity and lower limb motor function in patients with stroke. • 2025 · Q2 · RCT · BMC neurology · 10.1186/s12883-025-04203-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12056635.xml](<../papers/fulltext/PMC12056635.xml>) — Effect of tibialis anterior focal muscle vibration for gait rehabilitation in hemiplegic individuals during the subacute phase after stroke: the NEUROVIB-AVC study protocol - a multicentric randomised controlled trial. • 2025 · Q1 · RCT · BMJ open · 10.1136/bmjopen-2025-102838 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12063472.xml](<../papers/fulltext/PMC12063472.xml>) — Effectiveness of Treadmill Training Intervention for the Management of Patients With Stroke: A Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · International journal of nursing practice · 10.1111/ijn.70020 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12067987.xml](<../papers/fulltext/PMC12067987.xml>) — Tele-rehabilitation using transcranial direct current stimulation combined with exercise in people with spinal cord injury: a randomized controlled trial. • 2025 · Q1 · RCT · Journal of rehabilitation medicine · 10.2340/jrm.v57.42353 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12074571.xml](<../papers/fulltext/PMC12074571.xml>) — Clinical Assessment of Walking Capacity in People With Parkinson Disease: Are 2 Minutes Sufficient? • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzaf034 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12087172.xml](<../papers/fulltext/PMC12087172.xml>) — Safety and effectiveness of non-invasive brain stimulation on mobility and balance function in children with cerebral palsy: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01619-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12101270.xml](<../papers/fulltext/PMC12101270.xml>) — May Patients with Chronic Stroke Benefit from Robotic Gait Training with an End-Effector? A Case-Control Study. • 2025 · Q1 · other · Journal of functional morphology and kinesiology · 10.3390/jfmk10020161 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12109234.xml](<../papers/fulltext/PMC12109234.xml>) — Branding a New Technological Outlook for Future Orthopaedics. • 2025 · Q2 · other · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering12050494 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12109427.xml](<../papers/fulltext/PMC12109427.xml>) — Integrating Artificial Intelligence in Orthopedic Care: Advancements in Bone Care and Future Directions. • 2025 · Q2 · other · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering12050513 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12112281.xml](<../papers/fulltext/PMC12112281.xml>) — Randomized, crossover clinical trial on the safety, feasibility, and usability of the ABLE exoskeleton: A comparative study with knee-ankle-foot orthoses. • 2025 · Q1 · RCT · PloS one · 10.1371/journal.pone.0318039 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12113360.xml](<../papers/fulltext/PMC12113360.xml>) — Thermography in Stroke-A Systematic Review. • 2025 · Q2 · meta-analysis/systematic review · Medicina (Kaunas, Lithuania) · 10.3390/medicina61050854 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12117381.xml](<../papers/fulltext/PMC12117381.xml>) — Determining the minimum important differences for field walking tests in adults with long-term conditions: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · European respiratory review : an official journal of the European Respiratory Society · 10.1183/16000617.0198-2024 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12121209.xml](<../papers/fulltext/PMC12121209.xml>) — Comparative efficacy of robotic exoskeleton and conventional gait training in patients with spinal cord injury: a meta-analysis of randomized controlled trials. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01649-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12141264.xml](<../papers/fulltext/PMC12141264.xml>) — Actively Controlled Exoskeletons Show Improved Function and Neuroplasticity Compared to Passive Control: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Global spine journal · 10.1177/21925682251343529 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12152033.xml](<../papers/fulltext/PMC12152033.xml>) — Efficacy of neuromodulation and rehabilitation approaches on pain relief in patients with spinal cord injury: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology · 10.1007/s10072-025-08077-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12155765.xml](<../papers/fulltext/PMC12155765.xml>) — Mapping the Role of Robot-Assisted Gait Training in Post-Stroke Recovery Among Elderly Patients: A Scoping Review. • 2025 · Q2 · other · Journal of clinical medicine · 10.3390/jcm14113922 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12156210.xml](<../papers/fulltext/PMC12156210.xml>) — Post-Stroke Rehabilitation: Neurophysiology Processes of Bilateral Movement Training and Interlimb Coupling-A Systematic Review. • 2025 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm14113757 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12156814.xml](<../papers/fulltext/PMC12156814.xml>) — Recruitment Challenges in Spinal Cord Stimulation Trial for Motor Recovery in Patients with Chronic Complete Spinal Cord Injury. • 2025 · Q2 · other · Journal of clinical medicine · 10.3390/jcm14113925 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12162502.xml](<../papers/fulltext/PMC12162502.xml>) — Effects of a wearable hand orthosis on upper and lower limb motor recovery in stroke patients: a randomized controlled trial. • 2025 · Q1 · RCT · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2025.1600706 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12172654.xml](<../papers/fulltext/PMC12172654.xml>) — The Otago Exercise Program's effect on fall prevention: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in public health · 10.3389/fpubh.2025.1522952 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12178777.xml](<../papers/fulltext/PMC12178777.xml>) — Virtual reality for stroke rehabilitation. • 2025 · Q1 · meta-analysis/systematic review · The Cochrane database of systematic reviews · 10.1002/14651858.cd008349.pub5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12202449.xml](<../papers/fulltext/PMC12202449.xml>) — A comprehensive review of rehabilitation approaches for traumatic brain injury: efficacy and outcomes. • 2025 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2025.1608645 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12206445.xml](<../papers/fulltext/PMC12206445.xml>) — Intrarater and Interrater Reliability and Concurrent Validity of the 3-Meter Backward Walk Test in Non-frail, Pre-frail, and Frail Older Adults in Residential Care Homes. • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzaf066 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12213755.xml](<../papers/fulltext/PMC12213755.xml>) — Editorial: Exploring evidence for neurorehabilitation advancements. • 2025 · Q1 · other · Frontiers in human neuroscience · 10.3389/fnhum.2025.1636154 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12219732.xml](<../papers/fulltext/PMC12219732.xml>) — Influence of wearable rhythmic auditory stimulation on Parkinson's disease, multiple sclerosis, and stroke: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-025-05952-8 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12224392.xml](<../papers/fulltext/PMC12224392.xml>) — Association between socio-demographic and injury factors, and physical activity behaviour in people with spinal cord injury: a theory-informed systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · BMC sports science, medicine & rehabilitation · 10.1186/s13102-024-01021-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12229107.xml](<../papers/fulltext/PMC12229107.xml>) — Impact of Vestibular Rehabilitation and Dual-Task Training on Balance and Gait in Survivors of Stroke: A Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of the American Heart Association · 10.1161/jaha.124.040663 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12230125.xml](<../papers/fulltext/PMC12230125.xml>) — Effects of exercise on mobility, balance and gait in patients with the chronic stroke: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-025-09458-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12232820.xml](<../papers/fulltext/PMC12232820.xml>) — Electromyography (EMG)-triggered transcutaneous spinal cord and hip stimulation for gait rehabilitation in persons with chronic stroke: a randomized, controlled trial. • 2025 · Q1 · RCT · Journal of NeuroEngineering and Rehabilitation · 10.1186/s12984-025-01690-0 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12233225.xml](<../papers/fulltext/PMC12233225.xml>) — Effectiveness of telerehabilitation for adults with neurological conditions in low and middle income countries: A systematic review. • 2025 · Q1 · meta-analysis/systematic review · PLOS digital health · 10.1371/journal.pdig.0000911 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12237692.xml](<../papers/fulltext/PMC12237692.xml>) — Evaluating therapeutic effects of exoskeletons and FES in SCI: integrative review of the literature. • 2025 · Q1 · other · Spinal cord · 10.1038/s41393-025-01085-x • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12239289.xml](<../papers/fulltext/PMC12239289.xml>) — Effect of the Kickstart exoskeleton lower extremity walking system on improving lower extremity walking ability in subacute stroke patients: a randomized controlled trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01676-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12246404.xml](<../papers/fulltext/PMC12246404.xml>) — Effects of motor-cognitive training on cognitive function and gait performance in older adults with dementia: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-025-09582-y • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12249536.xml](<../papers/fulltext/PMC12249536.xml>) — Advances in Neuromodulation and Digital Brain-Spinal Cord Interfaces for Spinal Cord Injury. • 2025 · Q1 · other · International journal of molecular sciences · 10.3390/ijms26136021 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12250684.xml](<../papers/fulltext/PMC12250684.xml>) — Effectiveness of Robot-Assisted Gait Training in Stroke Rehabilitation: A Systematic Review and Meta-Analysis. • 2025 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm14134809 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12261537.xml](<../papers/fulltext/PMC12261537.xml>) — Effect of dual task-based training on motor and cognitive function in stroke patients: a systematic review and meta-analysis of randomized controlled trails. • 2025 · Q2 · meta-analysis/systematic review · BMC neurology · 10.1186/s12883-025-04305-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12263632.xml](<../papers/fulltext/PMC12263632.xml>) — Repetitive transcranial magnetic stimulation for enhancing motor function after spinal cord injury: a narrative review. • 2025 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2025.1587060 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12265130.xml](<../papers/fulltext/PMC12265130.xml>) — Upper limb robotic rehabilitation following stroke: a systematic review and meta-analysis investigating efficacy and the influence of device features and program parameters. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01662-4 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12271516.xml](<../papers/fulltext/PMC12271516.xml>) — Non-invasive brain stimulation contributing to postural control with and without stroke: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-025-07840-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12273162.xml](<../papers/fulltext/PMC12273162.xml>) — Cost-effectiveness analysis of robotic exoskeleton versus conventional physiotherapy for stroke rehabilitation in Singapore from a health system perspective. • 2025 · Q1 · other · BMJ open · 10.1136/bmjopen-2024-095269 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12273468.xml](<../papers/fulltext/PMC12273468.xml>) — Variants of active assist robotic therapy: feasibility of virtual assistance and proprioceptive training as gauged by their effects on success and motivation during finger movement training after stroke. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01667-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12282123.xml](<../papers/fulltext/PMC12282123.xml>) — Patient Experiences of a Group Intervention Integrating Vestibular Rehabilitation, Body Awareness, and Cognitive Behavioral Therapy for Long-Lasting Dizziness: A Focus Group Study. • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzaf062 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12286844.xml](<../papers/fulltext/PMC12286844.xml>) — Closed-loop vagus nerve stimulation aids recovery from spinal cord injury. • 2025 · Q1 · RCT · Nature · 10.1038/s41586-025-09028-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12288210.xml](<../papers/fulltext/PMC12288210.xml>) — Evaluating core stability training-based combination therapies for lower extremity dysfunction post-stroke: a systematic review and network meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · BMC sports science, medicine & rehabilitation · 10.1186/s13102-025-01237-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12288705.xml](<../papers/fulltext/PMC12288705.xml>) — Digital Interventions for Cognitive Dysfunction in Patients With Stroke: Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/73687 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12292720.xml](<../papers/fulltext/PMC12292720.xml>) — Advances in Cerebellar TMS Therapy: An Updated Systematic Review on Multi-Session Interventions. • 2025 · Q1 · meta-analysis/systematic review · Biomedicines · 10.3390/biomedicines13071578 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12292793.xml](<../papers/fulltext/PMC12292793.xml>) — Biomimetic Robotics and Sensing for Healthcare Applications and Rehabilitation: A Systematic Review. • 2025 · Q2 · meta-analysis/systematic review · Biomimetics (Basel, Switzerland) · 10.3390/biomimetics10070466 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12298396.xml](<../papers/fulltext/PMC12298396.xml>) — Assessing Transparency of Robots, Exoskeletons, and Assistive Devices: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s25144444 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12303356.xml](<../papers/fulltext/PMC12303356.xml>) — Enhancing functional motor outcomes in chronic stroke: A systematic review of the growing role of non-invasive brain stimulation. • 2025 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0327583 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12310189.xml](<../papers/fulltext/PMC12310189.xml>) — Effect of Virtual Reality-Based Therapies on Lower Limb Functional Recovery in Stroke Survivors: Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/72364 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12310727.xml](<../papers/fulltext/PMC12310727.xml>) — Multimodal closed-loop strategies for gait recovery after spinal cord injury and stroke via the integration of robotics and neuromodulation. • 2025 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2025.1569148 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12315335.xml](<../papers/fulltext/PMC12315335.xml>) — Effects of different exercise modalities on balance performance in healthy older adults: a systematic review and network meta-analysis of randomized controlled trials. • 2025 · Q1 · meta-analysis/systematic review · BMC geriatrics · 10.1186/s12877-025-06212-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12317475.xml](<../papers/fulltext/PMC12317475.xml>) — High-intensity interval training with robot-assisted gait therapy vs. treadmill gait therapy in chronic stroke: a randomized controlled trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01674-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12318999.xml](<../papers/fulltext/PMC12318999.xml>) — Systematic review and meta-analysis of effectiveness of robotic therapy in the recovery of motor functions after stroke. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in human neuroscience · 10.3389/fnhum.2025.1622661 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12322118.xml](<../papers/fulltext/PMC12322118.xml>) — Integration of smart insoles for gait assessment in exoskeleton assisted rehabilitation. • 2025 · Q1 · other · Scientific reports · 10.1038/s41598-025-10032-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12327397.xml](<../papers/fulltext/PMC12327397.xml>) — Combined action observation and motor imagery practice for upper limb recovery following stroke: a systematic review and meta-analysis. • 2025 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2025.1567421 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12341103.xml](<../papers/fulltext/PMC12341103.xml>) — Experience and needs of stroke patients in physical rehabilitation: a systematic review and meta-synthesis. • 2025 · Q1 · meta-analysis/systematic review · BMC health services research · 10.1186/s12913-025-13213-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12349043.xml](<../papers/fulltext/PMC12349043.xml>) — Design and Demonstration of a Hybrid FES-BCI-Based Robotic Neurorehabilitation System for Lower Limbs. • 2025 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s25154571 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12390113.xml](<../papers/fulltext/PMC12390113.xml>) — Artificial Intelligence Approaches for EEG Signal Acquisition and Processing in Lower-Limb Motor Imagery: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s25165030 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12394369.xml](<../papers/fulltext/PMC12394369.xml>) — Optimal dose and type of exercise improve the overall balance in adults with Parkinson's disease: a systematic review and Bayesian network meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology · 10.1007/s10072-025-08244-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12396643.xml](<../papers/fulltext/PMC12396643.xml>) — Hip, knee, and ankle joint forces during exoskeletal-assisted walking: Comparison of approaches to simulate human-robot interactions. • 2025 · Q1 · other · PloS one · 10.1371/journal.pone.0322247 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12402735.xml](<../papers/fulltext/PMC12402735.xml>) — Use of Wearable Sensors to Assess Fall Risk in Neurological Disorders: Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · JMIR mHealth and uHealth · 10.2196/67265 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12405695.xml](<../papers/fulltext/PMC12405695.xml>) — Vestibular Rehabilitation in Multiple Sclerosis: Randomized Controlled Trial and Cost-Effectiveness Analysis Comparing Customized With Booklet Based Vestibular Rehabilitation for Vestibulopathy. • 2025 · Q1 · RCT · Neurorehabilitation and neural repair · 10.1177/15459683251345444 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12411867.xml](<../papers/fulltext/PMC12411867.xml>) — Wearable Robots for Rehabilitation and Assistance of Gait: A Narrative Review. • 2025 · Q1 · other · Annals of rehabilitation medicine · 10.5535/arm.250093 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12413311.xml](<../papers/fulltext/PMC12413311.xml>) — Rehabilitation for degenerative cervical myelopathy: systematic review and scoping review of UK patient information. • 2025 · Q1 · meta-analysis/systematic review · Spinal cord · 10.1038/s41393-025-01110-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12413318.xml](<../papers/fulltext/PMC12413318.xml>) — An Australian and New Zealand clinical practice guideline for the physiotherapy management of people with spinal cord injuries. • 2025 · Q1 · guideline · Spinal cord · 10.1038/s41393-025-01088-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12414106.xml](<../papers/fulltext/PMC12414106.xml>) — Acceptability of a programme for safer mobility (INTEGRATE): Perspectives of people with Parkinson's disease and their care-partners. • 2025 · Q1 · other · Clinical rehabilitation · 10.1177/02692155251365151 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12426047.xml](<../papers/fulltext/PMC12426047.xml>) — Integrating rhythmic auditory stimulation in intelligent rehabilitation technologies for enhanced post-stroke recovery. • 2025 · Q1 · other · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2025.1649011 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12444631.xml](<../papers/fulltext/PMC12444631.xml>) — The effectiveness of art therapy on motor function in Parkinson's disease: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Frontiers in psychology · 10.3389/fpsyg.2025.1542405 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12447217.xml](<../papers/fulltext/PMC12447217.xml>) — Exploring the Impact of Muscle Vibration Therapy in Neurologic Rehabilitation: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2025.100478 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12452505.xml](<../papers/fulltext/PMC12452505.xml>) — Effect of Lokomat&lt;sup&gt;®&lt;/sup&gt; Robotic Rehabilitation on Balance, Postural Control, and Functional Independence in Subacute and Chronic Stroke Patients: A Quasi-Experimental Study. • 2025 · Q1 · other · Medical sciences (Basel, Switzerland) · 10.3390/medsci13030157 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12454317.xml](<../papers/fulltext/PMC12454317.xml>) — Non-invasive brain stimulation for stroke-related motor impairment and disability: an umbrella review of systematic review and meta-analysis. • 2025 · Q2 · meta-analysis/systematic review · Frontiers in neuroscience · 10.3389/fnins.2025.1633986 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12458414.xml](<../papers/fulltext/PMC12458414.xml>) — Advancing Gait Rehabilitation: A Systematic Review of Robotic Exoskeletons for Cerebral Palsy. • 2025 · Q1 · meta-analysis/systematic review · Wearable technologies · 10.1017/wtc.2025.10027 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12465450.xml](<../papers/fulltext/PMC12465450.xml>) — Safety assessment and feasibility of the TWIICE powered exoskeleton for assisted ambulation in individuals with spinal cord injury. • 2025 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01727-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12476463.xml](<../papers/fulltext/PMC12476463.xml>) — Feasibility and Sensitivity of Wearable Sensors for Daily Activity Monitoring in Spinal Cord Injury Trials. • 2025 · Q1 · RCT · Neurorehabilitation and neural repair · 10.1177/15459683251352556 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12476465.xml](<../papers/fulltext/PMC12476465.xml>) — Modulating Brain Excitability with Cardiovascular Exercise in Chronic Stroke: A Randomized Controlled Trial. • 2025 · Q1 · RCT · Neurorehabilitation and neural repair · 10.1177/15459683251351883 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12476477.xml](<../papers/fulltext/PMC12476477.xml>) — Effects of Internal and External Cues on Brain Activity and Gait in Parkinson's Disease: Findings From BARC-PD. • 2025 · Q1 · other · Neurorehabilitation and neural repair · 10.1177/15459683251351876 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12482354.xml](<../papers/fulltext/PMC12482354.xml>) — A novel real-time assistive hip-wearable exoskeleton robot based on motion prediction for lower extremity rehabilitation in subacute stroke: a single-blinded, randomized controlled trial. • 2025 · Q2 · RCT · BMC neurology · 10.1186/s12883-025-04437-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12513254.xml](<../papers/fulltext/PMC12513254.xml>) — Exoskeleton Robot Gait Training and Its Impact on the Gut Microbiota-Brain Axis in Incomplete Spinal Cord Injury Patients: A Narrative Review of Rehabilitation Mechanisms. • 2025 · Q1 · other · Journal of multidisciplinary healthcare · 10.2147/jmdh.s543841 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12513685.xml](<../papers/fulltext/PMC12513685.xml>) — Combined Immersive and Nonimmersive Virtual Reality With Mirror Therapy for Patients With Stroke: Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2025 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/73142 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12554159.xml](<../papers/fulltext/PMC12554159.xml>) — Real-World Experiences of Therapy Staff Implementing an Intensive Rehabilitation Protocol in Canadian Stroke Inpatient Rehabilitation Settings: A Multi-Site Survey Study. • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzaf111 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12561307.xml](<../papers/fulltext/PMC12561307.xml>) — Effects of Whole-Body, Local, and Modality-Specific Vibration Therapy on Gait in Parkinson's Disease: A Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · Biomedicines · 10.3390/biomedicines13102505 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12563108.xml](<../papers/fulltext/PMC12563108.xml>) — Effects of Virtual Reality on Motor Function and Balance in Incomplete Spinal Cord Injury: A Systematic Review and Meta-Analysis of Controlled Trials. • 2025 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci15101071 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12564095.xml](<../papers/fulltext/PMC12564095.xml>) — Effects of Virtual Reality Use on Children with Cerebral Palsy and Its Applications in Health: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare13202571 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12570770.xml](<../papers/fulltext/PMC12570770.xml>) — Botulinum toxin A combining with robot-assisted bimanual therapy integrating mirror therapy versus botulinum toxin A combining with robot-assisted bimanual therapy in patients with post-stroke spastic fingers: a randomized controlled pilot trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01761-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12599415.xml](<../papers/fulltext/PMC12599415.xml>) — State-of-the-Art in Robotic Rehabilitation for Spinal Cord Injury Patients: A Literature Review. • 2025 · Q2 · other · Korean journal of neurotrauma · 10.13004/kjnt.2025.21.e34 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12604300.xml](<../papers/fulltext/PMC12604300.xml>) — Effects of an exoskeleton robot on motor function in patients with spinal cord injuries: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · Systematic reviews · 10.1186/s13643-025-02974-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12610791.xml](<../papers/fulltext/PMC12610791.xml>) — Motor Imagery for Post-Stroke Upper Limb Recovery: A Meta-Analysis of RCTs on Fugl-Meyer Upper Extremity Scores. • 2025 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm14217891 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12625402.xml](<../papers/fulltext/PMC12625402.xml>) — Effect of exercise-based interventions on stroke rehabilitation: an umbrella review of systematic reviews and meta-analyses. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01781-y • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12646558.xml](<../papers/fulltext/PMC12646558.xml>) — Evaluating the Effectiveness of Immersive Virtual Reality Rehabilitation Games With Enhanced Visual Training for Hand Motor Function Improvement Using Electromyography: Randomized Controlled Trial. • 2025 · Q1 · RCT · JMIR serious games · 10.2196/74314 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12653413.xml](<../papers/fulltext/PMC12653413.xml>) — Modern Technologies Supporting Motor Rehabilitation After Stroke: A Narrative Review. • 2025 · Q2 · other · Journal of clinical medicine · 10.3390/jcm14228035 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12667691.xml](<../papers/fulltext/PMC12667691.xml>) — Effectiveness of respiratory muscle training on pulmonary function recovery in patients with spinal cord injury: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · PeerJ · 10.7717/peerj.20373 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12673719.xml](<../papers/fulltext/PMC12673719.xml>) — Positive effects of functional electrical stimulation-assisted cycling on perception of effort, cerebral blood flow, and cognition in post-stroke patients. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01800-y • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12680090.xml](<../papers/fulltext/PMC12680090.xml>) — Predicting Spinal Cord Injury Prognosis Using Machine Learning: Systematic Review and Meta-Analysis. • 2025 · Q1 · meta-analysis/systematic review · JMIR AI · 10.2196/66233 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12685428.xml](<../papers/fulltext/PMC12685428.xml>) — High-Intensity Gait Training With Functional Electrical Stimulation Enhances Corticospinal Excitability of Paretic Ankle Muscles in Individuals Post-Stroke. • 2025 · Q1 · RCT · Neural plasticity · 10.1155/np/5529427 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12689786.xml](<../papers/fulltext/PMC12689786.xml>) — Wearable technologies for assisted mobility in the real world. • 2025 · Q1 · other · Nature communications · 10.1038/s41467-025-67126-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12692755.xml](<../papers/fulltext/PMC12692755.xml>) — Efficacy of Virtual Reality Interventions for Motor Function Improvement in Cerebral Palsy Patients: Systematic Review and Meta-Analysis. • 2025 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm14238388 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12720008.xml](<../papers/fulltext/PMC12720008.xml>) — Feasibility and Usability of an Omnidirectional Treadmill-Based Virtual Reality Rehabilitation Game: A Mixed-Methods Feasibility Study. • 2025 · Q1 · other · Physical therapy · 10.1093/ptj/pzaf137 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12734183.xml](<../papers/fulltext/PMC12734183.xml>) — Effects of Task-Oriented Training on Gait Outcomes and Balance in Individuals with Stroke: A Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2025 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm14248766 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12742131.xml](<../papers/fulltext/PMC12742131.xml>) — Effectiveness of focal muscle vibrations in improving sensorimotor performance, mobility and strength in spinal cord injury population: a systematic review. • 2025 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2025-110054 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12743702.xml](<../papers/fulltext/PMC12743702.xml>) — Effectiveness of dual-task exercise in improving balance and preventing falls among older adults: systematic review with meta-analysis and meta-regression. • 2025 · Q1 · meta-analysis/systematic review · European geriatric medicine · 10.1007/s41999-025-01328-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12750362.xml](<../papers/fulltext/PMC12750362.xml>) — Efficacy of Home-Based Physical Exercise in Stroke Survivors: A Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2025 · Q1 · meta-analysis/systematic review · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2025.100494 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12750423.xml](<../papers/fulltext/PMC12750423.xml>) — Therapeutic Effects of Noninvasive Technology Modalities on Lower-Limb Motor Function in Spinal Cord Injury: A Systematic Review. • 2025 · Q1 · meta-analysis/systematic review · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2025.100536 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12751702.xml](<../papers/fulltext/PMC12751702.xml>) — Effect of robot-assisted gait training combined with electroacupuncture on lower limb motor function and brain network characteristics in stroke: an EEG study. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01827-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12751918.xml](<../papers/fulltext/PMC12751918.xml>) — Collaborative AI for precision neurorehabilitation: a roadmap. • 2025 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01810-w • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12752059.xml](<../papers/fulltext/PMC12752059.xml>) — Effects of unilateral lower limb exoskeleton robot on gait improvement and brain function in patients with chronic stroke: a randomized clinical trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01795-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12766789.xml](<../papers/fulltext/PMC12766789.xml>) — Assessment of the effectiveness and safety of virtual reality-based telerehabilitation in improving motor function, balance and gait in patients with Parkinson's disease: a protocol for systematic review and meta-analysis. • 2026 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2025-109967 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12774914.xml](<../papers/fulltext/PMC12774914.xml>) — Benefits of virtual reality rehabilitation on neurodegenerative diseases: a systematic review. • 2025 · Q1 · meta-analysis/systematic review · NPJ digital medicine · 10.1038/s41746-025-02171-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12784199.xml](<../papers/fulltext/PMC12784199.xml>) — Human induced pluripotent stem cell-derived neural stem/progenitor cell therapy for spinal cord injury: preclinical advances and translational perspectives. • 2026 · Q1 · other · Stem cells translational medicine · 10.1093/stcltm/szaf073 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12796147.xml](<../papers/fulltext/PMC12796147.xml>) — Hereditary spastic paraplegia: from decades of therapy to future innovations. • 2026 · Q1 · other · Therapeutic advances in neurological disorders · 10.1177/17562864251406589 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12815123.xml](<../papers/fulltext/PMC12815123.xml>) — Safety and efficacy of the Atalante exoskeleton in the rehabilitation of French patients with amyotrophic lateral sclerosis: a prospective, monocentric, open, uncontrolled, interventional protocol, EXALS. • 2026 · Q1 · other · BMJ open · 10.1136/bmjopen-2025-109620 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12824600.xml](<../papers/fulltext/PMC12824600.xml>) — Artificial intelligence in rehabilitation: a living systematic mapping review - first release. • 2025 · Q1 · meta-analysis/systematic review · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.25.09331-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12825209.xml](<../papers/fulltext/PMC12825209.xml>) — Effectiveness of transcutaneous spinal cord stimulation for lower limb rehabilitation in spinal cord injury: a systematic review. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01775-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12831105.xml](<../papers/fulltext/PMC12831105.xml>) — Advancements in Wearable Sensor Technologies for Health Monitoring in Terms of Clinical Applications, Rehabilitation, and Disease Risk Assessment: Systematic Review. • 2026 · Q1 · meta-analysis/systematic review · JMIR mHealth and uHealth · 10.2196/76084 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12832252.xml](<../papers/fulltext/PMC12832252.xml>) — Effects of robotic-assisted upper extremity therapy for stroke patients in different recovery phases: a systematic review and meta-analysis. • 2025 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2025.1640522 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12842942.xml](<../papers/fulltext/PMC12842942.xml>) — Effectiveness of Balance- and Strength-Based Exercise Interventions for Fall Prevention in Community-Dwelling Older Adults: A Systematic Review of Randomized Controlled Trials. • 2025 · Q1 · meta-analysis/systematic review · Life (Basel, Switzerland) · 10.3390/life16010041 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12842955.xml](<../papers/fulltext/PMC12842955.xml>) — Anxiety-Related Functional Dizziness: A Systematic Review of the Recent Evidence on Vestibular, Cognitive Behavioral, and Integrative Therapies. • 2026 · Q1 · meta-analysis/systematic review · Life (Basel, Switzerland) · 10.3390/life16010159 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12843007.xml](<../papers/fulltext/PMC12843007.xml>) — Cervical Spinal Cord Stimulation for Functional Rehabilitation After Spinal Cord Injury: A Systematic Review of Preclinical and Clinical Studies. • 2026 · Q1 · meta-analysis/systematic review · Life (Basel, Switzerland) · 10.3390/life16010179 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12843262.xml](<../papers/fulltext/PMC12843262.xml>) — Hybrid 12-Month Exoskeleton Training with Percutaneous Epidural Stimulation After Spinal Cord Injury. • 2026 · Q1 · other · Life (Basel, Switzerland) · 10.3390/life16010077 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12852232.xml](<../papers/fulltext/PMC12852232.xml>) — Effects of task-oriented training on balance, gait, and fall in older adults: A systematic review and meta-analysis of randomized controlled trials. • 2026 · Q1 · meta-analysis/systematic review · Aging clinical and experimental research · 10.1007/s40520-025-03303-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12853708.xml](<../papers/fulltext/PMC12853708.xml>) — Efficacy of bilateral soft exoskeleton training for people with subacute stroke: a randomized controlled trial. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01847-x • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12853913.xml](<../papers/fulltext/PMC12853913.xml>) — Can wearable real-time biofeedback gait training devices improve gait speed, balance, functional mobility and activities of daily living (ADL) in individuals post-stroke? A systematic review and meta-analysis of randomized controlled trials. • 2025 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01863-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12858533.xml](<../papers/fulltext/PMC12858533.xml>) — Effects of transcutaneous spinal stimulation with gait training on walking-related outcomes in stroke survivors: a systematic review. • 2026 · Q1 · meta-analysis/systematic review · Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology · 10.1007/s10072-026-08822-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12860182.xml](<../papers/fulltext/PMC12860182.xml>) — Adaptive control ankle robotics training durably improves gait biomechanics in chronic hemiparetic stroke and footdrop. • 2025 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01834-2 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12866071.xml](<../papers/fulltext/PMC12866071.xml>) — Robust neural network controller for a lower limb exoskeleton with minimal sensor configuration: a deep reinforcement learning approach with policy distillation. • 2025 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01854-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12871428.xml](<../papers/fulltext/PMC12871428.xml>) — Canadian Stroke Best Practice Recommendations: Rehabilitation, Recovery and Community Participation Following Stroke. Part One: Stroke Rehabilitation Planning for Optimal Care Delivery, 7th Edition Update 2025. • 2026 · Q1 · guideline · American journal of physical medicine & rehabilitation · 10.1097/phm.0000000000002802 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12891249.xml](<../papers/fulltext/PMC12891249.xml>) — Effectiveness of Functional Electrical Stimulation Assisted Locomotor Training on walking Outcomes Following Incomplete Spinal Cord Injury: Systematic Review and Meta-Analysis. • 2026 · Q1 · meta-analysis/systematic review · Neurorehabilitation and neural repair · 10.1177/15459683251395722 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12892712.xml](<../papers/fulltext/PMC12892712.xml>) — Novel lower limb robot-assisted gait phase stimulation enhances walking and balance in stroke patients: a pilot trial. • 2026 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-025-01871-x • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12895162.xml](<../papers/fulltext/PMC12895162.xml>) — Efficacy of Brain-Computer Interface Therapy for Upper Limb Rehabilitation in Chronic Stroke: Systematic Review and Meta-Analysis of Randomized Controlled Trials. • 2026 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/79132 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12928783.xml](<../papers/fulltext/PMC12928783.xml>) — Efficacy of Wearable Exoskeleton for Gait Recovery in Patients With Stroke: A Multicenter Randomized Controlled Trial. • 2026 · Q1 · RCT · Stroke · 10.1161/strokeaha.125.052763 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12931353.xml](<../papers/fulltext/PMC12931353.xml>) — Research progress in the use of botulinum toxin type a for post-stroke spasticity rehabilitation: a narrative review. • 2025 · Q1 · other · Annals of medicine · 10.1080/07853890.2025.2521427 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12933205.xml](<../papers/fulltext/PMC12933205.xml>) — Efficacy of extracorporeal shock wave therapy for post-stroke spasticity and dose-response analysis: a meta-analysis of randomized controlled trials. • 2025 · Q1 · meta-analysis/systematic review · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.25.08796-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12937938.xml](<../papers/fulltext/PMC12937938.xml>) — Digital and Intelligent Rehabilitation Technologies in Stroke and Neurological Disorders: A Systematic Review of Artificial Intelligence, Virtual Reality, Gamification, and Emerging Therapeutic Platforms in Neurorehabilitation. • 2026 · Q2 · meta-analysis/systematic review · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering13020195 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12940773.xml](<../papers/fulltext/PMC12940773.xml>) — Molecular Insights and Orthopedic Management in Muscular Dystrophies: A Comprehensive Review. • 2026 · Q1 · other · International journal of molecular sciences · 10.3390/ijms27041896 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12946608.xml](<../papers/fulltext/PMC12946608.xml>) — Cuneiform Nucleus Stimulation Can Assist Gait Training to Promote Locomotor Recovery in Individuals With Incomplete Tetraplegia. • 2026 · Q1 · other · Annals of neurology · 10.1002/ana.78026 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12958537.xml](<../papers/fulltext/PMC12958537.xml>) — Perturbation-based balance training on treadmills for falls prevention in older adults: a review of training protocols and reporting recommendations (ProRePBT). • 2026 · Q1 · meta-analysis/systematic review · BMC geriatrics · 10.1186/s12877-026-07124-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12963284.xml](<../papers/fulltext/PMC12963284.xml>) — Systematic review and meta-analysis reveal positive therapeutic effects of music in brain damage rehabilitation. • 2026 · Q1 · meta-analysis/systematic review · Frontiers in integrative neuroscience · 10.3389/fnint.2026.1720473 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12972736.xml](<../papers/fulltext/PMC12972736.xml>) — Optimal exercise modalities for enhancing motor function recovery after stroke: a Bayesian systematic review with pairwise and network meta-analyses. • 2026 · Q1 · meta-analysis/systematic review · EClinicalMedicine · 10.1016/j.eclinm.2026.103815 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12973721.xml](<../papers/fulltext/PMC12973721.xml>) — Walking rehabilitation in incomplete spinal cord injury: evaluating the impact of robotic exoskeleton-assisted training. • 2026 · Q1 · RCT · Biomedical engineering online · 10.1186/s12938-026-01532-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12988557.xml](<../papers/fulltext/PMC12988557.xml>) — Safety and Benefits of Moderate to High Intensity Aerobic Exercise During the Subacute Phase of Stroke: A Systematic Review and Meta-analysis. • 2026 · Q1 · meta-analysis/systematic review · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2025.100551 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC12997073.xml](<../papers/fulltext/PMC12997073.xml>) — Treatment dosage effects of treadmill-based exoskeletal robotic-assisted gait training in individuals with pediatric brain injuries: a systematic review and meta-analysis. • 2025 · Q1 · meta-analysis/systematic review · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.25.09048-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13005898.xml](<../papers/fulltext/PMC13005898.xml>) — Standardized International Manual of the Fugl-Meyer Assessment of Motor Function After Stroke. • 2026 · Q1 · other · Neurorehabilitation and neural repair · 10.1177/15459683251412300 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13023367.xml](<../papers/fulltext/PMC13023367.xml>) — Cueing-assisted gamified augmented-reality home rehabilitation for gait and balance in people with Parkinson disease: feasibility and effectiveness in the clinical pathway. • 2026 · Q1 · other · Physical therapy · 10.1093/ptj/pzag012 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13036891.xml](<../papers/fulltext/PMC13036891.xml>) — Effectiveness of technology-assisted cognitive interventions for post-stroke cognitive impairment: a systematic review and meta-analysis. • 2026 · Q1 · meta-analysis/systematic review · Systematic reviews · 10.1186/s13643-026-03076-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13041457.xml](<../papers/fulltext/PMC13041457.xml>) — Gait pattern stratification in persons with incomplete spinal cord injury: a data-driven approach. • 2026 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-01896-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13062741.xml](<../papers/fulltext/PMC13062741.xml>) — Robot-Assisted Therapy for Upper Limb Rehabilitation After Stroke: Umbrella Review. • 2026 · Q1 · meta-analysis/systematic review · Journal of medical Internet research · 10.2196/79363 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13065470.xml](<../papers/fulltext/PMC13065470.xml>) — How much and what type of exercises and training were provided to people with spinal cord injury as part of usual physiotherapy and occupational therapy in the SCI-MT Trial? • 2026 · Q1 · RCT · Spinal cord · 10.1038/s41393-026-01180-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13079713.xml](<../papers/fulltext/PMC13079713.xml>) — Explainable AI in healthcare: a systematic review of XAI use cases in imaging, diagnostics, and rehabilitation. • 2026 · Q1 · meta-analysis/systematic review · Frontiers in artificial intelligence · 10.3389/frai.2026.1749527 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13087406.xml](<../papers/fulltext/PMC13087406.xml>) — Space Physiology and Technology: Adaptations, Countermeasures, and Opportunities for Wearable Systems. • 2026 · Q1 · other · Cyborg and bionic systems (Washington, D.C.) · 10.34133/cbsystems.0477 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13101325.xml](<../papers/fulltext/PMC13101325.xml>) — Effect of an exosuit on daily life gait performance in individuals with incomplete spinal cord injury: a randomized controlled trial. • 2026 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-01941-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13107850.xml](<../papers/fulltext/PMC13107850.xml>) — Biomarkers of stroke recovery using EEG-based resting-state functional connectivity: a systematic review. • 2026 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-01928-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13141847.xml](<../papers/fulltext/PMC13141847.xml>) — Telemedicine and remote monitoring in neuromuscular diseases: Challenges and opportunities. • 2026 · Q1 · other · Journal of neuromuscular diseases · 10.1177/22143602251330436 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13144352.xml](<../papers/fulltext/PMC13144352.xml>) — Preliminary efficacy of cognitive multisensory rehabilitation for neuropathic pain in chronic spinal cord injury: a phase I randomized controlled trial. • 2026 · Q1 · RCT · Scientific reports · 10.1038/s41598-026-44859-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13149668.xml](<../papers/fulltext/PMC13149668.xml>) — Effectiveness of Blood Flow Restriction Training in Neurological Rehabilitation: A Systematic Review and Meta-analysis. • 2026 · Q1 · meta-analysis/systematic review · Sports medicine - open · 10.1186/s40798-026-01022-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13191083.xml](<../papers/fulltext/PMC13191083.xml>) — The effect of robot-assisted gait training on physical activity outcomes in people with spinal cord injury: A systematic review. • 2026 · Q1 · meta-analysis/systematic review · Clinical rehabilitation · 10.1177/02692155251411864 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13200509.xml](<../papers/fulltext/PMC13200509.xml>) — Association of Sleep Quality With Activity and Participation in Older Adults. • 2026 · Q1 · other · Archives of physical medicine and rehabilitation · 10.1016/j.apmr.2025.05.010 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13211788.xml](<../papers/fulltext/PMC13211788.xml>) — Exercise training promotes nerve cell repair and regeneration after spinal cord injury. • 2026 · Q1 · other · Neural regeneration research · 10.4103/nrr.nrr-d-24-01677 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13235155.xml](<../papers/fulltext/PMC13235155.xml>) — Lower limb active exoskeletons, exosuits, assistive devices and specifications: a scoping review. • 2026 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-01955-2 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13246647.xml](<../papers/fulltext/PMC13246647.xml>) — Smart exoskeleton-assisted rehabilitation after fracture surgery: closed-loop control, personalized load management, and integrated telemonitoring. • 2026 · Q1 · other · Frontiers in bioengineering and biotechnology · 10.3389/fbioe.2026.1792573 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13261833.xml](<../papers/fulltext/PMC13261833.xml>) — The past, present and future of control architectures in lower-limb cable-driven robots for gait rehabilitation. • 2026 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-01982-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13330311.xml](<../papers/fulltext/PMC13330311.xml>) — Post-stroke lower limb rehabilitation: a comparative study between exoskeleton robots and traditional gait training. • 2026 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-02006-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13379380.xml](<../papers/fulltext/PMC13379380.xml>) — Enhancing sit-to-stand transitions and walking efficiency in older adults with a soft robotic suit. • 2026 · Q1 · other · Nature communications · 10.1038/s41467-026-75528-1 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13403179.xml](<../papers/fulltext/PMC13403179.xml>) — Implementation of a gait and balance battery of outcome measures in an inpatient rehabilitation hospital. • 2026 · Q1 · other · Physical Therapy · 10.1093/ptj/pzag059 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13403188.xml](<../papers/fulltext/PMC13403188.xml>) — Clinical practice guideline for physical therapist management of total knee arthroplasty: revision 2026. • 2026 · Q1 · guideline · Physical therapy · 10.1093/ptj/pzag058 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13416494.xml](<../papers/fulltext/PMC13416494.xml>) — Clinical outcomes of rehabilitation with a robotic anthropomorphic exoskeleton in patients with motor-incomplete spinal cord injury: a multicenter randomized controlled trial. • 2026 · Q1 · RCT · European journal of physical and rehabilitation medicine · 10.23736/s1973-9087.26.09085-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13422473.xml](<../papers/fulltext/PMC13422473.xml>) — Transspinal stimulation preceding step training reorganizes spinal locomotor circuits in human spinal cord injury: a randomized sham-controlled clinical trial. • 2026 · Q1 · RCT · Frontiers in neural circuits · 10.3389/fncir.2026.1876368 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13441877.xml](<../papers/fulltext/PMC13441877.xml>) — Wearable powered overground exoskeleton reduces dose-dependently the spasticity in individuals with spinal cord injury. • 2026 · Q1 · other · Spinal cord · 10.1038/s41393-026-01181-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13468719.xml](<../papers/fulltext/PMC13468719.xml>) — A Systematic Review on Haptic Feedback in Medical Robotics: Technologies, Applications, Clinical Translation, and an Information-Oriented Perspective. • 2026 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s26154824 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13549587.xml](<../papers/fulltext/PMC13549587.xml>) — At-Home BCI Rehabilitation Therapy for Chronic Upper Extremity Deficit After Stroke (BCI-REHAB): A Randomized Trial. • 2026 · Q1 · RCT · Stroke (Hoboken, N.J.) · 10.1161/svin.126.002345 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13592838.xml](<../papers/fulltext/PMC13592838.xml>) — Clustering of Sedentary Behavior and Longitudinal Changes in Patients With Stroke Undergoing Rehabilitation. • 2026 · Q1 · other · Journal of neurologic physical therapy : JNPT · 10.1097/npt.0000000000000559 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13673596.xml](<../papers/fulltext/PMC13673596.xml>) — Biomechanical effects of powered knee orthoses and articulated ankle-foot orthoses in people with diparetic cerebral palsy: a pilot study. • 2026 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-026-02098-0 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13725064.xml](<../papers/fulltext/PMC13725064.xml>) — American Academy of Pain Medicine consensus guidelines on neuromodulation technologies and neurocomputer interfaces for pain management and functional recovery. • 2026 · Q1 · guideline · Pain medicine (Malden, Mass.) · 10.1093/pm/pnag076 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC13809254.xml](<../papers/fulltext/PMC13809254.xml>) — Unveiling the Clinical Impact of Lower Limb Robotic Devices in Neurorehabilitation: An Umbrella Review. • 2026 · Q2 · meta-analysis/systematic review · Annals of biomedical engineering · 10.1007/s10439-026-04150-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC4373251.xml](<../papers/fulltext/PMC4373251.xml>) — Clinical application of the Hybrid Assistive Limb (HAL) for gait training-a systematic review. • 2015 · Q1 · meta-analysis/systematic review · Frontiers in systems neuroscience · 10.3389/fnsys.2015.00048 • Historical XML. Review via the archive. Excluded by the active year filter.

- [papers/fulltext/PMC4604762.xml](<../papers/fulltext/PMC4604762.xml>) — Gait speed using powered robotic exoskeletons after spinal cord injury: a systematic review and correlational study. • 2015 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-015-0074-9 • Historical XML. Review via the archive. Excluded by the active year filter.

- [papers/fulltext/PMC4898381.xml](<../papers/fulltext/PMC4898381.xml>) — Powered robotic exoskeletons in post-stroke rehabilitation of gait: a scoping review. • 2016 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-016-0162-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5040717.xml](<../papers/fulltext/PMC5040717.xml>) — Mechatronic Wearable Exoskeletons for Bionic Bipedal Standing and Walking: A New Synthetic Approach. • 2016 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2016.00343 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5110426.xml](<../papers/fulltext/PMC5110426.xml>) — The Effectiveness and Safety of Exoskeletons as Assistive and Rehabilitation Devices in the Treatment of Neurologic Gait Disorders in Patients with Spinal Cord Injury: A Systematic Review. • 2016 · Q1 · meta-analysis/systematic review · Global spine journal · 10.1055/s-0036-1593805 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5363005.xml](<../papers/fulltext/PMC5363005.xml>) — Robot-assisted gait training (Lokomat) improves walking function and activity in people with spinal cord injury: a systematic review. • 2017 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-017-0232-3 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5387335.xml](<../papers/fulltext/PMC5387335.xml>) — Overground vs. treadmill-based robotic gait training to improve seated balance in people with motor-complete spinal cord injury: a case report. • 2017 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-017-0236-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5426259.xml](<../papers/fulltext/PMC5426259.xml>) — Feasibility of Rehabilitation Training With a Newly Developed, Portable, Gait Assistive Robot for Balance Function in Hemiplegic Patients. • 2017 · Q1 · other · Annals of rehabilitation medicine · 10.5535/arm.2017.41.2.178 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5440028.xml](<../papers/fulltext/PMC5440028.xml>) — Robot-assisted gait training for stroke patients: current state of the art and perspectives of robotics. • 2017 · Q2 · other · Neuropsychiatric disease and treatment · 10.2147/ndt.s114102 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5477376.xml](<../papers/fulltext/PMC5477376.xml>) — Results of the first interim analysis of the RAPPER II trial in patients with spinal cord injury: ambulation and functional exercise programs in the REX powered walking aid. • 2017 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-017-0274-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5732998.xml](<../papers/fulltext/PMC5732998.xml>) — A Framework for Measuring the Progress in Exoskeleton Skills in People with Complete Spinal Cord Injury. • 2017 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2017.00699 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5751847.xml](<../papers/fulltext/PMC5751847.xml>) — Volition-adaptive control for gait training using wearable exoskeleton: preliminary tests with incomplete spinal cord injury individuals. • 2018 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-017-0345-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5868134.xml](<../papers/fulltext/PMC5868134.xml>) — Automatic Setting Procedure for Exoskeleton-Assisted Overground Gait: Proof of Concept on Stroke Population. • 2018 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2018.00010 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5889593.xml](<../papers/fulltext/PMC5889593.xml>) — Advanced Robotic Therapy Integrated Centers (ARTIC): an international collaboration facilitating the application of rehabilitation technologies. • 2018 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-018-0366-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5900382.xml](<../papers/fulltext/PMC5900382.xml>) — Technological Approaches for Neurorehabilitation: From Robotic Devices to Brain Stimulation and Beyond. • 2018 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2018.00212 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC5987051.xml](<../papers/fulltext/PMC5987051.xml>) — Recent developments and challenges of lower extremity exoskeletons. • 2016 · Q1 · other · Journal of orthopaedic translation · 10.1016/j.jot.2015.09.007 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6090052.xml](<../papers/fulltext/PMC6090052.xml>) — Electromyography Assessment During Gait in a Robotic Exoskeleton for Acute Stroke. • 2018 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2018.00630 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6153133.xml](<../papers/fulltext/PMC6153133.xml>) — Robotic exoskeletons: The current pros and cons. • 2018 · Q2 · other · World journal of orthopedics · 10.5312/wjo.v9.i9.112 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6211123.xml](<../papers/fulltext/PMC6211123.xml>) — EEG-Based Control for Upper and Lower Limb Exoskeletons and Prostheses: A Systematic Review. • 2018 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s18103342 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6245830.xml](<../papers/fulltext/PMC6245830.xml>) — Overground walking with a robotic exoskeleton elicits trunk muscle activity in people with high-thoracic motor-complete spinal cord injury. • 2018 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-018-0453-0 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6291941.xml](<../papers/fulltext/PMC6291941.xml>) — Evaluation of the Keeogo exoskeleton for assisting ambulatory activities in people with multiple sclerosis: an open-label, randomized, cross-over trial. • 2018 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-018-0468-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6379377.xml](<../papers/fulltext/PMC6379377.xml>) — Effects of (music-based) rhythmic auditory cueing training on gait and posture post-stroke: A systematic review & dose-response meta-analysis. • 2019 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-019-38723-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6450263.xml](<../papers/fulltext/PMC6450263.xml>) — A Randomized and Controlled Crossover Study Investigating the Improvement of Walking and Posture Functions in Chronic Stroke Patients Using HAL Exoskeleton - The HALESTRO Study (HAL-Exoskeleton STROke Study). • 2019 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2019.00259 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6561323.xml](<../papers/fulltext/PMC6561323.xml>) — Current State and Future Prospects of EEG and fNIRS in Robot-Assisted Gait Rehabilitation: A Brief Review. • 2019 · Q1 · other · Frontiers in human neuroscience · 10.3389/fnhum.2019.00172 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6642539.xml](<../papers/fulltext/PMC6642539.xml>) — Perspectives of people with spinal cord injury learning to walk using a powered exoskeleton. • 2019 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-019-0565-1 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6682279.xml](<../papers/fulltext/PMC6682279.xml>) — Walking With a Robotic Exoskeleton Does Not Mimic Natural Gait: A Within-Subjects Study. • 2019 · Q1 · other · JMIR rehabilitation and assistive technologies · 10.2196/11023 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6744683.xml](<../papers/fulltext/PMC6744683.xml>) — Combining transcranial direct-current stimulation with gait training in patients with neurological disorders: a systematic review. • 2019 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-019-0591-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6864796.xml](<../papers/fulltext/PMC6864796.xml>) — Feasibility of a Sensor-Based Gait Event Detection Algorithm for Triggering Functional Electrical Stimulation during Robot-Assisted Gait Training. • 2019 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s19214804 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6867720.xml](<../papers/fulltext/PMC6867720.xml>) — Overground exoskeletons may boost neuroplasticity in myotonic dystrophy type 1 rehabilitation: A case report. • 2019 · Q2 · other · Medicine · 10.1097/md.0000000000017582 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6868817.xml](<../papers/fulltext/PMC6868817.xml>) — Retraining walking over ground in a powered exoskeleton after spinal cord injury: a prospective cohort study to examine functional gains and neuroplasticity. • 2019 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-019-0585-x • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6937042.xml](<../papers/fulltext/PMC6937042.xml>) — Obstacle avoidance training for individuals with stroke: a systematic review and meta-analysis. • 2019 · Q1 · meta-analysis/systematic review · BMJ open · 10.1136/bmjopen-2018-028873 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6974798.xml](<../papers/fulltext/PMC6974798.xml>) — Effects of Exoskeleton Gait Training on Balance, Load Distribution, and Functional Status in Stroke: A Randomized Controlled Trial. • 2019 · Q2 · RCT · Frontiers in neurology · 10.3389/fneur.2019.01344 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6987474.xml](<../papers/fulltext/PMC6987474.xml>) — Effects of Gait Treatment With a Single-Leg Hybrid Assistive Limb System After Acute Stroke: A Non-randomized Clinical Trial. • 2019 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2019.01389 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC6988257.xml](<../papers/fulltext/PMC6988257.xml>) — Exoskeleton for post-stroke recovery of ambulation (ExStRA): study protocol for a mixed-methods study investigating the efficacy and acceptance of an exoskeleton-based physical therapy program during stroke inpatient rehabilitation. • 2020 · Q2 · other · BMC neurology · 10.1186/s12883-020-1617-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7048283.xml](<../papers/fulltext/PMC7048283.xml>) — A randomized controlled study incorporating an electromechanical gait machine, the Hybrid Assistive Limb, in gait training of patients with severe limitations in walking in the subacute phase after stroke. • 2020 · Q1 · RCT · PloS one · 10.1371/journal.pone.0229707 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7115057.xml](<../papers/fulltext/PMC7115057.xml>) — Effects of Robot-Assisted Gait Training in Individuals with Spinal Cord Injury: A Meta-analysis. • 2020 · Q2 · meta-analysis/systematic review · BioMed research international · 10.1155/2020/2102785 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7136555.xml](<../papers/fulltext/PMC7136555.xml>) — Muscular Activity Modulation During Post-operative Walking With Hybrid Assistive Limb (HAL) in a Patient With Thoracic Myelopathy Due to Ossification of Posterior Longitudinal Ligament: A Case Report. • 2020 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2020.00102 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7160316.xml](<../papers/fulltext/PMC7160316.xml>) — Biofeedback Core Exercise Using Hybrid Assistive Limb for Physical Frailty Patients With or Without Parkinson's Disease. • 2020 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2020.00215 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7199547.xml](<../papers/fulltext/PMC7199547.xml>) — Physiotherapists' Experiences Using the Ekso Bionic Exoskeleton with Patients in a Neurological Rehabilitation Hospital: A Qualitative Study. • 2020 · Q2 · other · Rehabilitation research and practice · 10.1155/2020/2939573 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7214138.xml](<../papers/fulltext/PMC7214138.xml>) — Energy Efficiency and Patient Satisfaction of Gait With Knee-Ankle-Foot Orthosis and Robot (ReWalk)-Assisted Gait in Patients With Spinal Cord Injury. • 2020 · Q1 · other · Annals of rehabilitation medicine · 10.5535/arm.2020.44.2.131 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7249659.xml](<../papers/fulltext/PMC7249659.xml>) — Assessment of an Assistive Control Approach Applied in an Active Knee Orthosis Plus Walker for Post-Stroke Gait Rehabilitation. • 2020 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s20092452 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7301475.xml](<../papers/fulltext/PMC7301475.xml>) — The ReWalk ReStore™ soft robotic exosuit: a multi-site clinical trial of the safety, reliability, and feasibility of exosuit-augmented post-stroke gait rehabilitation. • 2020 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-020-00702-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7333257.xml](<../papers/fulltext/PMC7333257.xml>) — Gait improvements by assisting hip movements with the robot in children with cerebral palsy: a pilot randomized controlled trial. • 2020 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-020-00712-3 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7344195.xml](<../papers/fulltext/PMC7344195.xml>) — A Systematic Review Establishing the Current State-of-the-Art, the Limitations, and the DESIRED Checklist in Studies of Direct Neural Interfacing With Robotic Gait Devices in Stroke Rehabilitation. • 2020 · Q2 · meta-analysis/systematic review · Frontiers in neuroscience · 10.3389/fnins.2020.00578 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7349052.xml](<../papers/fulltext/PMC7349052.xml>) — Gait Event Detection for Stroke Patients during Robot-Assisted Gait Training. • 2020 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s20123399 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7353901.xml](<../papers/fulltext/PMC7353901.xml>) — Dropped Head Syndrome Attenuation by Hybrid Assistive Limb: A Preliminary Study of Three Cases on Cervical Alignment during Walking. • 2020 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina56060291 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7418323.xml](<../papers/fulltext/PMC7418323.xml>) — Passive, yet not inactive: robotic exoskeleton walking increases cortical activation dependent on task. • 2020 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-020-00739-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7515902.xml](<../papers/fulltext/PMC7515902.xml>) — Exoskeleton home and community use in people with complete spinal cord injury. • 2020 · Q1 · other · Scientific reports · 10.1038/s41598-020-72397-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7643017.xml](<../papers/fulltext/PMC7643017.xml>) — Robotic Rehabilitation and Multimodal Instrumented Assessment of Post-stroke Elbow Motor Functions-A Randomized Controlled Trial Protocol. • 2020 · Q2 · RCT · Frontiers in neurology · 10.3389/fneur.2020.587293 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7661791.xml](<../papers/fulltext/PMC7661791.xml>) — Robotic Exoskeleton Gait Training During Acute Stroke Inpatient Rehabilitation. • 2020 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2020.581815 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7663499.xml](<../papers/fulltext/PMC7663499.xml>) — A Kinematic Model of a Humanoid Lower Limb Exoskeleton with Hydraulic Actuators. • 2020 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s20216116 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7762323.xml](<../papers/fulltext/PMC7762323.xml>) — Effect of the Hybrid Assistive Limb on the Gait Pattern for Cerebral Palsy. • 2020 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina56120673 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7805715.xml](<../papers/fulltext/PMC7805715.xml>) — Mobility Skills With Exoskeletal-Assisted Walking in Persons With SCI: Results From a Three Center Randomized Clinical Trial. • 2020 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2020.00093 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7805916.xml](<../papers/fulltext/PMC7805916.xml>) — Occurrence and Type of Adverse Events During the Use of Stationary Gait Robots-A Systematic Literature Review. • 2020 · Q2 · meta-analysis/systematic review · Frontiers in robotics and AI · 10.3389/frobt.2020.557606 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7828606.xml](<../papers/fulltext/PMC7828606.xml>) — Review of Current Spinal Robotic Orthoses. • 2021 · Q1 · other · Healthcare (Basel, Switzerland) · 10.3390/healthcare9010070 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7830339.xml](<../papers/fulltext/PMC7830339.xml>) — Gait Recovery with an Overground Powered Exoskeleton: A Randomized Controlled Trial on Subacute Stroke Subjects. • 2021 · Q2 · RCT · Brain sciences · 10.3390/brainsci11010104 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7852187.xml](<../papers/fulltext/PMC7852187.xml>) — Systematic review on wearable lower-limb exoskeletons for gait training in neuromuscular impairments. • 2021 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00815-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7867438.xml](<../papers/fulltext/PMC7867438.xml>) — Novel Human-Centered Robotics: Towards an Automated Process for Neurorehabilitation. • 2021 · Q2 · other · Neurology research international · 10.1155/2021/6690715 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7905648.xml](<../papers/fulltext/PMC7905648.xml>) — The Kickstart Walk Assist System for improving balance and walking function in stroke survivors: a feasibility study. • 2021 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-020-00795-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7930505.xml](<../papers/fulltext/PMC7930505.xml>) — Wearable robotic exoskeleton for gait reconstruction in patients with spinal cord injury: A literature review. • 2021 · Q1 · other · Journal of orthopaedic translation · 10.1016/j.jot.2021.01.001 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7958945.xml](<../papers/fulltext/PMC7958945.xml>) — Biomechanical Analysis in Five Bar Linkage Prototype Machine of Gait Training and Rehabilitation by IMU Sensor and Electromyography. • 2021 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s21051726 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC7984980.xml](<../papers/fulltext/PMC7984980.xml>) — Nonsurgical Treatment Options for Muscle Contractures in Individuals With Neurologic Disorders: A Systematic Review With Meta-Analysis. • 2021 · Q1 · meta-analysis/systematic review · Archives of rehabilitation research and clinical translation · 10.1016/j.arrct.2021.100104 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8002375.xml](<../papers/fulltext/PMC8002375.xml>) — Overground Robot-Assisted Gait Training for Pediatric Cerebral Palsy. • 2021 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s21062087 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8003246.xml](<../papers/fulltext/PMC8003246.xml>) — Artificial Intelligence-Based Wearable Robotic Exoskeletons for Upper Limb Rehabilitation: A Review. • 2021 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s21062146 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8007419.xml](<../papers/fulltext/PMC8007419.xml>) — Effects of Wearable Powered Exoskeletal Training on Functional Mobility, Physiological Health and Quality of Life in Non-ambulatory Spinal Cord Injury Patients. • 2021 · Q2 · other · Journal of Korean medical science · 10.3346/jkms.2021.36.e80 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8044802.xml](<../papers/fulltext/PMC8044802.xml>) — Analysis of Gait Motion Changes by Intervention Using Robot Suit Hybrid Assistive Limb (HAL) in Myelopathy Patients After Decompression Surgery for Ossification of Posterior Longitudinal Ligament. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.650118 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8052671.xml](<../papers/fulltext/PMC8052671.xml>) — Effect of robotic-assisted gait training on objective biomechanical measures of gait in persons post-stroke: a systematic review and meta-analysis. • 2021 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00857-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8066552.xml](<../papers/fulltext/PMC8066552.xml>) — Functional Gait Recovery after a Combination of Conventional Therapy and Overground Robot-Assisted Gait Training Is Not Associated with Significant Changes in Muscle Activation Pattern: An EMG Preliminary Study on Subjects Subacute Post Stroke. • 2021 · Q2 · other · Brain sciences · 10.3390/brainsci11040448 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8066876.xml](<../papers/fulltext/PMC8066876.xml>) — Effects of Transcranial Direct Current Stimulation Combined with Physiotherapy on Gait Pattern, Balance, and Functionality in Stroke Patients. A Systematic Review. • 2021 · Q2 · meta-analysis/systematic review · Diagnostics (Basel, Switzerland) · 10.3390/diagnostics11040656 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8076547.xml](<../papers/fulltext/PMC8076547.xml>) — A Real-Time Stability Control Method Through sEMG Interface for Lower Extremity Rehabilitation Exoskeletons. • 2021 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2021.645374 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8100236.xml](<../papers/fulltext/PMC8100236.xml>) — Impact of Intensive Gait Training With and Without Electromechanical Assistance in the Chronic Phase After Stroke-A Multi-Arm Randomized Controlled Trial With a 6 and 12 Months Follow Up. • 2021 · Q2 · RCT · Frontiers in neuroscience · 10.3389/fnins.2021.660726 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8101163.xml](<../papers/fulltext/PMC8101163.xml>) — Evidence of neuroplasticity with robotic hand exoskeleton for post-stroke rehabilitation: a randomized controlled trial. • 2021 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00867-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8111011.xml](<../papers/fulltext/PMC8111011.xml>) — A Muscle-First, Electromechanical Hybrid Gait Restoration System in People With Spinal Cord Injury. • 2021 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2021.645588 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8124924.xml](<../papers/fulltext/PMC8124924.xml>) — The Effects of Powered Exoskeleton Gait Training on Cardiovascular Function and Gait Performance: A Systematic Review. • 2021 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s21093207 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8146689.xml](<../papers/fulltext/PMC8146689.xml>) — Exoskeleton-assisted walking improves pulmonary function and walking parameters among individuals with spinal cord injury: a randomized controlled pilot study. • 2021 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00880-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8153467.xml](<../papers/fulltext/PMC8153467.xml>) — Effectiveness of powered exoskeleton use on gait in individuals with cerebral palsy: A systematic review. • 2021 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0252193 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8156914.xml](<../papers/fulltext/PMC8156914.xml>) — Wearable Devices for Biofeedback Rehabilitation: A Systematic Review and Meta-Analysis to Design Application Rules and Estimate the Effectiveness on Balance and Gait Outcomes in Neurological Diseases. • 2021 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s21103444 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8186497.xml](<../papers/fulltext/PMC8186497.xml>) — The Effects of Transcranial Direct Current Stimulation on Balance and Gait in Stroke Patients: A Systematic Review and Meta-Analysis. • 2021 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2021.650925 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8199397.xml](<../papers/fulltext/PMC8199397.xml>) — Exercise training using hybrid assistive limb (HAL) lumbar type for locomotive syndrome: a pilot study. • 2021 · Q2 · other · BMC musculoskeletal disorders · 10.1186/s12891-021-04421-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8249803.xml](<../papers/fulltext/PMC8249803.xml>) — A Pediatric Knee Exoskeleton With Real-Time Adaptive Control for Overground Walking in Ambulatory Individuals With Cerebral Palsy. • 2021 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2021.702137 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8258116.xml](<../papers/fulltext/PMC8258116.xml>) — Robotic Home-Based Rehabilitation Systems Design: From a Literature Review to a Conceptual Framework for Community-Based Remote Therapy During COVID-19 Pandemic. • 2021 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2021.612331 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8258705.xml](<../papers/fulltext/PMC8258705.xml>) — Influence of hybrid assistive limb gait training on spatial muscle activation patterns in spinal muscular atrophy type III. • 2021 · Q1 · other · F1000Research · 10.12688/f1000research.50951.2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8261928.xml](<../papers/fulltext/PMC8261928.xml>) — Cybernic treatment with wearable cyborg Hybrid Assistive Limb (HAL) improves ambulatory function in patients with slowly progressive rare neuromuscular diseases: a multicentre, randomised, controlled crossover trial for efficacy and safety (NCY-3001). • 2021 · Q1 · RCT · Orphanet journal of rare diseases · 10.1186/s13023-021-01928-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8289887.xml](<../papers/fulltext/PMC8289887.xml>) — The Effect of Robotic Assisted Gait Training With Lokomat® on Balance Control After Stroke: Systematic Review and Meta-Analysis. • 2021 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2021.661815 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8293335.xml](<../papers/fulltext/PMC8293335.xml>) — Experimental Protocol to Assess Neuromuscular Plasticity Induced by an Exoskeleton Training Session. • 2021 · Q2 · other · Methods and protocols · 10.3390/mps4030048 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8293657.xml](<../papers/fulltext/PMC8293657.xml>) — Effect of robotic exoskeleton gait training during acute stroke on functional ambulation. • 2021 · Q2 · other · NeuroRehabilitation · 10.3233/nre-210010 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8306232.xml](<../papers/fulltext/PMC8306232.xml>) — Robot-Assisted Gait Training in Patients with Multiple Sclerosis: A Randomized Controlled Crossover Trial. • 2021 · Q2 · RCT · Medicina (Kaunas, Lithuania) · 10.3390/medicina57070713 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8309837.xml](<../papers/fulltext/PMC8309837.xml>) — Wearable Robotic Gait Training in Persons with Multiple Sclerosis: A Satisfaction Study. • 2021 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s21144940 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8326457.xml](<../papers/fulltext/PMC8326457.xml>) — Reinforcement Learning and Control of a Lower Extremity Exoskeleton for Squat Assistance. • 2021 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2021.702845 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8326794.xml](<../papers/fulltext/PMC8326794.xml>) — Outcomes of a Multicenter Safety and Efficacy Study of the SuitX Phoenix Powered Exoskeleton for Ambulation by Patients With Spinal Cord Injury. • 2021 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2021.689751 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8338874.xml](<../papers/fulltext/PMC8338874.xml>) — Advanced rehabilitation technology in orthopaedics-a narrative review. • 2021 · Q1 · other · International orthopaedics · 10.1007/s00264-020-04814-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8419710.xml](<../papers/fulltext/PMC8419710.xml>) — Efficacy of a Novel Exoskeletal Robot for Locomotor Rehabilitation in Stroke Patients: A Multi-center, Non-inferiority, Randomized Controlled Trial. • 2021 · Q1 · RCT · Frontiers in aging neuroscience · 10.3389/fnagi.2021.706569 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8420060.xml](<../papers/fulltext/PMC8420060.xml>) — Robotic devices for paediatric rehabilitation: a review of design features. • 2021 · Q1 · other · Biomedical engineering online · 10.1186/s12938-021-00920-5 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8426634.xml](<../papers/fulltext/PMC8426634.xml>) — Improved Physiological Gait in Acute and Chronic SCI Patients After Training With Wearable Cyborg Hybrid Assistive Limb. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.723206 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8442911.xml](<../papers/fulltext/PMC8442911.xml>) — Utilization of Robotic Exoskeleton for Overground Walking in Acute and Chronic Stroke. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.689363 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8483298.xml](<../papers/fulltext/PMC8483298.xml>) — Outcome measures used in trials on gait rehabilitation in multiple sclerosis: A systematic literature review. • 2021 · Q1 · meta-analysis/systematic review · PloS one · 10.1371/journal.pone.0257809 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8498038.xml](<../papers/fulltext/PMC8498038.xml>) — Versatile Dynamic Motion Generation Framework: Demonstration With a Crutch-Less Exoskeleton on Real-Life Obstacles at the Cybathlon 2020 With a Complete Paraplegic Person. • 2021 · Q2 · other · Frontiers in robotics and AI · 10.3389/frobt.2021.723780 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8502504.xml](<../papers/fulltext/PMC8502504.xml>) — Efficacy of an exoskeleton-based physical therapy program for non-ambulatory patients during subacute stroke rehabilitation: a randomized controlled trial. • 2021 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00942-z • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8511922.xml](<../papers/fulltext/PMC8511922.xml>) — Effect of Training With the Hybrid Assistive Limb on Gait Cycle Kinematics After Total Knee Arthroplasty. • 2021 · Q2 · other · Geriatric orthopaedic surgery & rehabilitation · 10.1177/21514593211049075 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8513086.xml](<../papers/fulltext/PMC8513086.xml>) — Development of a Low-Cost Open-Source Measurement System for Joint Angle Estimation. • 2021 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s21196477 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8529015.xml](<../papers/fulltext/PMC8529015.xml>) — User-Centered Design and Development of the Modular TWIN Lower Limb Exoskeleton. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.709731 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8578862.xml](<../papers/fulltext/PMC8578862.xml>) — Rehabilitation of Acute Vs. Chronic Patients With Spinal Cord Injury With a Neurologically Controlled Hybrid Assistive Limb Exoskeleton: Is There a Difference in Outcome? • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.728327 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8584883.xml](<../papers/fulltext/PMC8584883.xml>) — Effects of Robotic-Assisted Gait Training in Children and Adolescents with Cerebral Palsy: A Network Meta-Analysis. • 2021 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm10214908 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8613200.xml](<../papers/fulltext/PMC8613200.xml>) — Abnormal synergistic gait mitigation in acute stroke using an innovative ankle-knee-hip interlimb humanoid robot: a preliminary randomized controlled trial. • 2021 · Q1 · RCT · Scientific reports · 10.1038/s41598-021-01959-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8638733.xml](<../papers/fulltext/PMC8638733.xml>) — Exoskeleton gait training to improve lower urinary tract function in people with motor-complete spinal cord injury: A randomized pilot trial. • 2021 · Q1 · RCT · Journal of rehabilitation medicine · 10.2340/16501977-2864 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8640241.xml](<../papers/fulltext/PMC8640241.xml>) — The Effect and Dose-Response of Functional Electrical Stimulation Cycling Training on Spasticity in Individuals With Spinal Cord Injury: A Systematic Review With Meta-Analysis. • 2021 · Q2 · meta-analysis/systematic review · Frontiers in physiology · 10.3389/fphys.2021.756200 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8652111.xml](<../papers/fulltext/PMC8652111.xml>) — ATLAS2030 Pediatric Gait Exoskeleton: Changes on Range of Motion, Strength and Spasticity in Children With Cerebral Palsy. A Case Series Study. • 2021 · Q1 · other · Frontiers in pediatrics · 10.3389/fped.2021.753226 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8654102.xml](<../papers/fulltext/PMC8654102.xml>) — Exercise for Neuropathic Pain: A Systematic Review and Expert Consensus. • 2021 · Q1 · meta-analysis/systematic review · Frontiers in medicine · 10.3389/fmed.2021.756940 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8658177.xml](<../papers/fulltext/PMC8658177.xml>) — Stage 2: Who Are the Best Candidates for Robotic Gait Training Rehabilitation in Hemiparetic Stroke? • 2021 · Q2 · other · Journal of clinical medicine · 10.3390/jcm10235715 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8659941.xml](<../papers/fulltext/PMC8659941.xml>) — The Effects of Over-Ground Robot-Assisted Gait Training for Children with Ataxic Cerebral Palsy: A Case Report. • 2021 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s21237875 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8663633.xml](<../papers/fulltext/PMC8663633.xml>) — Robotic Exoskeleton Gait Training in Stroke: An Electromyography-Based Evaluation. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.733738 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8684617.xml](<../papers/fulltext/PMC8684617.xml>) — Prediction of robotic neurorehabilitation functional ambulatory outcome in patients with neurological disorders. • 2021 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00965-6 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8708562.xml](<../papers/fulltext/PMC8708562.xml>) — Effects of Combining Online Anodal Transcranial Direct Current Stimulation and Gait Training in Stroke Patients: A Systematic Review and Meta-Analysis. • 2021 · Q1 · meta-analysis/systematic review · Frontiers in human neuroscience · 10.3389/fnhum.2021.782305 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8709973.xml](<../papers/fulltext/PMC8709973.xml>) — Physiotherapy using a free-standing robotic exoskeleton for patients with spinal cord injury: a feasibility study. • 2021 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00967-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8710022.xml](<../papers/fulltext/PMC8710022.xml>) — Patient, carer, and staff perceptions of robotics in motor rehabilitation: a systematic review and qualitative meta-synthesis. • 2021 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00976-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8711150.xml](<../papers/fulltext/PMC8711150.xml>) — Ankle resistance with a unilateral soft exosuit increases plantarflexor effort during pushoff in unimpaired individuals. • 2021 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00966-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8714451.xml](<../papers/fulltext/PMC8714451.xml>) — The effect of pelvic movements of a gait training system for stroke patients: a single blind, randomized, parallel study. • 2021 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-021-00964-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8732368.xml](<../papers/fulltext/PMC8732368.xml>) — Effects of Robot-Assisted Therapy on Gait Parameters in Pediatric Patients With Spastic Cerebral Palsy. • 2021 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2021.724009 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8738840.xml](<../papers/fulltext/PMC8738840.xml>) — The role of electrical stimulation for rehabilitation and regeneration after spinal cord injury. • 2022 · Q1 · other · Journal of orthopaedics and traumatology : official journal of the Italian Society of Orthopaedics and Traumatology · 10.1186/s10195-021-00623-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8753526.xml](<../papers/fulltext/PMC8753526.xml>) — Ginseng extract and ginsenosides improve neurological function and promote antioxidant effects in rats with spinal cord injury: A meta-analysis and systematic review. • 2022 · Q1 · meta-analysis/systematic review · Journal of ginseng research · 10.1016/j.jgr.2021.05.009 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8794144.xml](<../papers/fulltext/PMC8794144.xml>) — Biomechanical differences between able-bodied and spinal cord injured individuals walking in an overground robotic exoskeleton. • 2022 · Q1 · other · PloS one · 10.1371/journal.pone.0262915 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8797539.xml](<../papers/fulltext/PMC8797539.xml>) — The improvement of the lower limb exoskeletons on the gait of patients with spinal cord injury: A protocol for systematic review and meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Medicine · 10.1097/md.0000000000028709 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8817500.xml](<../papers/fulltext/PMC8817500.xml>) — A randomized clinical control study on the efficacy of three-dimensional upper limb robotic exoskeleton training in chronic stroke. • 2022 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-00991-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8917333.xml](<../papers/fulltext/PMC8917333.xml>) — Gamified Neurorehabilitation Strategies for Post-stroke Motor Recovery: Challenges and Advantages. • 2022 · Q1 · other · Current neurology and neuroscience reports · 10.1007/s11910-022-01181-y • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8922901.xml](<../papers/fulltext/PMC8922901.xml>) — Overground robotic training effects on walking and secondary health conditions in individuals with spinal cord injury: systematic review. • 2022 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01003-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8949312.xml](<../papers/fulltext/PMC8949312.xml>) — Effectiveness of Constraint-Induced Movement Therapy (CIMT) on Balance and Functional Mobility in the Stroke Population: A Systematic Review and Meta-Analysis. • 2022 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare10030495 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8951068.xml](<../papers/fulltext/PMC8951068.xml>) — Two-Month Individually Supervised Exercise Therapy Improves Walking Speed, Step Length, and Temporal Gait Symmetry in Chronic Stroke Patients: A before-after Trial. • 2022 · Q1 · other · Healthcare (Basel, Switzerland) · 10.3390/healthcare10030527 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8954494.xml](<../papers/fulltext/PMC8954494.xml>) — Exoskeletons for Mobility after Spinal Cord Injury: A Personalized Embodied Approach. • 2022 · Q1 · other · Journal of personalized medicine · 10.3390/jpm12030380 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8955947.xml](<../papers/fulltext/PMC8955947.xml>) — Development of a New Ankle Joint Hybrid Assistive Limb. • 2022 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina58030395 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8959106.xml](<../papers/fulltext/PMC8959106.xml>) — Effects of Individualized Gait Rehabilitation Robotics for Gait Training on Hemiplegic Patients: Before-After Study in the Same Person. • 2021 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2021.817446 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC8960715.xml](<../papers/fulltext/PMC8960715.xml>) — Knowledge Gaps in Biophysical Changes After Powered Robotic Exoskeleton Walking by Individuals With Spinal Cord Injury-A Scoping Review. • 2022 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2022.792295 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9002809.xml](<../papers/fulltext/PMC9002809.xml>) — Use of Robotic Devices for Gait Training in Patients Diagnosed with Multiple Sclerosis: Current State of the Art. • 2022 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s22072580 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9030625.xml](<../papers/fulltext/PMC9030625.xml>) — Body Representation in Patients with Severe Spinal Cord Injury: A Pilot Study on the Promising Role of Powered Exoskeleton for Gait Training. • 2022 · Q1 · other · Journal of personalized medicine · 10.3390/jpm12040619 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9033153.xml](<../papers/fulltext/PMC9033153.xml>) — Performance of Deep Learning Models in Forecasting Gait Trajectories of Children with Neurological Disorders. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22082969 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9034544.xml](<../papers/fulltext/PMC9034544.xml>) — Settings matter: a scoping review on parameters in robot-assisted gait therapy identifies the importance of reporting standards. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01017-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9044921.xml](<../papers/fulltext/PMC9044921.xml>) — Comparison of Efficacy of Lokomat and Wearable Exoskeleton-Assisted Gait Training in People With Spinal Cord Injury: A Systematic Review and Network Meta-Analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.772660 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9046288.xml](<../papers/fulltext/PMC9046288.xml>) — Efficacy of electromechanical-assisted gait training on clinical walking function and gait symmetry after brain injury of stroke: a randomized controlled trial. • 2022 · Q1 · RCT · Scientific reports · 10.1038/s41598-022-10889-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9078220.xml](<../papers/fulltext/PMC9078220.xml>) — Multidirectional Overground Robotic Training Leads to Improvements in Balance in Older Adults. • 2021 · Q1 · other · Robotics (Basel, Switzerland) · 10.3390/robotics10030101 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9089894.xml](<../papers/fulltext/PMC9089894.xml>) — Foundational ingredients of robotic gait training for people with incomplete spinal cord injury during inpatient rehabilitation (FIRST): A randomized controlled trial protocol. • 2022 · Q1 · RCT · PloS one · 10.1371/journal.pone.0267013 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9100658.xml](<../papers/fulltext/PMC9100658.xml>) — Robotic Systems for the Physiotherapy Treatment of Children with Cerebral Palsy: A Systematic Review. • 2022 · Q1 · meta-analysis/systematic review · International journal of environmental research and public health · 10.3390/ijerph19095116 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9108455.xml](<../papers/fulltext/PMC9108455.xml>) — Combining Robot-Assisted Gait Training and Non-Invasive Brain Stimulation in Chronic Stroke Patients: A Systematic Review. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.795788 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9137926.xml](<../papers/fulltext/PMC9137926.xml>) — Hybrid Zero Dynamics Control for Gait Guidance of a Novel Adjustable Pediatric Lower-Limb Exoskeleton. • 2022 · Q2 · other · Bioengineering (Basel, Switzerland) · 10.3390/bioengineering9050208 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9141724.xml](<../papers/fulltext/PMC9141724.xml>) — Effects of Robot-Assisted Gait Training with Body Weight Support on Gait and Balance in Stroke Patients. • 2022 · Q1 · RCT · International journal of environmental research and public health · 10.3390/ijerph19105814 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9144762.xml](<../papers/fulltext/PMC9144762.xml>) — Feasibility of Overground Gait Training Using a Joint-Torque-Assisting Wearable Exoskeletal Robot in Children with Static Brain Injury. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22103870 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9147418.xml](<../papers/fulltext/PMC9147418.xml>) — Research on Theory and a Performance Analysis of an Innovative Rehabilitation Robot. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22103929 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9156880.xml](<../papers/fulltext/PMC9156880.xml>) — Quantitative assessment of training effects using EksoGT® exoskeleton in Parkinson's disease patients: A randomized single blind clinical trial. • 2022 · Q2 · other · Contemporary clinical trials communications · 10.1016/j.conctc.2022.100926 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9164465.xml](<../papers/fulltext/PMC9164465.xml>) — Soft robotic exosuit augmented high intensity gait training on stroke survivors: a pilot study. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01034-2 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9166346.xml](<../papers/fulltext/PMC9166346.xml>) — Effects of control strategies on gait in robot-assisted post-stroke lower limb rehabilitation: a systematic review. • 2022 · Q1 · meta-analysis/systematic review · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01031-5 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9178806.xml](<../papers/fulltext/PMC9178806.xml>) — Robot-assisted gait training: more randomized controlled trials are needed! Or maybe not? • 2022 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01037-z • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9191384.xml](<../papers/fulltext/PMC9191384.xml>) — Effects of robot (SUBAR)-assisted gait training in patients with chronic stroke: Randomized controlled trial. • 2021 · Q2 · RCT · Medicine · 10.1097/md.0000000000027974 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9209325.xml](<../papers/fulltext/PMC9209325.xml>) — Walking improvement in chronic incomplete spinal cord injury with exoskeleton robotic training (WISE): a randomized controlled trial. • 2022 · Q1 · RCT · Spinal cord · 10.1038/s41393-022-00751-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9210722.xml](<../papers/fulltext/PMC9210722.xml>) — Rethinking the tools in the toolbox. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01041-3 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9221355.xml](<../papers/fulltext/PMC9221355.xml>) — Efficacy of Overground Robotic Gait Training on Balance in Stroke Survivors: A Systematic Review and Meta-Analysis. • 2022 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci12060713 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9225353.xml](<../papers/fulltext/PMC9225353.xml>) — Proprioceptive Neuromuscular Facilitation-Based Physical Therapy on the Improvement of Balance and Gait in Patients with Chronic Stroke: A Systematic Review and Meta-Analysis. • 2022 · Q1 · meta-analysis/systematic review · Life (Basel, Switzerland) · 10.3390/life12060882 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9228687.xml](<../papers/fulltext/PMC9228687.xml>) — Kinematic Analysis of Exoskeleton-Assisted Community Ambulation: An Observational Study in Outdoor Real-Life Scenarios. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22124533 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9229016.xml](<../papers/fulltext/PMC9229016.xml>) — Integration of Inertial Sensors in a Lower Limb Robotic Exoskeleton. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22124559 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9243082.xml](<../papers/fulltext/PMC9243082.xml>) — Reducing the energy cost of walking with low assistance levels through optimized hip flexion assistance from a soft exosuit. • 2022 · Q1 · other · Scientific reports · 10.1038/s41598-022-14784-9 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9254509.xml](<../papers/fulltext/PMC9254509.xml>) — Feasibility and cost description of highly intensive rehabilitation involving new technologies in patients with post-acute stroke-a trial of the Swiss RehabTech Initiative. • 2022 · Q2 · other · Pilot and feasibility studies · 10.1186/s40814-022-01086-0 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9263275.xml](<../papers/fulltext/PMC9263275.xml>) — The Combined Efficacy of a Two-Year Period of Cybernic Treatment With a Wearable Cyborg Hybrid-Assistive Limb and Leuprorelin Therapy in a Patient With Spinal and Bulbar Muscular Atrophy: A Case Report. • 2022 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2022.905613 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9265951.xml](<../papers/fulltext/PMC9265951.xml>) — Adjustable Parameters and the Effectiveness of Adjunct Robot-Assisted Gait Training in Individuals with Chronic Stroke. • 2022 · Q1 · other · International journal of environmental research and public health · 10.3390/ijerph19138186 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9297544.xml](<../papers/fulltext/PMC9297544.xml>) — Effects of ATLAS 2030 gait exoskeleton on strength and range of motion in children with spinal muscular atrophy II: a case series. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01055-x • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9329983.xml](<../papers/fulltext/PMC9329983.xml>) — Relation between Cortical Activation and Effort during Robot-Mediated Walking in Healthy People: A Functional Near-Infrared Spectroscopy Neuroimaging Study (fNIRS). • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22155542 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9368072.xml](<../papers/fulltext/PMC9368072.xml>) — A Literature Review of High-Tech Physiotherapy Interventions in the Elderly with Neurological Disorders. • 2022 · Q1 · other · International journal of environmental research and public health · 10.3390/ijerph19159233 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9391354.xml](<../papers/fulltext/PMC9391354.xml>) — Stroke survivor perceptions of using an exoskeleton during acute gait rehabilitation. • 2022 · Q1 · other · Scientific reports · 10.1038/s41598-022-18188-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9426300.xml](<../papers/fulltext/PMC9426300.xml>) — The effects of robot-assisted gait training combined with non-invasive brain stimulation on lower limb function in patients with stroke and spinal cord injury: A systematic review and meta-analysis. • 2022 · Q1 · meta-analysis/systematic review · Frontiers in human neuroscience · 10.3389/fnhum.2022.969036 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9476570.xml](<../papers/fulltext/PMC9476570.xml>) — Hybrid robot-assisted gait training for motor function in subacute stroke: a single-blind randomized controlled trial. • 2022 · Q1 · RCT · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01076-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9490093.xml](<../papers/fulltext/PMC9490093.xml>) — Transcranial direct current stimulation for gait recovery following stroke: A systematic review of current literature and beyond. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.953939 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9517342.xml](<../papers/fulltext/PMC9517342.xml>) — Aquatic Therapy after Incomplete Spinal Cord Injury: Gait Initiation Analysis Using Inertial Sensors. • 2022 · Q1 · other · International journal of environmental research and public health · 10.3390/ijerph191811568 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9543030.xml](<../papers/fulltext/PMC9543030.xml>) — Robot-assisted rehabilitation for total knee or hip replacement surgery patients: A systematic review and meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Medicine · 10.1097/md.0000000000030852 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9549366.xml](<../papers/fulltext/PMC9549366.xml>) — Walking speed at the acute and subacute stroke stage: A descriptive meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.989622 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9566465.xml](<../papers/fulltext/PMC9566465.xml>) — Impact of Constraint-Induced Movement Therapy (CIMT) on Functional Ambulation in Stroke Patients-A Systematic Review and Meta-Analysis. • 2022 · Q1 · meta-analysis/systematic review · International journal of environmental research and public health · 10.3390/ijerph191912809 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9573198.xml](<../papers/fulltext/PMC9573198.xml>) — A Review on Locomotion Mode Recognition and Prediction When Using Active Orthoses and Exoskeletons. • 2022 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s22197109 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9573595.xml](<../papers/fulltext/PMC9573595.xml>) — Robotic Biofeedback for Post-Stroke Gait Rehabilitation: A Scoping Review. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22197197 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9596552.xml](<../papers/fulltext/PMC9596552.xml>) — Rehabilitation during early postoperative period following total knee arthroplasty using single-joint hybrid assistive limb as new therapy device: a randomized, controlled clinical pilot study. • 2022 · Q1 · RCT · Archives of orthopaedic and trauma surgery · 10.1007/s00402-021-04245-9 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9611825.xml](<../papers/fulltext/PMC9611825.xml>) — The Outcomes of Robotic Rehabilitation Assisted Devices Following Spinal Cord Injury and the Prevention of Secondary Associated Complications. • 2022 · Q2 · other · Medicina (Kaunas, Lithuania) · 10.3390/medicina58101447 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9618174.xml](<../papers/fulltext/PMC9618174.xml>) — A framework for clinical utilization of robotic exoskeletons in rehabilitation. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01083-7 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9624362.xml](<../papers/fulltext/PMC9624362.xml>) — Improvement of Gait after Robotic-Assisted Training in Children with Cerebral Palsy: Are We Heading in the Right Direction? • 2022 · Q1 · other · Medical sciences (Basel, Switzerland) · 10.3390/medsci10040059 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9646640.xml](<../papers/fulltext/PMC9646640.xml>) — Effects of a lower limb rehabilitation robot with various training modes in patients with stroke: A randomized controlled trial. • 2022 · Q2 · RCT · Medicine · 10.1097/md.0000000000031590 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9646697.xml](<../papers/fulltext/PMC9646697.xml>) — Comparing walking with knee-ankle-foot orthoses and a knee-powered exoskeleton after spinal cord injury: a randomized, crossover clinical trial. • 2022 · Q1 · RCT · Scientific reports · 10.1038/s41598-022-23556-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9649733.xml](<../papers/fulltext/PMC9649733.xml>) — Body weight-supported gait training for patients with spinal cord injury: a network meta-analysis of randomised controlled trials. • 2022 · Q1 · meta-analysis/systematic review · Scientific reports · 10.1038/s41598-022-23873-8 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9655258.xml](<../papers/fulltext/PMC9655258.xml>) — Myoelectric Control Systems for Upper Limb Wearable Robotic Exoskeletons and Exosuits-A Systematic Review. • 2022 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s22218134 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9656689.xml](<../papers/fulltext/PMC9656689.xml>) — Effectiveness of Virtual Reality on Balance and Risk of Falls in People with Multiple Sclerosis: A Systematic Review and Meta-Analysis. • 2022 · Q1 · meta-analysis/systematic review · International journal of environmental research and public health · 10.3390/ijerph192114192 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9682182.xml](<../papers/fulltext/PMC9682182.xml>) — The difference between the effectiveness of body-weight-supported treadmill training combined with functional electrical stimulation and sole body-weight-supported treadmill training for improving gait parameters in stroke patients: A systematic review and meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.1003723 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9688385.xml](<../papers/fulltext/PMC9688385.xml>) — Improving Upper Limb and Gait Rehabilitation Outcomes in Post-Stroke Patients: A Scoping Review on the Additional Effects of Non-Invasive Brain Stimulation When Combined with Robot-Aided Rehabilitation. • 2022 · Q2 · other · Brain sciences · 10.3390/brainsci12111511 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9690210.xml](<../papers/fulltext/PMC9690210.xml>) — Neurologic Music Therapy in Geriatric Rehabilitation: A Systematic Review. • 2022 · Q1 · meta-analysis/systematic review · Healthcare (Basel, Switzerland) · 10.3390/healthcare10112187 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9690262.xml](<../papers/fulltext/PMC9690262.xml>) — Psychophysiological Assessment of Children with Cerebral Palsy during Robotic-Assisted Gait Training through Infrared Imaging. • 2022 · Q1 · other · International journal of environmental research and public health · 10.3390/ijerph192215224 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9691035.xml](<../papers/fulltext/PMC9691035.xml>) — Rehabilitation of Post-COVID-19 Musculoskeletal Sequelae in Geriatric Patients: A Case Series Study. • 2022 · Q1 · other · International journal of environmental research and public health · 10.3390/ijerph192215350 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9692288.xml](<../papers/fulltext/PMC9692288.xml>) — Identification of Functional Cortical Plasticity in Children with Cerebral Palsy Associated to Robotic-Assisted Gait Training: An fNIRS Study. • 2022 · Q2 · other · Journal of clinical medicine · 10.3390/jcm11226790 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9697190.xml](<../papers/fulltext/PMC9697190.xml>) — Effects of Non-Immersive Virtual Reality and Video Games on Walking Speed in Parkinson Disease: A Systematic Review and Meta-Analysis. • 2022 · Q2 · meta-analysis/systematic review · Journal of clinical medicine · 10.3390/jcm11226610 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9714034.xml](<../papers/fulltext/PMC9714034.xml>) — Usability of an exosuit in domestic and community environments. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01103-6 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9714437.xml](<../papers/fulltext/PMC9714437.xml>) — Effects of rhythmic auditory stimulation on motor function and balance ability in stroke: A systematic review and meta-analysis of clinical randomized controlled studies. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neuroscience · 10.3389/fnins.2022.1043575 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9720264.xml](<../papers/fulltext/PMC9720264.xml>) — Effect of constraint-induced movement therapy on lower extremity motor dysfunction in post-stroke patients: A systematic review and meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.1028206 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9720703.xml](<../papers/fulltext/PMC9720703.xml>) — Brain-Computer Interface-Controlled Exoskeletons in Clinical Neurorehabilitation: Ready or Not? • 2022 · Q1 · other · Neurorehabilitation and neural repair · 10.1177/15459683221138751 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9729698.xml](<../papers/fulltext/PMC9729698.xml>) — User-centered design and development of TWIN-Acta: A novel control suite of the TWIN lower limb exoskeleton for the rehabilitation of persons post-stroke. • 2022 · Q2 · other · Frontiers in neuroscience · 10.3389/fnins.2022.915707 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9735030.xml](<../papers/fulltext/PMC9735030.xml>) — Dropout rate in randomised controlled trials of balance and gait rehabilitation in multiple sclerosis: is it expected to be different for virtual reality-based interventions? A systematic review with meta-analysis and meta-regression. • 2022 · Q1 · meta-analysis/systematic review · Virtual reality · 10.1007/s10055-022-00733-4 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9737604.xml](<../papers/fulltext/PMC9737604.xml>) — Corticospinal Responses Following Gait-Specific Training in Stroke Survivors: A Systematic Review. • 2022 · Q1 · meta-analysis/systematic review · International journal of environmental research and public health · 10.3390/ijerph192315585 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9738474.xml](<../papers/fulltext/PMC9738474.xml>) — Lower Limb Exoskeleton Sensors: State-of-the-Art. • 2022 · Q1 · other · Sensors (Basel, Switzerland) · 10.3390/s22239091 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9768983.xml](<../papers/fulltext/PMC9768983.xml>) — Effect of exoskeleton-assisted Body Weight-Supported Treadmill Training on gait function for patients with chronic stroke: a scoping review. • 2022 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01111-6 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9775990.xml](<../papers/fulltext/PMC9775990.xml>) — Innovative Technologies in the Neurorehabilitation of Traumatic Brain Injury: A Systematic Review. • 2022 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci12121678 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9776155.xml](<../papers/fulltext/PMC9776155.xml>) — A Systematic Review of Virtual Reality and Robot Therapy as Recent Rehabilitation Technologies Using EEG-Brain-Computer Interface Based on Movement-Related Cortical Potentials. • 2022 · Q1 · meta-analysis/systematic review · Biosensors · 10.3390/bios12121134 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9783925.xml](<../papers/fulltext/PMC9783925.xml>) — Use of Robot-Assisted Gait Training in Pediatric Patients with Cerebral Palsy in an Inpatient Setting-A Randomized Controlled Trial. • 2022 · Q1 · RCT · Sensors (Basel, Switzerland) · 10.3390/s22249946 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9785795.xml](<../papers/fulltext/PMC9785795.xml>) — Efficacy of Robot-Assisted Gait Therapy Compared to Conventional Therapy or Treadmill Training in Children with Cerebral Palsy: A Systematic Review with Meta-Analysis. • 2022 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s22249910 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9801305.xml](<../papers/fulltext/PMC9801305.xml>) — Neurophysiological and clinical outcome measures of the impact of electrical stimulation on spasticity in spinal cord injury: Systematic review and meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in rehabilitation sciences · 10.3389/fresc.2022.1058663 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9830875.xml](<../papers/fulltext/PMC9830875.xml>) — The effect of physical activity on health outcomes in people with moderate-to-severe traumatic brain injury: a rapid systematic review with meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · BMC public health · 10.1186/s12889-022-14935-7 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9856764.xml](<../papers/fulltext/PMC9856764.xml>) — Balance Rehabilitation through Robot-Assisted Gait Training in Post-Stroke Patients: A Systematic Review and Meta-Analysis. • 2023 · Q2 · meta-analysis/systematic review · Brain sciences · 10.3390/brainsci13010092 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9860649.xml](<../papers/fulltext/PMC9860649.xml>) — Robotized Knee-Ankle-Foot Orthosis-Assisted Gait Training on Genu Recurvatum during Gait in Patients with Chronic Stroke: A Feasibility Study and Case Report. • 2023 · Q2 · other · Journal of clinical medicine · 10.3390/jcm12020415 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9861649.xml](<../papers/fulltext/PMC9861649.xml>) — Robotic versus Conventional Overground Gait Training in Subacute Stroke Survivors: A Multicenter Controlled Clinical Trial. • 2023 · Q2 · other · Journal of clinical medicine · 10.3390/jcm12020439 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9863513.xml](<../papers/fulltext/PMC9863513.xml>) — The Use of the 6MWT for Rehabilitation in Children with Cerebral Palsy: A Narrative Review. • 2022 · Q1 · other · Journal of personalized medicine · 10.3390/jpm13010028 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9869518.xml](<../papers/fulltext/PMC9869518.xml>) — The efficacy of gait rehabilitations for the treatment of incomplete spinal cord injury: a systematic review and network meta-analysis. • 2023 · Q1 · meta-analysis/systematic review · Journal of orthopaedic surgery and research · 10.1186/s13018-022-03459-w • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9871496.xml](<../papers/fulltext/PMC9871496.xml>) — Which gait training intervention can most effectively improve gait ability in patients with cerebral palsy? A systematic review and network meta-analysis. • 2022 · Q2 · meta-analysis/systematic review · Frontiers in neurology · 10.3389/fneur.2022.1005485 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9875327.xml](<../papers/fulltext/PMC9875327.xml>) — Lower limb exoskeleton robot and its cooperative control: A review, trends, and challenges for future research. • 2022 · Q2 · other · Frontiers in neurorobotics · 10.3389/fnbot.2022.913748 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9875981.xml](<../papers/fulltext/PMC9875981.xml>) — Clinical efficacy of overground powered exoskeleton for gait training in patients with subacute stroke: A randomized controlled pilot trial. • 2023 · Q2 · RCT · Medicine · 10.1097/md.0000000000032761 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9885398.xml](<../papers/fulltext/PMC9885398.xml>) — The-state-of-the-art of soft robotics to assist mobility: a review of physiotherapist and patient identified limitations of current lower-limb exoskeletons and the potential soft-robotic solutions. • 2023 · Q1 · other · Journal of neuroengineering and rehabilitation · 10.1186/s12984-022-01122-3 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9896539.xml](<../papers/fulltext/PMC9896539.xml>) — Gait-Adaptability Training in People With Hereditary Spastic Paraplegia: A Randomized Clinical Trial. • 2023 · Q1 · RCT · Neurorehabilitation and neural repair · 10.1177/15459683221147839 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9905619.xml](<../papers/fulltext/PMC9905619.xml>) — Asymmetric cortical activation in healthy and hemiplegic individuals during walking: A functional near-infrared spectroscopy neuroimaging study. • 2022 · Q2 · other · Frontiers in neurology · 10.3389/fneur.2022.1044982 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9919580.xml](<../papers/fulltext/PMC9919580.xml>) — Immersive Virtual Reality in Post-Stroke Rehabilitation: A Systematic Review. • 2023 · Q1 · meta-analysis/systematic review · Sensors (Basel, Switzerland) · 10.3390/s23031712 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9942343.xml](<../papers/fulltext/PMC9942343.xml>) — Combining robot-assisted therapy with virtual reality or using it alone? A systematic review on health-related quality of life in neurological patients. • 2023 · Q1 · meta-analysis/systematic review · Health and quality of life outcomes · 10.1186/s12955-023-02097-y • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9942996.xml](<../papers/fulltext/PMC9942996.xml>) — Reaction moments matter when designing lower-extremity robots for tripping recovery. • 2023 · Q1 · other · PloS one · 10.1371/journal.pone.0280158 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9960224.xml](<../papers/fulltext/PMC9960224.xml>) — Priming locomotor training with transspinal stimulation in people with spinal cord injury: study protocol of a randomized clinical trial. • 2023 · Q2 · other · Trials · 10.1186/s13063-023-07193-4 • SCI export member. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/fulltext/PMC9997896.xml](<../papers/fulltext/PMC9997896.xml>) — The impact of visuospatial and executive function on activity performance and outcome after robotic or conventional gait training, long-term after stroke-as part of a randomized controlled trial. • 2023 · Q1 · RCT · PloS one · 10.1371/journal.pone.0281212 • Outside the SCI paper CSV. Use the XML to check the source passage behind a search hit. Condition tags determine search eligibility.

- [papers/metadata.csv](<../papers/metadata.csv>) — Main literature catalog. Connect uid to research_documents and fulltext_path to XML. Used for evidence extraction, ingestion and retrieval. 4456 rows · uid, doi, pmid, pmcid, title …

- [papers/metadata.jsonl](<../papers/metadata.jsonl>) — One paper per line. Stream this representation for analysis and compare UIDs with metadata.csv before importing.

- [papers/q1_papers.csv](<../papers/q1_papers.csv>) — First-quartile subset. Use to audit journal assignments against the main catalog. 2853 rows · uid, doi, pmid, pmcid, title …

- [papers/q2_papers.csv](<../papers/q2_papers.csv>) — Second-quartile subset. Review additional coverage without appending duplicates to the catalog. 1603 rows · uid, doi, pmid, pmcid, title …

- [papers/sjr_latest.csv](<../papers/sjr_latest.csv>) — Journal ranking lookup. The expanded collector matches normalized names and aliases to quartiles. 32527 rows · year, title, type, issn, sjr …

- [papers/summary.md](<../papers/summary.md>) — Collector statistics and ranked journals. Compare with the active catalog after the later year filter.

- [scripts/build_evidence_table.py](<../scripts/build_evidence_table.py>) — Archives pre-2016 records, rewrites active paper lists and extracts candidate evidence from text. Preserve the original archive before rerunning.

## Build database

### data/

Source data, synthetic inputs, patient exports and the consolidated database.

- [data/exo_digital_twin.db](<../data/exo_digital_twin.db>) — Query v_sci_patients, v_sci_assessments and v_sci_sessions by patient_id. Link frames by session_id. The single report and prediction are seeded examples. patient_profiles 87 · clinical_assessments 171 · rehabilitation_sessions 581 · gait_measurements 40 · exoskeleton_telemetry 2,400 · maintenance_events 461 · research_documents 4,456 · model_predictions 1 · doctor_reports 1 · v_sci_patients 42 · v_sci_assessments 126 · v_sci_sessions 321 · v_sci_research 2,030

### schema/

Storage definitions used during database creation.

- [schema/schema.sql](<../schema/schema.sql>) — Creates the nine base tables, keys and constraints. Inspect before writing joins. prepare_sci_active.py adds the SCI views separately.

### scripts/

Offline data builders. All four use another developer’s absolute root path.

- [scripts/ingest_all_to_db.py](<../scripts/ingest_all_to_db.py>) — Deletes its target DB, applies schema.sql, imports gait, simulation, maintenance and research records, then seeds two examples. Use a disposable destination only.

## SCI & patients

### data/patients/

57 exported histories. Keep each ID separate when joining records.

### data/patients/EXOSTIM_S01/

EXOSTIM_S01 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S01/assessments.csv](<../data/patients/EXOSTIM_S01/assessments.csv>) — EXOSTIM_S01 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S01/profile.json](<../data/patients/EXOSTIM_S01/profile.json>) — EXOSTIM_S01 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S01/sessions.csv](<../data/patients/EXOSTIM_S01/sessions.csv>) — EXOSTIM_S01 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S02/

EXOSTIM_S02 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S02/assessments.csv](<../data/patients/EXOSTIM_S02/assessments.csv>) — EXOSTIM_S02 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S02/profile.json](<../data/patients/EXOSTIM_S02/profile.json>) — EXOSTIM_S02 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S02/sessions.csv](<../data/patients/EXOSTIM_S02/sessions.csv>) — EXOSTIM_S02 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S03/

EXOSTIM_S03 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S03/assessments.csv](<../data/patients/EXOSTIM_S03/assessments.csv>) — EXOSTIM_S03 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S03/profile.json](<../data/patients/EXOSTIM_S03/profile.json>) — EXOSTIM_S03 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S03/sessions.csv](<../data/patients/EXOSTIM_S03/sessions.csv>) — EXOSTIM_S03 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S04/

EXOSTIM_S04 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S04/assessments.csv](<../data/patients/EXOSTIM_S04/assessments.csv>) — EXOSTIM_S04 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S04/profile.json](<../data/patients/EXOSTIM_S04/profile.json>) — EXOSTIM_S04 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S04/sessions.csv](<../data/patients/EXOSTIM_S04/sessions.csv>) — EXOSTIM_S04 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S05/

EXOSTIM_S05 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S05/assessments.csv](<../data/patients/EXOSTIM_S05/assessments.csv>) — EXOSTIM_S05 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S05/profile.json](<../data/patients/EXOSTIM_S05/profile.json>) — EXOSTIM_S05 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S05/sessions.csv](<../data/patients/EXOSTIM_S05/sessions.csv>) — EXOSTIM_S05 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S06/

EXOSTIM_S06 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S06/assessments.csv](<../data/patients/EXOSTIM_S06/assessments.csv>) — EXOSTIM_S06 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S06/profile.json](<../data/patients/EXOSTIM_S06/profile.json>) — EXOSTIM_S06 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S06/sessions.csv](<../data/patients/EXOSTIM_S06/sessions.csv>) — EXOSTIM_S06 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S07/

EXOSTIM_S07 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S07/assessments.csv](<../data/patients/EXOSTIM_S07/assessments.csv>) — EXOSTIM_S07 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S07/profile.json](<../data/patients/EXOSTIM_S07/profile.json>) — EXOSTIM_S07 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S07/sessions.csv](<../data/patients/EXOSTIM_S07/sessions.csv>) — EXOSTIM_S07 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S08/

EXOSTIM_S08 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S08/assessments.csv](<../data/patients/EXOSTIM_S08/assessments.csv>) — EXOSTIM_S08 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S08/profile.json](<../data/patients/EXOSTIM_S08/profile.json>) — EXOSTIM_S08 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S08/sessions.csv](<../data/patients/EXOSTIM_S08/sessions.csv>) — EXOSTIM_S08 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S09/

EXOSTIM_S09 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S09/assessments.csv](<../data/patients/EXOSTIM_S09/assessments.csv>) — EXOSTIM_S09 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S09/profile.json](<../data/patients/EXOSTIM_S09/profile.json>) — EXOSTIM_S09 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S09/sessions.csv](<../data/patients/EXOSTIM_S09/sessions.csv>) — EXOSTIM_S09 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S10/

EXOSTIM_S10 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S10/assessments.csv](<../data/patients/EXOSTIM_S10/assessments.csv>) — EXOSTIM_S10 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S10/profile.json](<../data/patients/EXOSTIM_S10/profile.json>) — EXOSTIM_S10 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S10/sessions.csv](<../data/patients/EXOSTIM_S10/sessions.csv>) — EXOSTIM_S10 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S11/

EXOSTIM_S11 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S11/assessments.csv](<../data/patients/EXOSTIM_S11/assessments.csv>) — EXOSTIM_S11 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S11/profile.json](<../data/patients/EXOSTIM_S11/profile.json>) — EXOSTIM_S11 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S11/sessions.csv](<../data/patients/EXOSTIM_S11/sessions.csv>) — EXOSTIM_S11 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S12/

EXOSTIM_S12 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S12/assessments.csv](<../data/patients/EXOSTIM_S12/assessments.csv>) — EXOSTIM_S12 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S12/profile.json](<../data/patients/EXOSTIM_S12/profile.json>) — EXOSTIM_S12 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S12/sessions.csv](<../data/patients/EXOSTIM_S12/sessions.csv>) — EXOSTIM_S12 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S13/

EXOSTIM_S13 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S13/assessments.csv](<../data/patients/EXOSTIM_S13/assessments.csv>) — EXOSTIM_S13 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S13/profile.json](<../data/patients/EXOSTIM_S13/profile.json>) — EXOSTIM_S13 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S13/sessions.csv](<../data/patients/EXOSTIM_S13/sessions.csv>) — EXOSTIM_S13 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S14/

EXOSTIM_S14 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S14/assessments.csv](<../data/patients/EXOSTIM_S14/assessments.csv>) — EXOSTIM_S14 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S14/profile.json](<../data/patients/EXOSTIM_S14/profile.json>) — EXOSTIM_S14 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S14/sessions.csv](<../data/patients/EXOSTIM_S14/sessions.csv>) — EXOSTIM_S14 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S15/

EXOSTIM_S15 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S15/assessments.csv](<../data/patients/EXOSTIM_S15/assessments.csv>) — EXOSTIM_S15 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S15/profile.json](<../data/patients/EXOSTIM_S15/profile.json>) — EXOSTIM_S15 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S15/sessions.csv](<../data/patients/EXOSTIM_S15/sessions.csv>) — EXOSTIM_S15 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S16/

EXOSTIM_S16 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S16/assessments.csv](<../data/patients/EXOSTIM_S16/assessments.csv>) — EXOSTIM_S16 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S16/profile.json](<../data/patients/EXOSTIM_S16/profile.json>) — EXOSTIM_S16 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S16/sessions.csv](<../data/patients/EXOSTIM_S16/sessions.csv>) — EXOSTIM_S16 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S17/

EXOSTIM_S17 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S17/assessments.csv](<../data/patients/EXOSTIM_S17/assessments.csv>) — EXOSTIM_S17 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S17/profile.json](<../data/patients/EXOSTIM_S17/profile.json>) — EXOSTIM_S17 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S17/sessions.csv](<../data/patients/EXOSTIM_S17/sessions.csv>) — EXOSTIM_S17 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S18/

EXOSTIM_S18 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S18/assessments.csv](<../data/patients/EXOSTIM_S18/assessments.csv>) — EXOSTIM_S18 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S18/profile.json](<../data/patients/EXOSTIM_S18/profile.json>) — EXOSTIM_S18 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S18/sessions.csv](<../data/patients/EXOSTIM_S18/sessions.csv>) — EXOSTIM_S18 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S19/

EXOSTIM_S19 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S19/assessments.csv](<../data/patients/EXOSTIM_S19/assessments.csv>) — EXOSTIM_S19 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S19/profile.json](<../data/patients/EXOSTIM_S19/profile.json>) — EXOSTIM_S19 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S19/sessions.csv](<../data/patients/EXOSTIM_S19/sessions.csv>) — EXOSTIM_S19 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S20/

EXOSTIM_S20 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S20/assessments.csv](<../data/patients/EXOSTIM_S20/assessments.csv>) — EXOSTIM_S20 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S20/profile.json](<../data/patients/EXOSTIM_S20/profile.json>) — EXOSTIM_S20 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S20/sessions.csv](<../data/patients/EXOSTIM_S20/sessions.csv>) — EXOSTIM_S20 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S21/

EXOSTIM_S21 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S21/assessments.csv](<../data/patients/EXOSTIM_S21/assessments.csv>) — EXOSTIM_S21 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S21/profile.json](<../data/patients/EXOSTIM_S21/profile.json>) — EXOSTIM_S21 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S21/sessions.csv](<../data/patients/EXOSTIM_S21/sessions.csv>) — EXOSTIM_S21 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S22/

EXOSTIM_S22 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S22/assessments.csv](<../data/patients/EXOSTIM_S22/assessments.csv>) — EXOSTIM_S22 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S22/profile.json](<../data/patients/EXOSTIM_S22/profile.json>) — EXOSTIM_S22 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S22/sessions.csv](<../data/patients/EXOSTIM_S22/sessions.csv>) — EXOSTIM_S22 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S23/

EXOSTIM_S23 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S23/assessments.csv](<../data/patients/EXOSTIM_S23/assessments.csv>) — EXOSTIM_S23 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S23/profile.json](<../data/patients/EXOSTIM_S23/profile.json>) — EXOSTIM_S23 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S23/sessions.csv](<../data/patients/EXOSTIM_S23/sessions.csv>) — EXOSTIM_S23 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S24/

EXOSTIM_S24 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S24/assessments.csv](<../data/patients/EXOSTIM_S24/assessments.csv>) — EXOSTIM_S24 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S24/profile.json](<../data/patients/EXOSTIM_S24/profile.json>) — EXOSTIM_S24 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S24/sessions.csv](<../data/patients/EXOSTIM_S24/sessions.csv>) — EXOSTIM_S24 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S25/

EXOSTIM_S25 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S25/assessments.csv](<../data/patients/EXOSTIM_S25/assessments.csv>) — EXOSTIM_S25 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S25/profile.json](<../data/patients/EXOSTIM_S25/profile.json>) — EXOSTIM_S25 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S25/sessions.csv](<../data/patients/EXOSTIM_S25/sessions.csv>) — EXOSTIM_S25 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S26/

EXOSTIM_S26 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S26/assessments.csv](<../data/patients/EXOSTIM_S26/assessments.csv>) — EXOSTIM_S26 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S26/profile.json](<../data/patients/EXOSTIM_S26/profile.json>) — EXOSTIM_S26 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S26/sessions.csv](<../data/patients/EXOSTIM_S26/sessions.csv>) — EXOSTIM_S26 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/EXOSTIM_S27/

EXOSTIM_S27 · Measured SCI trial checkpoints. Read profile, assessments and sessions together.

- [data/patients/EXOSTIM_S27/assessments.csv](<../data/patients/EXOSTIM_S27/assessments.csv>) — EXOSTIM_S27 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/EXOSTIM_S27/profile.json](<../data/patients/EXOSTIM_S27/profile.json>) — EXOSTIM_S27 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/EXOSTIM_S27/sessions.csv](<../data/patients/EXOSTIM_S27/sessions.csv>) — EXOSTIM_S27 · Session timeline. These are trial assessment checkpoints, not full device logs. 3 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P001/

SIM_P001 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P001/assessments.csv](<../data/patients/SIM_P001/assessments.csv>) — SIM_P001 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P001/profile.json](<../data/patients/SIM_P001/profile.json>) — SIM_P001 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P001/sessions.csv](<../data/patients/SIM_P001/sessions.csv>) — SIM_P001 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P002/

SIM_P002 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P002/assessments.csv](<../data/patients/SIM_P002/assessments.csv>) — SIM_P002 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P002/profile.json](<../data/patients/SIM_P002/profile.json>) — SIM_P002 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P002/sessions.csv](<../data/patients/SIM_P002/sessions.csv>) — SIM_P002 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P003/

SIM_P003 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P003/assessments.csv](<../data/patients/SIM_P003/assessments.csv>) — SIM_P003 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P003/profile.json](<../data/patients/SIM_P003/profile.json>) — SIM_P003 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P003/sessions.csv](<../data/patients/SIM_P003/sessions.csv>) — SIM_P003 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P004/

SIM_P004 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P004/assessments.csv](<../data/patients/SIM_P004/assessments.csv>) — SIM_P004 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P004/profile.json](<../data/patients/SIM_P004/profile.json>) — SIM_P004 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P004/sessions.csv](<../data/patients/SIM_P004/sessions.csv>) — SIM_P004 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P005/

SIM_P005 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P005/assessments.csv](<../data/patients/SIM_P005/assessments.csv>) — SIM_P005 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P005/profile.json](<../data/patients/SIM_P005/profile.json>) — SIM_P005 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P005/sessions.csv](<../data/patients/SIM_P005/sessions.csv>) — SIM_P005 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P006/

SIM_P006 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P006/assessments.csv](<../data/patients/SIM_P006/assessments.csv>) — SIM_P006 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P006/profile.json](<../data/patients/SIM_P006/profile.json>) — SIM_P006 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P006/sessions.csv](<../data/patients/SIM_P006/sessions.csv>) — SIM_P006 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P007/

SIM_P007 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P007/assessments.csv](<../data/patients/SIM_P007/assessments.csv>) — SIM_P007 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P007/profile.json](<../data/patients/SIM_P007/profile.json>) — SIM_P007 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P007/sessions.csv](<../data/patients/SIM_P007/sessions.csv>) — SIM_P007 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P008/

SIM_P008 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P008/assessments.csv](<../data/patients/SIM_P008/assessments.csv>) — SIM_P008 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P008/profile.json](<../data/patients/SIM_P008/profile.json>) — SIM_P008 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P008/sessions.csv](<../data/patients/SIM_P008/sessions.csv>) — SIM_P008 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P009/

SIM_P009 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P009/assessments.csv](<../data/patients/SIM_P009/assessments.csv>) — SIM_P009 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P009/profile.json](<../data/patients/SIM_P009/profile.json>) — SIM_P009 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P009/sessions.csv](<../data/patients/SIM_P009/sessions.csv>) — SIM_P009 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P010/

SIM_P010 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P010/assessments.csv](<../data/patients/SIM_P010/assessments.csv>) — SIM_P010 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P010/profile.json](<../data/patients/SIM_P010/profile.json>) — SIM_P010 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P010/sessions.csv](<../data/patients/SIM_P010/sessions.csv>) — SIM_P010 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P011/

SIM_P011 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P011/assessments.csv](<../data/patients/SIM_P011/assessments.csv>) — SIM_P011 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P011/profile.json](<../data/patients/SIM_P011/profile.json>) — SIM_P011 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P011/sessions.csv](<../data/patients/SIM_P011/sessions.csv>) — SIM_P011 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P012/

SIM_P012 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P012/assessments.csv](<../data/patients/SIM_P012/assessments.csv>) — SIM_P012 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P012/profile.json](<../data/patients/SIM_P012/profile.json>) — SIM_P012 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P012/sessions.csv](<../data/patients/SIM_P012/sessions.csv>) — SIM_P012 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P013/

SIM_P013 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P013/assessments.csv](<../data/patients/SIM_P013/assessments.csv>) — SIM_P013 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P013/profile.json](<../data/patients/SIM_P013/profile.json>) — SIM_P013 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P013/sessions.csv](<../data/patients/SIM_P013/sessions.csv>) — SIM_P013 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P014/

SIM_P014 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P014/assessments.csv](<../data/patients/SIM_P014/assessments.csv>) — SIM_P014 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P014/profile.json](<../data/patients/SIM_P014/profile.json>) — SIM_P014 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P014/sessions.csv](<../data/patients/SIM_P014/sessions.csv>) — SIM_P014 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P015/

SIM_P015 · Simulated stroke history. Read profile, assessments and sessions together.

- [data/patients/SIM_P015/assessments.csv](<../data/patients/SIM_P015/assessments.csv>) — SIM_P015 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P015/profile.json](<../data/patients/SIM_P015/profile.json>) — SIM_P015 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P015/sessions.csv](<../data/patients/SIM_P015/sessions.csv>) — SIM_P015 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P016/

SIM_P016 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P016/assessments.csv](<../data/patients/SIM_P016/assessments.csv>) — SIM_P016 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P016/profile.json](<../data/patients/SIM_P016/profile.json>) — SIM_P016 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P016/sessions.csv](<../data/patients/SIM_P016/sessions.csv>) — SIM_P016 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P017/

SIM_P017 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P017/assessments.csv](<../data/patients/SIM_P017/assessments.csv>) — SIM_P017 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P017/profile.json](<../data/patients/SIM_P017/profile.json>) — SIM_P017 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P017/sessions.csv](<../data/patients/SIM_P017/sessions.csv>) — SIM_P017 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P018/

SIM_P018 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P018/assessments.csv](<../data/patients/SIM_P018/assessments.csv>) — SIM_P018 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P018/profile.json](<../data/patients/SIM_P018/profile.json>) — SIM_P018 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P018/sessions.csv](<../data/patients/SIM_P018/sessions.csv>) — SIM_P018 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P019/

SIM_P019 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P019/assessments.csv](<../data/patients/SIM_P019/assessments.csv>) — SIM_P019 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P019/profile.json](<../data/patients/SIM_P019/profile.json>) — SIM_P019 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P019/sessions.csv](<../data/patients/SIM_P019/sessions.csv>) — SIM_P019 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P020/

SIM_P020 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P020/assessments.csv](<../data/patients/SIM_P020/assessments.csv>) — SIM_P020 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P020/profile.json](<../data/patients/SIM_P020/profile.json>) — SIM_P020 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P020/sessions.csv](<../data/patients/SIM_P020/sessions.csv>) — SIM_P020 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P021/

SIM_P021 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P021/assessments.csv](<../data/patients/SIM_P021/assessments.csv>) — SIM_P021 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P021/profile.json](<../data/patients/SIM_P021/profile.json>) — SIM_P021 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P021/sessions.csv](<../data/patients/SIM_P021/sessions.csv>) — SIM_P021 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P022/

SIM_P022 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P022/assessments.csv](<../data/patients/SIM_P022/assessments.csv>) — SIM_P022 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P022/profile.json](<../data/patients/SIM_P022/profile.json>) — SIM_P022 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P022/sessions.csv](<../data/patients/SIM_P022/sessions.csv>) — SIM_P022 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P023/

SIM_P023 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P023/assessments.csv](<../data/patients/SIM_P023/assessments.csv>) — SIM_P023 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P023/profile.json](<../data/patients/SIM_P023/profile.json>) — SIM_P023 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P023/sessions.csv](<../data/patients/SIM_P023/sessions.csv>) — SIM_P023 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P024/

SIM_P024 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P024/assessments.csv](<../data/patients/SIM_P024/assessments.csv>) — SIM_P024 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P024/profile.json](<../data/patients/SIM_P024/profile.json>) — SIM_P024 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P024/sessions.csv](<../data/patients/SIM_P024/sessions.csv>) — SIM_P024 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P025/

SIM_P025 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P025/assessments.csv](<../data/patients/SIM_P025/assessments.csv>) — SIM_P025 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P025/profile.json](<../data/patients/SIM_P025/profile.json>) — SIM_P025 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P025/sessions.csv](<../data/patients/SIM_P025/sessions.csv>) — SIM_P025 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P026/

SIM_P026 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P026/assessments.csv](<../data/patients/SIM_P026/assessments.csv>) — SIM_P026 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P026/profile.json](<../data/patients/SIM_P026/profile.json>) — SIM_P026 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P026/sessions.csv](<../data/patients/SIM_P026/sessions.csv>) — SIM_P026 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P027/

SIM_P027 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P027/assessments.csv](<../data/patients/SIM_P027/assessments.csv>) — SIM_P027 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P027/profile.json](<../data/patients/SIM_P027/profile.json>) — SIM_P027 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P027/sessions.csv](<../data/patients/SIM_P027/sessions.csv>) — SIM_P027 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P028/

SIM_P028 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P028/assessments.csv](<../data/patients/SIM_P028/assessments.csv>) — SIM_P028 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P028/profile.json](<../data/patients/SIM_P028/profile.json>) — SIM_P028 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P028/sessions.csv](<../data/patients/SIM_P028/sessions.csv>) — SIM_P028 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P029/

SIM_P029 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P029/assessments.csv](<../data/patients/SIM_P029/assessments.csv>) — SIM_P029 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P029/profile.json](<../data/patients/SIM_P029/profile.json>) — SIM_P029 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P029/sessions.csv](<../data/patients/SIM_P029/sessions.csv>) — SIM_P029 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/patients/SIM_P030/

SIM_P030 · Simulated SCI history. Read profile, assessments and sessions together.

- [data/patients/SIM_P030/assessments.csv](<../data/patients/SIM_P030/assessments.csv>) — SIM_P030 · Outcome measurements. Compare each stage with this patient’s baseline. 3 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/patients/SIM_P030/profile.json](<../data/patients/SIM_P030/profile.json>) — SIM_P030 · Cohort, source and baseline attributes. Use patient_id to select matching visits.

- [data/patients/SIM_P030/sessions.csv](<../data/patients/SIM_P030/sessions.csv>) — SIM_P030 · Session timeline. Order by session_number and link to assessments by ID. 16 rows · session_id, patient_id, session_number, session_date, duration_min …

### data/processed/

Prepared subsets and index records.

### data/processed/sci_active/

Phase 1 spinal cord injury exports and arm summaries.

- [data/processed/sci_active/README.md](<../data/processed/sci_active/README.md>) — Guide to data/processed/sci_active. Check expected exports and selection criteria against the files below.

- [data/processed/sci_active/sci_assessments.csv](<../data/processed/sci_active/sci_assessments.csv>) — Outcome export from v_sci_assessments. Compare time points within one patient and preserve missing values. 126 rows · assessment_id, patient_id, session_number, assessment_date, assessment_stage …

- [data/processed/sci_active/sci_evidence_table.csv](<../data/processed/sci_active/sci_evidence_table.csv>) — SCI, mixed and other neurological evidence candidates. Check underlying paper and population before using a row. 144 rows · uid, doi, year, journal, journal_quartile …

- [data/processed/sci_active/sci_exostim_priors_by_arm.json](<../data/processed/sci_active/sci_exostim_priors_by_arm.json>) — Descriptive changes by stimulation and sham arms. Review sample sizes and dispersion. The A2 branch keeps these separate from independent priors.

- [data/processed/sci_active/sci_papers_q1_q2.csv](<../data/processed/sci_active/sci_papers_q1_q2.csv>) — Title, abstract and guideline selection used for chunk eligibility. Its filter differs from the broader SQL research view. 1769 rows · uid, doi, pmid, pmcid, title …

- [data/processed/sci_active/sci_patients.csv](<../data/processed/sci_active/sci_patients.csv>) — Patient export from v_sci_patients. Select a single ID and verify provenance before looking up assessments. 42 rows · patient_id, condition, age, sex, height_cm …

- [knowledge/clinical_assessments_manual.json](<../knowledge/clinical_assessments_manual.json>) — Reference definitions and change thresholds for assessment scales. Check condition, unit and direction before comparing scores.

- [scripts/audit_data_suitability.py](<../scripts/audit_data_suitability.py>) — Audits available clinical datasets and showcase cases. Run to regenerate the demo-case documentation.

- [scripts/prepare_sci_active.py](<../scripts/prepare_sci_active.py>) — Adds EXOSTIM to the base DB, creates four SCI views and writes patient and evidence exports. Requires the workbook, metadata and evidence CSV.

## Safety & diagnosis

### config/

Thresholds loaded by the rule engine.

- [config/device_limits.yaml](<../config/device_limits.yaml>) — Updated clinical and simulated hardware limits consumed by gait analysis, rules and maintenance.

### knowledge/

Reference catalogs and extracted study evidence.

- [knowledge/safety_contraindications.json](<../knowledge/safety_contraindications.json>) — Rule catalog with identifiers and actions. Match alerts to this catalog and check the actual predicates in safety_rules.py.

### src/clinical/

Evaluate alerts and filter candidate plans.

- [src/clinical/__init__.py](<../src/clinical/__init__.py>) — Marks src/clinical as a Python package. Use module imports from the project root.

- [src/clinical/diagnosis_support.py](<../src/clinical/diagnosis_support.py>) — Maps gait and clinical patterns to decision-support hypotheses and retrieves supporting evidence. Use analyze_clinical_patterns or diagnose_patient_from_db.

- [src/clinical/safety_rules.py](<../src/clinical/safety_rules.py>) — Evaluate contraindications and warning flags using check_patient, then screen plans via filter_safe_plans. Includes updated hardware and clinical checks.

## Search & copilot

### data/processed/rag/

Index build record. Generated passages and caches are ignored by Git.

- [data/processed/rag/answer_cache.json](<../data/processed/rag/answer_cache.json>) — Cached copilot outputs for offline use. Inspect patient and question context before using a cached answer.

- [data/processed/rag/index_manifest.json](<../data/processed/rag/index_manifest.json>) — Index manifest records 23,059 chunks and 9,848 SCI-eligible passages; local generated chunks/cache may need rebuilding.

### src/rag/

Convert articles into passages and search them offline.

- [src/rag/__init__.py](<../src/rag/__init__.py>) — Exposes search and chunking functions through lazy imports.

- [src/rag/chunk_papers.py](<../src/rag/chunk_papers.py>) — Checks catalog UIDs against SQLite, removes JATS boilerplate and splits text into tagged passages. Rebuild after catalog changes.

- [src/rag/copilot.py](<../src/rag/copilot.py>) — Loads one patient chart, builds an evidence query and synthesizes reports or answers with citation verification and offline extractive/cache fallbacks. Call generate_clinical_report or ask_clinical_copilot.

- [src/rag/retriever.py](<../src/rag/retriever.py>) — BM25 clinical passage search with SCI condition filtering and verified citations. Call search(query, k=5, condition="sci").

## Tests

### tests/

Regression checks for the two implemented components.

- [tests/test_bearing_classifier.py](<../tests/test_bearing_classifier.py>) — Regression tests for bearing classifier. Unit tests for M5-2 CWRU bearing vibration feature extractor and fault classifier. Entry points: test_no_file_leakage_between_train_and_test_in_either_split, test_extract_features_returns_12_finite_numbers, test_48khz_files_are_downsampled_to_12khz_before_windowing, test_all_four_classes_appear_in_training_set_of_both_splits, test_saved_model_loads_and_predicts.

- [tests/test_copilot.py](<../tests/test_copilot.py>) — Regression tests for copilot. M1-4 · Unit & Integration Tests for Local Qwen2.5-7B Clinical Copilot & DOI Firewall. Entry points: test_citation_firewall_strips_hallucinated_dois_and_keeps_verified, test_copilot_mocked_ollama_strips_fake_doi_and_populates_cache, test_copilot_offline_extractive_fallback_when_ollama_stopped, test_auto_clinical_report_zero_doctor_input_and_distinct_patient_charts.

- [tests/test_diagnosis_support.py](<../tests/test_diagnosis_support.py>) — Regression tests for diagnosis support. M1-3 · Unit & Integration Tests for Clinical Gait Anomaly & Diagnosis-Support Mapper. Entry points: test_normal_symmetric_lower_thoracic_sci_triggers_zero_anomalies, test_asymmetry_and_reduced_rom_return_db_verified_q1_q2_citations, test_fatigue_and_guarded_stance_patterns_detected, test_schema_agnostic_accepts_pydantic_style_and_dataclass_objects, test_real_exostim_db_diagnosis_and_single_patient_guard.

- [tests/test_gait_features.py](<../tests/test_gait_features.py>) — Regression tests for gait features. M3-1 · Unit & Integration Tests for 50 Hz Gait DSP & Feature Extraction (AI 1). Entry points: test_butterworth_filter_attenuates_high_freq_noise, test_normal_50hz_gait_cadence_and_stance_accuracy, test_knee_peak_fallback_when_foot_pressure_absent, test_asymmetry_over_15_pct_triggers_ai4_flag, test_fatigue_drop_over_15_pct_triggers_ai4_flag.

- [tests/test_member4_week1.py](<../tests/test_member4_week1.py>) — Regression tests for member4 week1. Tests for Member 4 (Hany) Week 1 deliverables: Entry points: test_m4_1_audit_covers_42_sci_and_all_4_showcase_cases, test_m4_2_patient_selector_isolates_sci_and_rejects_multi_patient_queries, test_m4_2_showcase_bundles_load_cleanly, test_m4_2_exostim_s01_meets_mcid_and_thresholds_not_hardcoded, test_m4_2_ui_has_zero_external_cdn_links.

- [tests/test_motor_health.py](<../tests/test_motor_health.py>) — Regression tests for motor health. Unit tests for M5-3 actuator thermal, current, and wear Joint Health Scorer. Entry points: test_scores_within_0_100_and_input_dataframe_unchanged, test_normal_asymmetry_and_fatigue_score_85_to_100, test_thermal_scenario_scores_below_40_critical, test_unsafe_error_code_triggers_critical, test_per_joint_inputs_override_shared_telemetry.

- [tests/test_retriever.py](<../tests/test_retriever.py>) — Run after indexing to check XML cleaning, DOI membership, condition filters, relevance and query timing.

- [tests/test_safety_rules.py](<../tests/test_safety_rules.py>) — Run after rule changes to check blockers, warnings, plan filtering and a real database example.

- [tests/test_simulate_scenarios.py](<../tests/test_simulate_scenarios.py>) — Regression tests for simulate scenarios. Unit tests for M5-1 simulated exoskeleton telemetry scenarios. Entry points: test_scenario_shape_and_columns, test_scenario_provenance_is_simulated, test_four_session_ids_are_unique, test_normal_walk_has_no_alerts_and_low_metrics, test_asymmetry_exceeds_limit_and_is_near_22_pct.

- [tests/test_stress_edge_cases.py](<../tests/test_stress_edge_cases.py>) — Regression tests for stress edge cases. Comprehensive Adversarial & Edge-Case Stress-Test Suite (M1-1 through M1-4). Entry points: test_citation_firewall_handles_multi_doi_brackets_and_dot_typos, test_compound_and_boundary_sci_levels, test_all_five_contraindications_plus_hw_fault_blocks_every_exo_plan, test_full_42_sci_patient_sweep_zero_crashes_and_100pct_verified_dois, test_temporal_isolation_baseline_interim_followup_no_future_leakage.

- [tests/test_tab_hardware.py](<../tests/test_tab_hardware.py>) — Regression tests for tab hardware. Headless Streamlit AppTest checks for M5-4 Tab 4 Hardware Health UI. Entry points: test_gauges_render_four_gauges_for_each_scenario, test_thermal_scenario_shows_critical_and_normal_shows_healthy, test_cwru_card_shows_both_macro_f1_numbers_and_all_three_caveats, test_cwru_card_handles_missing_metrics_file_without_crashing, test_tab_hardware_no_patient_telemetry_shows_notice_and_simulated_badge.

- [tests/test_unity_bridge.py](<../tests/test_unity_bridge.py>) — Regression tests for unity bridge. Tests for the AI 1 + AI 4 -> Unity 50 Hz replay bridge. Entry points: test_demo_bundle_contains_all_four_clinical_hardware_scenarios, test_export_unity_bundle_writes_valid_json_files.

## A2 branch

- config/a2_prototype_assumptions.json — A2-only file. Structured A2 configuration, evidence or demo output. Inspect schema and provenance before consuming.

- docs/a2_comprehensive_evidence_gap_audit.md — A2-only file. A2 Comprehensive Evidence and Data Gap Audit · This is a read-only, SCI-only audit of M2-1 through M2-6. The populated snapshot database was opened in SQLite read-only mode; the empty root database and source records were not modified. Existing evaluat

- docs/a2_demo_output.json — A2-only file. Structured A2 configuration, evidence or demo output. Inspect schema and provenance before consuming.

- docs/a2_demo_report.md — A2-only file. A2 Executable Demonstration Report (Measured SCI Only) · The demo writes `docs/a2_demo_output.json` and refreshes this report when run.

- docs/a2_integration_guide.md — A2-only file. A2 Integration Guide (SCI-Only) · This guide documents the public A2 interfaces (`M2-1` through `M2-6`), their JSON-serializable input/output schemas, AI4 safety integration, AI5 clinical-reporting compatibility, and remaining external dep

- docs/evidence_registry.json — A2-only file. Structured A2 configuration, evidence or demo output. Inspect schema and provenance before consuming.

- docs/forecaster_calibration.md — A2-only file. M2-6 SCI Forecaster Calibration · This report describes only the measured SCI EXOSTIM cohort. Synthetic records are excluded from every measured clinical metric.

- docs/outcome_coverage_report.md — A2-only file. A2 Outcome Coverage and Evidence Findings — Review this report when integrating A2.

- docs/patient_output_coverage.csv — A2-only file. Derived A2 output coverage table. Check included patient and outcome coverage before evaluation.

- docs/prototype_model_assumptions.md — A2-only file. A2 prototype prediction assumptions — Review this report when integrating A2.

- docs/prototype_output_coverage.csv — A2-only file. Derived A2 output coverage table. Check included patient and outcome coverage before evaluation.

- docs/same_injury_divergence.svg — A2-only file. Compare individual trajectories alongside same_injury_proof.md.

- docs/same_injury_proof.md — A2-only file. M2-5 Same-Injury Divergence Proof · Review the findings before enabling forecasts.

- knowledge/a2_sci_only_scope.md — A2-only file. A2 SCI-Only Scope · A2 is restricted to measured spinal cord injury (SCI) records.

- knowledge/a2_step3_1_data_and_prior_blockers.md — A2-only file. A2 Step 3.1: Forecasting Data and Prior Blockers · This is a data/prior feasibility review only. No forecasting model, prediction, clinical recommendation, plan ranking, data transformation, or patient-level analysis was performed.

- knowledge/a2_step3_2_real_sci_outcome_analysis.md — A2-only file. A2 Step 3.2 — Real SCI Visit-Ordered Outcome Analysis · This is a descriptive analysis only. It does not fit a model, estimate future outcomes, impute values, rank plans, or make treatment recommendations.

- knowledge/a2_step3_3_bayesian_evidence_assessment.md — A2-only file. A2 Step 3.3 — Outcome-Specific Bayesian Evidence Assessment · The continuous-scale candidates for a future *research-only* prototype are LEMS, SCIM-III, 6MWT, and TUG. They remain blocked pending parameter and time-axis evidence. WISCI-II and MAS are ordinal outcomes

- knowledge/a2_step3_4_forecasting_readiness_model_specification.md — A2-only file. A2 Step 3.4 — Forecasting Readiness & Model Specification · This is a documentation-only specification. **NO-GO for model implementation or forecast output for every outcome at present.** The measured cohort supports descriptive comparisons by ordered visit, but no

- knowledge/a2_step3_forecasting_feasibility.md — A2-only file. A2 Step 3: Bayesian Forecasting Design and Feasibility · Design and feasibility only. No forecasting model, prediction, clinical recommendation, or plan ranking is implemented by this report.

- knowledge/fitt_plans_sci.json — A2-only file. Candidate therapy catalog. Apply AI4 screening before displaying options.

- knowledge/priors_clean.json — A2-only file. Inspect unavailable prior slots and descriptive evidence before forecasting.

- knowledge/research_evidence/hank_wisci_ii_treatment_contrast.json — A2-only file. Review the independent HANK treatment contrast and its limitations before use.

- requirements-a2.txt — A2-only file. Install the branch runtime dependencies for A2 testing.

- schema/a2_patient_progress.schema.json — A2-only file. Structured A2 configuration, evidence or demo output. Inspect schema and provenance before consuming.

- scripts/build_a2_evidence_inventory.py — A2-only file. A2 Python source. Contains a syntax issue in the current branch; review before execution.

- scripts/evaluate_forecaster.py — A2-only file. Review evaluate forecaster before integration. Generate the M2-6 SCI forecaster calibration report. exostim_s01_through_s27_ids, load_measured_sci_patients, audit_synthetic_sessions, format_float

- scripts/prove_same_injury_divergence.py — A2-only file. Review prove same injury divergence before integration. M2-5 same-injury forecast and plan-comparison divergence proof. load_measured_pair, build_synthetic_pair, synthetic_software_forecaster, progressive_forecast

- scripts/run_a2_demo.py — A2-only file. Review run a2 demo before integration. Executable end-to-end A2 (SCI-only) demonstration on the measured database. run_demo, render_demo_markdown, parse_args, main

- src/ai/a2_analysis.py — A2-only file. Review a2 analysis before integration. Descriptive, patient-isolated analysis of measured SCI assessment visits. A2AnalysisError, VisitChangeSummary, OutcomeSummary, A2DescriptiveAnalysis

- src/ai/a2_data.py — A2-only file. Review a2 data before integration. SCI-only, patient-isolated, read-only access to the active SCI data views. A2DataError, DatabaseNotFoundError, DatabaseReadError, MissingViewsError

- src/ai/a2_empirical_models.py — A2-only file. Review a2 empirical models before integration. Fold-local Bayesian outcome models built only from measured training patients. FoldPrediction, predict_from_exostim_training_fold

- src/ai/a2_evaluation.py — A2-only file. Review a2 evaluation before integration. SCI-only patient-level next-recorded-visit evaluation. EvaluationResult, evaluate_leave_one_patient_out, evaluate_calibration_matrix

- src/ai/a2_forecaster.py — A2-only file. Review a2 forecaster before integration. SCI-only evidence-gated, patient-local research forecasting primitives for A2. ForecastRequest, ReviewedModelEvidence, ForecastResult, ordered_eligible_assessments

- src/ai/a2_hank_evidence.py — A2-only file. Review a2 hank evidence before integration. Calculations for the isolated, research-only HANK WISCI-II evidence record. WelchMeanChangeContrast, calculate_welch_mean_change_contrast

- src/ai/a2_plateau.py — A2-only file. Review a2 plateau before integration. A2 adapter for AI4-owned plateau alerts. PlateauResult, A2PlateauAdapter

- src/ai/a2_preparation.py — A2-only file. Review a2 preparation before integration. Patient-local assessment and session validation for future A2 forecasting. MeasurementRule, PreparationFlag, MeasurementStatus, ProvenanceEligibility

- src/ai/a2_ranker.py — A2-only file. Review a2 ranker before integration. AI4-first plan comparison; no treatment-efficacy model is bundled. SafetyContext, PlanComparisonScore, PlanComparisonResult, A2PlanRanker

- src/ai/a2_service.py — A2-only file. Review a2 service before integration. Serializable, patient-scoped A2 service contract for API/dashboard callers. A2Service

- src/ai/a2_source_status.py — A2-only file. Review a2 source status before integration. Read-only mapping of EXOSTIM workbook outcome-status markers. SourceStatusMappingError, SourceMeasurementStatus, ExostimSourceStatusOverlay

- src/ai/build_priors.py — A2-only file. Review build priors before integration. M2-1: SCI-only evidence registry and clean prior-generation pipeline. make_prior_key, build_clean_priors, write_clean_priors, load_clean_priors

- src/ai/forecaster.py — A2-only file. Review forecaster before integration. M2-3: SCI-only, patient-isolated forecasting interface. LogTimeForecastResult, fit_single_patient_log_time, PatientIsolatedForecaster

- src/ai/plan_ranker.py — A2-only file. Review plan ranker before integration. M2-4: Five-plan SCI FITT catalog and AI4-first plan-ranking interface. load_sci_fitt_catalog, SciPlanRankingResult, SciPlanRanker

- src/ai/prototype_predictions.py — A2-only file. Explicit, configurable prototype prediction outputs for academic demos. Entry points: load_config, day1_prior_bands, patient_continuous_forecasts, wisci_ordinal_forecast.

- src/clinical/mcid.py — A2-only file. Review mcid before integration. SCI-only minimum clinically important difference comparisons. MCIDResult, PriorBand, convert_10mwt_seconds_to_speed, compare_sci_mcid

- src/clinical/safety_rules.py — Also on main; A2 has a separate version. M1-1 · Clinical Contraindication & Configurable Safety-Flag Engine (AI 4). Entry points: load_safety_catalog, load_limits, is_lesion_at_or_above_t6, check_patient, filter_safe_plans.

- tests/test_a2_analysis.py — A2-only file. Run to verify a2 analysis.  synthetic_analysis_database, analysis, test_analysis_isolates_patients_and_excludes_simulated_records, test_outcome_direction_and_ordinal_scales_are_respected

- tests/test_a2_data.py — A2-only file. Run to verify a2 data.  patient_database, test_loader_returns_only_requested_patient_and_preserves_provenance, test_all_patient_queries_are_read_only, test_missing_database_raises_clear_error_without_creating_file

- tests/test_a2_demo.py — A2-only file. Run to verify a2 demo. Tests for the executable A2 measured-SCI demonstration. test_executable_a2_demo_runs_on_measured_db_and_produces_outputs

- tests/test_a2_hank_evidence.py — A2-only file. Run to verify a2 hank evidence.  test_hank_change_contrast_calculations_match_record, test_hank_record_preserves_source_and_protocol_provenance, test_hank_record_is_not_an_active_a2_prior_or_plan, test_welch_calculation_rejects_invalid_inputs

- tests/test_a2_integration.py — A2-only file. Run to verify a2 integration. Cross-module integration tests for A2 (M2-1..M2-6), AI4 safety, and AI5 schema readiness. test_end_to_end_a2_interfaces_produce_serializable_ai5_ready_payloads, test_a2_service_integrates_with_ai4_using_real_db_patient_and_telemetry, test_a2_ai4_contraindication_on_high_sci_db_profile_blocks_exoskeleton, test_a2_ai4_plateau_adapter_integrates_via_service

- tests/test_a2_measured_calibration.py — A2-only file. Run to verify a2 measured calibration. Optional read-only SCI-only calibration against the recovered database. test_measured_sci_calibration_is_patient_held_out_and_no_stroke_execution

- tests/test_a2_preparation.py — A2-only file. Run to verify a2 preparation.  synthetic_database, preparer, test_preparation_keeps_each_patient_isolated, test_missing_invalid_and_zero_measurements_have_explicit_status

- tests/test_a2_prototype.py — A2-only file. Run to verify a2 prototype. Synthetic-only behavior tests; all records and model values here are fixtures. test_normal_normal_posterior_and_student_t_quantiles_are_correct, test_evidence_gated_forecast_returns_predictive_interval_for_test_fixture, test_patient_local_update_and_fold_model_are_stateless_and_personalized, test_other_patient_history_does_not_change_forecast_with_fixed_evidence

- tests/test_a2_source_status.py — A2-only file. Run to verify a2 source status.  exostim_overlay, test_workbook_status_overlay_maps_patient_stage_and_outcome, test_preparation_preserves_source_status_and_excludes_ineligible_values, test_carried_forward_status_is_preserved_when_processed_value_differs

- tests/test_build_priors.py — A2-only file. Run to verify build priors. Tests for M2-1 SCI-only clean evidence registry and priors pipeline. test_priors_clean_json_exists_and_contains_safe_offline_registry, test_priors_clean_excludes_stroke_and_simulated_and_never_fabricates, test_priors_clean_retains_independent_hank_record_separately, test_keyed_priors_cover_sci_ais_outcome_plan_and_stay_unavailable

- tests/test_evaluate_forecaster.py — A2-only file. Run to verify evaluate forecaster. Tests for the M2-6 read-only SCI forecaster evaluation protocol. test_exostim_range_filter_is_scoped_and_ordered, test_synthetic_session_evaluation_is_explicitly_blocked, test_missing_synthetic_sources_are_reported_as_blocked, test_measured_evaluation_loads_only_s01_through_s27

- tests/test_forecaster_m2_3.py — A2-only file. Run to verify forecaster m2 3. Tests for M2-3 patient-isolated forecasting interface. test_default_forecaster_uses_populated_readonly_db_and_blocks_calendar, test_default_forecaster_rejects_stroke_patients, test_single_patient_log_time_blocks_measured_without_independent_evidence, test_single_patient_log_time_bounds_shrink_over_sessions_1_to_12_without_cross_reads

- tests/test_mcid.py — A2-only file. Run to verify mcid. Focused tests for M2-2 SCI MCID comparisons. test_sci_mcid_constants_are_science_only_and_scoped, test_exostim_s01_lems_24_to_34_is_meaningful, test_exostim_s11_lems_4_to_4_is_no_change_not_claimed_clinical_plateau, test_delta_below_or_equal_mcid_is_not_meaningful

- tests/test_plan_ranker_m2_4.py — A2-only file. Run to verify plan ranker m2 4. Tests for M2-4 five-plan SCI FITT catalog and AI4-first plan ranker. test_five_plan_sci_fitt_catalog_structure_and_no_invented_effects, test_missing_safety_inputs_fail_closed_before_ranking, test_contraindication_blocks_exoskeleton_plans_first, test_fatigue_and_spasticity_flags_attach_advisories_without_inventing_effects

- tests/test_prototype_predictions.py — A2-only file. Entry points: test_day1_80_bands_use_configured_normal_predictive_spread, test_patient_forecasts_are_patient_local_at_4_and_8_weeks, test_insufficient_history_uses_explicit_assumed_anchor_without_inventing_history, test_forecast_is_patient_local_deterministic_and_respects_score_limits, test_wisci_ordinal_probabilities_sum_to_one_and_respect_boundaries.

- tests/test_safety_rules.py — Also on main; A2 has a separate version. Unit tests for M1-1: Clinical Contraindication & Configurable Safety-Flag Engine. Entry points: test_clean_patient_triggers_zero_alerts, test_contra_01_osteoporosis_blocks_exoskeleton, test_contra_02_cardiovascular_instability_blocks, test_contra_03_pressure_injury_blocks, test_contra_04_fixed_contracture_blocks.

- tests/test_same_injury_divergence.py — A2-only file. Run to verify same injury divergence. Tests for M2-5 same-injury divergence proof. test_s01_and_s03_have_different_interim_forecasts_without_future_leakage, test_synthetic_twin_pair_is_deterministic_and_diverges, test_changing_synthetic_twin_a_does_not_change_twin_b_forecast, test_same_injury_script_generates_report_and_svg

## Maintenance

### data/simulated/scenarios/

Four generated 50 Hz demo scenario traces and plots.

- [data/simulated/scenarios/asymmetry.csv](<../data/simulated/scenarios/asymmetry.csv>) — Asymmetry simulated scenario telemetry CSV. Load through load_scenarios.py for demo evaluation.

- [data/simulated/scenarios/asymmetry.png](<../data/simulated/scenarios/asymmetry.png>) — Asymmetry simulated scenario trace plot. Review for expected signal and fault behavior.

- [data/simulated/scenarios/fatigue.csv](<../data/simulated/scenarios/fatigue.csv>) — Fatigue simulated scenario telemetry CSV. Load through load_scenarios.py for demo evaluation.

- [data/simulated/scenarios/fatigue.png](<../data/simulated/scenarios/fatigue.png>) — Fatigue simulated scenario trace plot. Review for expected signal and fault behavior.

- [data/simulated/scenarios/normal.csv](<../data/simulated/scenarios/normal.csv>) — Normal simulated scenario telemetry CSV. Load through load_scenarios.py for demo evaluation.

- [data/simulated/scenarios/normal.png](<../data/simulated/scenarios/normal.png>) — Normal simulated scenario trace plot. Review for expected signal and fault behavior.

- [data/simulated/scenarios/thermal.csv](<../data/simulated/scenarios/thermal.csv>) — Thermal simulated scenario telemetry CSV. Load through load_scenarios.py for demo evaluation.

- [data/simulated/scenarios/thermal.png](<../data/simulated/scenarios/thermal.png>) — Thermal simulated scenario trace plot. Review for expected signal and fault behavior.

### models/

Recorded benchmark metrics and local model destinations.

- [models/cwru_metrics.json](<../models/cwru_metrics.json>) — Recorded bearing-classification benchmark metrics, confusion matrices and split details. The file-split macro F1 is 0.9039. This is CWRU performance only.

### src/maintenance/

Scenario generation, bearing classification and actuator health.

- [src/maintenance/__init__.py](<../src/maintenance/__init__.py>) — Package exports and import setup.

- [src/maintenance/bearing_classifier.py](<../src/maintenance/bearing_classifier.py>) — Reads CWRU recordings, extracts time/frequency features and evaluates file-separated models. Raw CWRU dataset and trained model may require separate setup.

- [src/maintenance/load_scenarios.py](<../src/maintenance/load_scenarios.py>) — Loads named simulated scenarios into SQLite and evaluates them through safety rules. Use a staging database when importing.

- [src/maintenance/motor_health.py](<../src/maintenance/motor_health.py>) — Fits and loads motor anomaly model and scores actuator health using telemetry and configurable limits.

- [src/maintenance/simulate_scenarios.py](<../src/maintenance/simulate_scenarios.py>) — Generates normal, asymmetry, fatigue and thermal demo scenarios and plots. Use them to exercise alerts and hardware views.

## Dashboard

### .streamlit/

Streamlit application settings.

- [.streamlit/config.toml](<../.streamlit/config.toml>) — Streamlit UI configuration. Controls the local dashboard theme and settings.

- [scripts/preview_tab_hardware.py](<../scripts/preview_tab_hardware.py>) — Standalone Streamlit preview for the hardware-health panel and simulated scenarios.

### src/ui/

Streamlit clinical cockpit and data access.

- [src/ui/__init__.py](<../src/ui/__init__.py>) — Streamlit Clinical Cockpit UI package (Member 4 — Hany). Package exports and import setup.

- [src/ui/app.py](<../src/ui/app.py>) — Four-tab Streamlit cockpit for selecting SCI patients, overview and safety, gait, recovery and hardware. Run streamlit run src/ui/app.py. Forecast tab shows assessment deltas and published prior bands.

- [src/ui/data_access.py](<../src/ui/data_access.py>) — Validates single patient IDs, reads SCI views and prototype telemetry, loads priors and derives MCID and Day-1 prior bands for the UI.

- [src/ui/tab_hardware.py](<../src/ui/tab_hardware.py>) — Reusable Streamlit hardware panel for joint gauges, scenario plots and CWRU metrics. Preview independently before integrating.

## Gait & 3D

### src/gait/

Gait features and Unity bridge.

- [src/gait/__init__.py](<../src/gait/__init__.py>) — Gait signal processing, telemetry feature extraction, and log validation (AI 1). Package exports and import setup.

- [src/gait/telemetry_features.py](<../src/gait/telemetry_features.py>) — Filters telemetry, segments gait cycles, computes symmetry, cadence, ROM and fatigue. Use the feature functions with sampled gait frames.

- [src/gait/unity_bridge.py](<../src/gait/unity_bridge.py>) — Builds Unity-compatible payloads from a specified patient/session or a simulated demo. Exports a bundle or serves it locally.

### src/ui/components/

3D playback assets.

- [src/ui/components/exo_replay_3d.html](<../src/ui/components/exo_replay_3d.html>) — Local procedural 3D exoskeleton viewer. Use for gait replay and joint-angle visualization.

### src/ui/components/vendor/

Bundled browser libraries.

- [src/ui/components/vendor/three.min.js](<../src/ui/components/vendor/three.min.js>) — Bundled Three.js dependency used by the 3D replay offline.
