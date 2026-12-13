# Cosmos Bionics Digital Twin — Complete Data Dictionary & Usage Guide

**Project Root:** `/home/mohamed-yasser/workspace/projects/exo-digital-twin`  
**Total Local Data:** ~7.6 GB across 6 categories + unified 9-table SQLite database (`data/exo_digital_twin.db`)

This guide explains **what every dataset contains, what every key variable stands for, and exactly where each dataset plugs into your AI, Unity 3D Digital Twin, and Predictive Maintenance pipeline.**

---

## 1. Van Criekinge et al. (2023) — Full-Body Stroke & Healthy Gait (`papers/data/`, 2.8 GB)

**Provenance:** `measured` (Real clinical motion-capture study, CC BY 4.0)  
**Files:**
- `MAT_normalizedData_PostStrokeAdults_v27-02-23.mat` (**2.91 GB**) — 50 real stroke survivors
- `MAT_normalizedData_AbleBodiedAdults_v06-03-23.xlsx` (**37.7 MB**) — 138 healthy able-bodied adults (ages 20–89 across 7 decades)
- `MATdatafiles_description_v1.3_LST.xlsx` — official variable dictionary
- `NrStrides.xlsx` — clean kinematic & kinetic stride counts per age decade

### What the Variables Stand For
- **Participant & Clinical Metadata (`Data.Sub(#).sub_char`):**
  - `Weight` (kg), `Age` (yrs), `Male` (1/0), `Height` (mm), `LegLength` (mm)
  - `TPS`: **Time Post Stroke (days)** — acute / subacute / chronic stage
  - `LesionLeft`: 1 = left hemisphere lesion (right hemiparesis), 0 = right hemisphere lesion
  - `FAC`: **Functional Ambulation Category (0–5)** — human physical assistance needed to walk
  - `POMA`: **Tinetti Performance-Oriented Mobility Assessment** — balance & gait fall-risk score
  - `TIS`: **Trunk Impairment Scale** — trunk stability & coordination
- **Measurement & Gait Events (`meas_char`, `events`):**
  - `AnalogFrameRate` (force plates & EMG Hz), `VideoFrameRate` (3D optical markers Hz)
  - `ICstart` / `ICstop`: Initial Contact (heel-strike) start and end of a full stride (0–100% gait cycle, time-normalized to 1,001 points)
  - `TO`: Toe-Off event (separates **Stance Phase** from **Swing Phase**)
- **3D Full-Body Kinematics, Kinetics & EMG (`Lsegmented_Bdata`, `Lsegmented_Ldata`, etc.):**
  - 3D marker trajectories (mm: `x` anterior-posterior, `y` mediolateral, `z` vertical) for head (`HED*`), pelvis (`PEL*`), trunk (`TRX*`, `C7`, `T10`, `SACR`), and lower limbs
  - `CentreOfMass` (3D CoM trajectory in mm), 3D joint angles (hip, knee, ankle, pelvis, trunk), joint moments/kinetics, and surface EMG

### Exact Uses in Your Project
1. **Unity 3D Human Digital Twin:** Provides real **healthy vs. hemiplegic stroke 3D joint-angle curves** (0–100% gait cycle) so you can animate realistic stroke compensations (stiff-knee, circumduction, asymmetry, pelvic drop) vs. healthy walking on your Unity Humanoid avatar.
2. **Gait Abnormality & Diagnosis-Support AI:** Compare any new patient's gait cycle against the 138 healthy age-matched norms to flag abnormal ROM, stance asymmetry, and compensation patterns.
3. **Clinical Baseline Mapping:** Links real biomechanical gait abnormalities to real clinical scores (`FAC`, `POMA`, `TIS`, `TPS`).

---

## 2. Georgia Tech EPIC Lab — Multi-Terrain Biomechanics (`data/AB06`, `AB07`, `AB08`, 3.8 GB)

**Provenance:** `measured` (Real human multimodal biomechanics, Camargo et al.)  
**Files:** **5,217 `.mat` files** across 3 able-bodied subjects (`AB06`: 1,719; `AB07`: 1,839; `AB08`: 1,659) and **5 locomotion activities**: `levelground`, `treadmill`, `ramp`, `stair`, `static`. *(Note: saved as MATLAB `table` objects inside `.mat` v5 files.)*

### What the 12 Modalities Stand For
| Folder | Stands For | What It Measures |
|---|---|---|
| `ik` / `ik_offset` | **Inverse Kinematics** | Anatomical 3D joint angles (hip, knee, ankle, pelvis) in degrees |
| `id` | **Inverse Dynamics** | Estimated **human biological joint torques** (Nm) — *distinct from robot motor torque* |
| `jp` | **Joint Power** | Mechanical power generated/absorbed at hip, knee, ankle (W) |
| `imu` | **Inertial Measurement Unit** | Wearable 3-axis accelerometer & 3-axis gyroscope streams on thigh, shank, foot, trunk |
| `emg` | **Surface Electromyography** | Electrical muscle activation (quadriceps, hamstrings, tibialis anterior, gastrocnemius, soleus, gluteus) |
| `fp` | **Force Plates** | 3D Ground Reaction Forces (GRF) & center of pressure |
| `gon` | **Goniometers** | Direct wearable joint-angle sensors across hip/knee/ankle |
| `gcLeft` / `gcRight` | **Gait Cycle Phase (L/R)** | Ground-truth 0–100% gait cycle percentage for left and right legs |
| `markers` | **Optical Markers** | Raw 3D motion-capture marker positions |
| `conditions` | **Trial Conditions** | Speed, incline/ramp angle, stair height, trial start/end timestamps |

