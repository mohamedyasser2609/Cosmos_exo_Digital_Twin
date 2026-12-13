# Cosmos Bionics Exoskeleton Digital Twin & Physiotherapy AI Copilot

Data foundation, curated Q1/Q2 clinical literature corpus, and unified 9-table patient-isolated database for an evidence-based exoskeleton rehabilitation digital twin (Stroke & Spinal Cord Injury).

## Core Design Principles
- **Clinician-in-the-loop decision support:** The AI monitors gait, surfaces evidence-backed therapy options, and forecasts expected progress ranges — it never takes autonomous clinical actions.
- **Strict patient isolation:** No cross-patient data mixing. Each patient's history is isolated (`data/patients/<patient_id>/`) and forecasts start from published Q1/Q2 literature priors updated only with that patient's own sessions.
- **Explicit provenance tracking:** Every database record is tagged as `measured`, `calculated`, `simulated`, or `published_aggregate`.

## Repository Structure
- `schema/schema.sql` — Unified 9-table relational schema (`patient_profiles`, `clinical_assessments`, `rehabilitation_sessions`, `gait_measurements`, `exoskeleton_telemetry`, `maintenance_events`, `research_documents`, `model_predictions`, `doctor_reports`).
- `papers/` — **4,456 strictly 2016–2026 Q1 & Q2 papers** (`2,853 Q1`, `1,603 Q2`, `2,128 core`) filtered via official SCImago SJR rankings (`sjr_latest.csv`), plus **614 open-access full-text XMLs** (`papers/fulltext/`).
- `knowledge/` — Structured clinical evidence table (`evidence_table.csv` / `.json`, 624 high-evidence rows), official scoring manuals & MCID/MDC cutoffs (`clinical_assessments_manual.json`), and safety/contraindication rules (`safety_contraindications.json`).
- `data/exo_digital_twin.db` — Populated SQLite database combining all 6 data categories.
- `data/raw/` — Downloaded open-access datasets (`stroke_imu_zenodo/`, `biomech_georgia_tech/physionet_gaitndd/`) plus `DATASET_ACCESS_GUIDE.md` for cloning the CWRU bearing dataset (890 MB, gitignored) and dropping in credentialed/browser-only datasets (PhysioNet SCAI-SCI, Figshare Van Criekinge 2023).
- `data/simulated/` & `data/patients/` — Clearly labelled synthetic longitudinal Stroke & SCI cohorts (30 patients × 16 sessions, strictly isolated per patient), unverified prototype Cosmos exoskeleton telemetry (`cosmos_telemetry.csv`), and simulated actuator degradation logs (`actuator_degradation.csv`).
- `scripts/` — Reproducible pipelines (`build_evidence_table.py`, `generate_simulated_data.py`, `ingest_all_to_db.py`, `generate_task_plan_docs.py`, `generate_member_task_pdf.py`, `generate_simple_technical_pdf.py`).
- `DATA_GAP_REPORT.md` — Full audit and status across all 6 data categories.
- `TASKS_3_WEEKS.md` / `TASKS_3_WEEKS.csv` / `Cosmos_Bionics_Digital_Twin_3_Week_Task_Plan.pdf` (by Week) / `Cosmos_Bionics_Digital_Twin_Member_Task_Plan.pdf` (by Member) / `Cosmos_Bionics_Digital_Twin_Simple_Technical_Guide.pdf` (1-page-per-member simplified technical guide) — Finalized 3-week execution plan.

## Quick Setup
```bash
# Optional: pull the 890 MB CWRU Bearing Fault dataset for predictive maintenance
git clone --depth 1 https://github.com/s-whynot/CWRU-dataset.git data/raw/maint_bearing/cwru_dataset

# Regenerate simulated data & rebuild the unified SQLite database
python3 scripts/generate_simulated_data.py
python3 scripts/ingest_all_to_db.py
```
