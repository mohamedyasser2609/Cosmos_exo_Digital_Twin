# Active Phase-1 Dataset Bundle: Spinal Cord Injury (SCI) Focus

This folder contains the **active SCI-only data views** for our 3-week Cosmos Bionics Digital Twin prototype.

> **Stroke Data Preserved for Phase 2:** All Stroke datasets (Van Criekinge 50 stroke 3D mocap, Zenodo 10534055 stroke IMU, 15 synthetic stroke patients, and 480 stroke Q1/Q2 evidence rows) remain **100% intact** in `data/raw/`, `data/patients/SIM_P001..P015/`, `papers/`, and `data/exo_digital_twin.db` — simply excluded from these active SCI views so the team stays focused on SCI first.

## Files in This Folder
- `sci_patients.csv` — **42 SCI patients** (**27 real** measured EXOSTIM incomplete-SCI RCT patients + **15 synthetic** longitudinal SCI patients `SIM_P016`–`SIM_P030`)
- `sci_assessments.csv` — **126 longitudinal SCI assessments** (**81 real** EXOSTIM Pre/Post/Follow-Up rows + **45 synthetic** rows across `LEMS`, `MAS`, `10MWT`, `6MWT`, `TUG`, `WISCI-II`, `SCIM-III`)
- `sci_exostim_priors_by_arm.json` — Real Pre → Post → Follow-Up mean/SD clinical gains by RCT arm (`tscs` = Exoskeleton + tSCS vs. `sham` = Exoskeleton alone) for **Salma (`AI 2`)**
- `sci_evidence_table.csv` — **144 high-evidence Q1/Q2 rows** (`sci`, `stroke_and_sci`, and neurorehab guidelines)
- `sci_papers_q1_q2.csv` — **1769 SCI & exoskeleton Q1/Q2 papers (2016–2026)** for **M + P + F (`AI 4` RAG)**

## Matching SQLite Views in `data/exo_digital_twin.db`
- `v_sci_patients`
- `v_sci_assessments`
- `v_sci_sessions`
- `v_sci_research`