### Exact Uses in Your Project
1. **Sensor Signal-Processing Pipeline:** Build and test filtering, gait-cycle segmentation (`gcLeft`/`gcRight`), and **derived kinematics** (computing `angular_velocity` and `angular_acceleration` from `ik`/`gon` angles) before Cosmos hardware arrives.
2. **Multi-Terrain Exoskeleton Control & Unity Transitions:** Teach/test activity classification (level walking vs. ramps vs. stairs) and animate smooth terrain transitions in Unity.
3. **Human vs. Robot Torque Separation:** Use `id` (biological joint torque) as the reference benchmark when modeling how much torque the human contributes vs. how much the Cosmos exoskeleton supplies.

---

## 3. Zenodo `10534055` — Stroke Wearable-Sensor IMU (`data/raw/stroke_imu_zenodo/`, 1.8 MB)

**Provenance:** `measured` (Real clinical stroke IMU study, CC BY 4.0)  
**Files:** **100 CSVs** — **10 real stroke survivors × 2 clinical visits** (`visit1`, `visit2`) with bilateral foot IMUs (`left_foot_core_params.csv`, `right_foot_core_params.csv`, `aggregate_params.csv`).

### What the Columns Stand For
- `stride_length` (m), `clearance` (foot ground clearance in m — key for **foot-drop** detection!), `stride_time` (s), `swing_time` (s), `stance_time` (s), `stance_ratio` (stance/stride), `speed` (m/s), `cadence_avg` (steps/min), `*_CV` (coefficient of variation — gait stability/variability), `is_outlier`, `turning_step`, `interrupted`.

### Exact Uses in Your Project
1. **Real Visit-to-Visit Progress Tracking:** Your **only real longitudinal clinical data** (Visit 1 → Visit 2) — tests whether your monitoring module accurately detects real changes in walking speed, foot clearance, cadence, and L/R stance asymmetry over time.
2. **Foot-Drop & Asymmetry Alert Testing:** Real stroke `clearance` and `left vs. right stance_ratio` values validate your clinical warning thresholds.

---

## 4. PhysioNet `gaitndd` v1.0.0 — Plantar-Pressure Gait Dynamics (`data/raw/biomech_georgia_tech/physionet_gaitndd/`, 500 KB)

**Provenance:** `measured` (Real foot-switch / FSR insole study, ODC-By 1.0)  
**Files:** 20 subjects (`.ts` interval files + `.hea` headers @ 300 Hz + `subject-description.txt`).

### What the Columns Stand For
- `subject-description.txt`: Group (`control`, `als`), `AGE`, `HEIGHT` (m), `Weight` (kg), `gender`, `GaitSpeed` (m/s).
- `.ts` columns (13 cols per stride): elapsed time, L/R stride intervals (s), L/R swing intervals (s & %), L/R stance intervals (s & %), double-support interval (s & %).

### Exact Uses in Your Project
1. **Foot-Contact & Gait-Phase Detection Prototype:** Real foot-pressure insole timing benchmarks (`stance %`, `swing %`, `double support %`) for the Cosmos exoskeleton's foot-pressure sensors.
2. **Gait Variability / Fatigue Benchmarking:** Baseline healthy vs. neurological stride-to-stride timing variability.

---

## 5. CWRU Bearing Fault Dataset (`data/raw/maint_bearing/cwru_dataset/`, 890 MB)

**Provenance:** `measured` (Real industrial bearing test rig, Case Western Reserve University)  
**Files:** **161 `.mat` files** across `Normal`, `IR` (Inner Race fault), `OR` (Outer Race fault), and `B` (Ball fault) at 0.007", 0.014", 0.021" fault diameters and 12 kHz / 48 kHz sampling.

### What the Variables Stand For
- `X###_DE_time`: Drive-End accelerometer vibration time series (~120k–480k samples)
- `X###_FE_time`: Fan-End accelerometer vibration time series
- `X###_BA_time`: Base accelerometer vibration time series
- `X###RPM`: Motor shaft rotational speed (RPM)

### Exact Uses in Your Project
1. **Predictive Maintenance Algorithm Development (Category 5):** Train and benchmark vibration anomaly detectors / fault classifiers (FFT spectral features, RMS, kurtosis, Isolation Forest, Autoencoder) to prove the ML pipeline works on real rotating-machinery faults. *(Method development only — NOT direct validation of Cosmos actuators.)*

---

## 6. Simulated Prototype Datasets (`data/simulated/` & `data/patients/`)

