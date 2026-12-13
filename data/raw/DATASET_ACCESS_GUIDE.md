# Public Dataset Access & Drop-In Guide

## Already Downloaded Locally (Open Access)

1. **Stroke Wearable-Sensor IMU Dataset (Zenodo `10534055`)**
   - **Location:** `data/raw/stroke_imu_zenodo/`
   - **Contents:** 10 stroke patients × 2 visits each (`processed/` stride-by-stride gait features & foot trajectories).
   - **License:** CC BY 4.0.

2. **PhysioNet Gait in Neurodegenerative Disease (`gaitndd` v1.0.0)**
   - **Location:** `data/raw/biomech_georgia_tech/physionet_gaitndd/`
   - **Contents:** Plantar-pressure / force-sensitive resistor (FSR) gait dynamics (stride, stance, swing, double-support intervals) for neurological & healthy control subjects.
   - **License:** Open Data Commons Attribution License (ODC-By 1.0).

3. **CWRU Bearing Fault Vibration Dataset (Case Western Reserve University)**
   - **Location:** `data/raw/maint_bearing/cwru_dataset/`
   - **Contents:** 890 MB (162 `.mat` files) of normal, inner-race, outer-race, and ball fault vibration measurements for predictive-maintenance anomaly-detection prototyping.

4. **EXOSTIM Incomplete-SCI Exoskeleton RCT Dataset (Zenodo `10995944`)**
   - **Location:** `data/raw/sci_rct_zenodo_10995944/PUBLIC DATASET EXOSTIM_clean.xlsx` *(52 KB — tracked in Git)*
   - **Contents:** Real incomplete-SCI RCT participants undergoing exoskeleton gait training with `SCI LEVEL`, `AIS SCORE`, `TIME FROM INJURY (days)`, `LEMS`, and `MAS` across Pre / Post / Follow-Up.
   - **License:** CC BY 4.0.

5. **DATASET_SDALLE — Lower-Limb Exoskeleton Multi-IMU (Zenodo `14841611`)**
   - **Location:** `data/raw/exo_sdalle_zenodo_14841611/` *(168 MB — local only, gitignored)*
   - **Contents:** Multi-IMU wearable robotics locomotion & activity-recognition logs for lower-limb exoskeletons.
   - **Re-download:** `curl -fL "https://zenodo.org/api/records/14841611/files/Dataset_SDALLE.rar/content" -o data/raw/exo_sdalle_zenodo_14841611/Dataset_SDALLE.rar`

---

## Requires Manual / Browser or Credentialed User Download (Drop-In Ready)

The following datasets require either PhysioNet credentialed sign-off or a browser click (blocked to automated CLI clients). Once downloaded, place them in the folders below:

### 1. Robotic Hip Exoskeleton Biomechanics — Molinaro et al. (*Nature* 2024, Dryad)
- **URL:** https://datadryad.org/dataset/doi:10.5061/dryad.8kprr4xsv
- **Why manual:** Dryad's API requires an auth token for CLI downloads (`401`); browser download is open and free (`AB01.zip`–`AB20.zip`, ~55–93 MB each).
- **Target folder:** `data/raw/exo_hip_molinaro_dryad/`
- **What it adds:** Real 200 Hz exoskeleton encoder position/velocity, commanded & measured motor torque (`trq_cmd`, `trq_mea`), IMUs, and human joint moments.

### 2. ExoGait-Benchmark — Fourier X2 Lower-Limb Exoskeleton (Dryad, 5.5 GB)
- **URL:** https://datadryad.org/dataset/doi:10.5061/dryad.70rxwdc6j
- **What it adds:** 19 subjects walking in a lower-limb hip-knee exoskeleton across 5 terrains (level, ramps, stairs).

### 3. SCAI-SCI Gait Dataset (PhysioNet — Credentialed Access)
- **URL:** https://physionet.org/content/scai-sci-gait/1.0.0/
- **Why manual:** Requires a free PhysioNet account, CITI Human Research training completion, and signing the Data Use Agreement.
- **Target folder:** `data/raw/sci_scai_physionet/`
- **What it adds:** 240 adults with SCI (motion capture, EMG, force plates, LEMS, SCIM III, gait speed/cadence/step length).

### 2. Full-Body Stroke Gait Dataset — Van Criekinge et al. (2023) (Figshare — Browser Download)
- **URL:** https://doi.org/10.6084/m9.figshare.c.6503791.v1
- **Why manual:** Figshare's AWS WAF blocks automated CLI requests (`403 Forbidden`) and requires a standard web browser download.
- **Target folder:** `data/raw/stroke_fullbody_figshare/`
- **What it adds:** 50 stroke survivors + 138 healthy controls (3D motion capture, joint kinematics/kinetics, EMG, C3D + ready-to-analyze tables).

### 3. Georgia Tech EPIC Lab Biomechanics (Camargo et al. 2021 — Optional Full Archive)
- **URL:** https://www.epic.gatech.edu/opensource-biomechanics-camargo-et-al/
- **Target folder:** `data/raw/biomech_georgia_tech/`
- **What it adds:** Full level-ground, ramp, and stair walking mocap + IMU + EMG + goniometer + force-plate archive.
