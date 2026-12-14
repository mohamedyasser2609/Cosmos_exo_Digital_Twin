# Dataset & Research Papers Access Guide

## Team Google Drive Hub (Primary Team Download)

- **Main Hub Folder:** https://drive.google.com/drive/folders/18kMMJZlf7ypxeON5rBiChyk6j4RYupH5
  - **Team Docs & PDFs (`01_Team_Docs_and_PDFs`):** https://drive.google.com/drive/folders/1zNNbrgnEovXhnoaueNeRHUWPZXj2roZ7
  - **Datasets & Research Papers (`02_Datasets_and_Research_Papers`):** https://drive.google.com/drive/folders/1rmGd_J2mELynGcZmkn-3sXziuxqeoYou

### Quick Unpack Into Your Cloned Repo
All `.zip` packages preserve the exact relative paths of this repository. Download the archives you need into the repository root and run `unzip -o <archive.zip>`:

| Package in Drive (`02_Datasets_and_Research_Papers/`) | Size | Target Folders Unpacked | Needed By |
| :--- | :---: | :--- | :--- |
| **`01_Research_Papers_Q1_Q2_and_RAG_Index.zip`** | `44 MB` | `papers/`, `knowledge/`, `data/processed/rag/` | **All tracks** (`4,456` Q1/Q2 papers, `614` JATS XMLs, prebuilt `BM25` RAG index) |
| **`02_Phase1_SCI_Clinical_DB_and_Datasets.zip`** | `3.3 MB` | `data/exo_digital_twin.db`, `data/processed/sci_active/`, `data/patients/`, `data/simulated/`, `data/raw/` | **All tracks** (Unified 9-table DB + `42` active SCI profiles + `EXOSTIM` RCT) |
| **`03_Omar_Exoskeleton_IMU_SDALLE.rar`** | `160 MB` | Place in `data/raw/exo_sdalle_zenodo_14841611/` (`unrar x` or `7z x`) | **Omar (`Member 3` — `AI 1` & 3D Twin)** |
| **`04_Track5_CWRU_Bearing_Fault_Dataset.zip`** | `234 MB` | `data/raw/maint_bearing/cwru_dataset/` (`161` `.mat` files) | **M + P + F (`Track 5` — `AI 3` Hardware Fault ML)** |
| **`05_AbleBodied_138Subjects_Normalized_Gait.zip`** | `36 MB` | `papers/data/` (`138` able-bodied normalized kinematics & EMG) | **Omar & Salma** *(optional healthy reference)* |

---

## Original Open-Access Sources & Licenses

1. **EXOSTIM Incomplete-SCI Exoskeleton RCT Dataset (Zenodo `10995944`)**
   - **Location:** `data/raw/sci_rct_zenodo_10995944/PUBLIC DATASET EXOSTIM_clean.xlsx` *(52 KB — tracked in Git)*
   - **Contents:** 27 real incomplete-SCI RCT participants undergoing exoskeleton gait training (`SCI LEVEL`, `AIS SCORE`, `LEMS`, `MAS`, `10MWT`, `6MWT`, `TUG`, `WISCI-II`, `SCIM-III` across Pre / Post / Follow-Up).
   - **License:** CC BY 4.0.

2. **DATASET_SDALLE — Lower-Limb Exoskeleton Multi-IMU (Zenodo `14841611`)**
   - **Location:** `data/raw/exo_sdalle_zenodo_14841611/` *(160 MB — hosted on Team Drive above)*
   - **Direct Zenodo fallback:** `curl -fL "https://zenodo.org/api/records/14841611/files/Dataset_SDALLE.rar/content" -o data/raw/exo_sdalle_zenodo_14841611/Dataset_SDALLE.rar`

3. **CWRU Bearing Fault Vibration Dataset (Case Western Reserve University)**
   - **Location:** `data/raw/maint_bearing/cwru_dataset/` *(161 `.mat` files — hosted on Team Drive above)*
   - **Git fallback:** `git clone --depth 1 https://github.com/s-whynot/CWRU-dataset.git data/raw/maint_bearing/cwru_dataset`

4. **PhysioNet Gait in Neurodegenerative Disease (`gaitndd` v1.0.0)**
   - **Location:** `data/raw/biomech_georgia_tech/physionet_gaitndd/` *(tracked in Git)*
   - **License:** Open Data Commons Attribution License (ODC-By 1.0).

5. **Stroke Wearable-Sensor IMU Dataset (Zenodo `10534055` — Preserved for Phase 2)**
   - **Location:** `data/raw/stroke_imu_zenodo/` *(tracked in Git)*
   - **License:** CC BY 4.0.

---

## Optional External / Credentialed Archives (Phase 2 & Extended Biomechanics)

- **SCAI-SCI Gait Dataset (PhysioNet — Credentialed Access):** https://physionet.org/content/scai-sci-gait/1.0.0/ → drop into `data/raw/sci_scai_physionet/`
- **Robotic Hip Exoskeleton Biomechanics — Molinaro et al. (*Nature* 2024, Dryad):** https://datadryad.org/dataset/doi:10.5061/dryad.8kprr4xsv → drop into `data/raw/exo_hip_molinaro_dryad/`
- **Full-Body Stroke Gait Dataset — Van Criekinge et al. (2023, Figshare):** https://doi.org/10.6084/m9.figshare.c.6503791.v1 → drop into `papers/data/`
- **Georgia Tech EPIC Lab Biomechanics — Camargo et al. (2021):** https://www.epic.gatech.edu/opensource-biomechanics-camargo-et-al/ → drop into `data/AB06..AB08/`