**Provenance:** `simulated` (Explicitly labelled unverified prototypes generated by `scripts/generate_simulated_data.py`)

### A. `cosmos_telemetry.csv` (2,400 rows @ 50 Hz)
- **Variables:** `robot_hip_angle_l/r_deg`, `robot_knee_angle_l/r_deg` *(robot actuator angles)*, `calc_knee_ang_vel_deg_s`, `calc_knee_ang_acc_deg_s2` *(calculated derivatives)*, `motor_current_a`, `motor_temp_c`, `measured_motor_torque_nm`, `encoder_ticks`, `foot_pressure_l/r_n`, `imu_acc_z_g`, `imu_gyro_y_dps`, `battery_voltage_v`, `operating_hours`, `error_code` (`NONE`, `WARN_THERMAL_DRIFT`, `WARN_OVERCURRENT`, `ERR_ENCODER_SLIP`).
- **Use:** End-to-end testing of the **Unity exoskeleton twin**, live sensor-ingestion API, and real-time hardware fault alerts until Cosmos shares real logs.

### B. `longitudinal_patient_profiles.csv` (30), `longitudinal_sessions.csv` (480), `longitudinal_assessments.csv` (90) + `data/patients/SIM_P001`–`SIM_P030`
- **Variables:** 15 Stroke + 15 SCI synthetic patients × 16 sessions each, strictly isolated into 30 separate folders (`profile.json`, `sessions.csv`, `assessments.csv`), covering all 10 clinical scales (`FMA-LE`, `BBS`, `10MWT`, `6MWT`, `TUG`, `MAS`, `FAC`, `LEMS`, `SCIM-III`, `WISCI-II`), exoskeleton assist %, step count, dosage, and adverse events across 4 individual responder profiles (`fast_responder`, `moderate_responder`, `plateau_fatigue`, `spasticity_limited`).
- **Use:** Build and test the **per-patient Bayesian progress forecaster**, **effectiveness monitor** (detecting when a patient falls below their 80% forecast band), **Bayesian plan optimiser**, and **strict patient-isolation tests** (confirming zero cross-patient data leakage).

### C. `actuator_degradation.csv` (300 rows)
- **Variables:** 0–600 operating hours with progressive `vibration_rms`, `motor_current_a`, `motor_temp_c`, `fault_label`, `severity`, `maintenance_action`.
- **Use:** Test Remaining Useful Life (RUL) trend alerts and thermal/current safety thresholds in the maintenance dashboard.

---

## 7. Clinical Research Knowledge Base (`papers/` & `knowledge/`)

**Provenance:** `published_aggregate` (Official Europe PMC + OpenAlex APIs, filtered by SCImago SJR 2025/2026)

### What It Contains
- **`papers/metadata.csv` (4,456 papers, strictly 2016–2026 Q1 & Q2):** `2,853 Q1` (`q1_papers.csv`), `1,603 Q2` (`q2_papers.csv`), `2,128 core` (`core_papers.csv`: guidelines, meta-analyses, RCTs, commercial exo & core neurorehab journals), plus **614 open-access full-text JATS XMLs** (`papers/fulltext/`) and `archive_2005_2015_q1q2.csv` (119 classic pre-2016 papers).
- **`knowledge/evidence_table.csv` / `.json` (624 rows):** Structured extraction of `condition`, `recovery_stage`, `interventions`, `dosage_mentions`, `outcomes_measured`, `reported_effect_snippet`, `adverse_events_mentioned`, `doi`, `journal_quartile`.
- **`knowledge/clinical_assessments_manual.json`:** Exact scoring ranges, protocols, clinical cutoffs, and published **MCID / MDC** thresholds for all 10 assessments.
- **`knowledge/safety_contraindications.json`:** 5 absolute contraindications (osteoporosis/fracture, cardiovascular instability, pressure ulcers, fixed contractures, autonomic dysreflexia) + 5 automated session warning triggers.

### Exact Uses in Your Project
1. **RAG Evidence Copilot (LLM):** Index `papers/fulltext/` + `metadata.csv` + `clinical_assessments_manual.json` so the physiotherapist can ask clinical questions and receive **cited, Q1/Q2-backed answers** (never hallucinated).
2. **Literature-Backed Bayesian Priors:** `evidence_table.csv` + MCIDs provide the starting expected-response range for any new patient — **never borrowing from other patients' private data** (directly satisfying Dr. Mina's requirement).
3. **Automated Clinical Safety Gate:** `safety_contraindications.json` blocks unsafe exoskeleton recommendations and flags high spasticity (`MAS >= 3`), fatigue, asymmetry (`>15%`), or plateauing for clinician review.

---

## 8. Unified 9-Table Database (`data/exo_digital_twin.db`, 3.25 MB)

Connects all of the above through `schema/schema.sql` (`patient_profiles`, `clinical_assessments`, `rehabilitation_sessions`, `gait_measurements`, `exoskeleton_telemetry`, `maintenance_events`, `research_documents`, `model_predictions`, `doctor_reports`) so your **AI backend, Streamlit clinician dashboard, and Unity Digital Twin** all query one clean, provenance-tagged source of truth.
