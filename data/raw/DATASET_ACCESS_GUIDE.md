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

---

## Requires Manual / Credentialed User Download (Drop-In Ready)

The following datasets require either PhysioNet credentialed sign-off or a browser click (blocked to automated CLI clients). Once downloaded, place them in the folders below and re-run `scripts/ingest_all_to_db.py`:

### 1. SCAI-SCI Gait Dataset (PhysioNet — Credentialed Access)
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
