# Cosmos Bionics Exoskeleton Digital Twin & Physiotherapy AI Copilot

Evidence-based lower-limb exoskeleton rehabilitation digital twin and clinical decision-support system (**Phase 1: Spinal Cord Injury · SCI-First**), built on a unified 9-table patient-isolated SQLite architecture and 4,456 verified Q1/Q2 research papers (2016–2026).

## Core Engineering Guardrails
- **Clinician-in-the-Loop Decision Support Only:** Monitors 50 Hz gait & hardware telemetry, retrieves Q1/Q2 clinical evidence, and forecasts **80% uncertainty intervals** (`p10–p90`) — never autonomous clinical orders. Every recommendation requires explicit physiotherapist sign-off (`Approve / Modify / Reject`).
- **Strict Per-Patient Isolation (`0%` Cross-Patient Learning):** No cross-patient data pooling or training. Forecasts initialize from stratified published Q1/Q2 priors and update strictly on that individual patient's own sessions (`data/patients/<patient_id>/`).
- **Explicit Data Provenance:** Every measurement, threshold, and record is tagged as `measured`, `calculated`, `simulated`, or `published_aggregate`.
- **Phase-1 SCI Focus (Phase-2 Stroke Preserved):** Active runtime views (`v_sci_*`) and `data/processed/sci_active/` isolate Spinal Cord Injury cohorts (`EXOSTIM` RCT + synthetic longitudinal SCI), while keeping all Stroke datasets untouched on disk for Phase 2.

---

## System Architecture (`AI 1` – `AI 5`)

| Module | Method | Role |
| :--- | :--- | :--- |
| **`AI 1` · Gait & Biomechanics** | 50 Hz Butterworth DSP (`scipy`) + Three.js 3D Twin | Filtering, heel-strike gait segmentation, cadence, ROM, L/R symmetry index, and offline 3D replay |
| **`AI 2` · Recovery Forecaster** | Conjugate Normal-Normal Bayesian Regression | Per-patient 4–8 week `80%` credible trajectory bands + MCID evaluation + safety-filtered FITT plan ranking |
| **`AI 3` · Predictive Maintenance** | File-Split Random Forest + Isolation Forest (`scikit-learn`) | Bearing vibration fault classification (CWRU benchmark) + `0–100%` actuator thermal/current health score |
| **`AI 4` · Safety & Clinical RAG** | Deterministic Rule Engine + Offline BM25 (`rank-bm25`) | Hard contraindication/red-flag screening (`CONTRA_01..05`, `FLAG_*`) + top-k Q1/Q2 SCI passage retrieval |
| **`AI 5` · Clinical Report Copilot** | Local `Qwen2.5-7B-Instruct` (Ollama) + Citation Verifier | Synthesizes validated model outputs and retrieved Q1/Q2 DOIs into clinician-ready assessment reports |

---

## Repository Layout

```text
exo-digital-twin/
├── config/
│   └── device_limits.yaml          # Actuator demo thresholds (tagged simulated_demo_threshold)
├── data/
│   ├── exo_digital_twin.db         # Unified 9-table SQLite database + v_sci_* views
│   ├── processed/sci_active/       # Active Phase-1 SCI bundle (42 SCI patients, EXOSTIM priors, 1,769 SCI papers)
│   ├── patients/                   # Strictly isolated per-patient folders (EXOSTIM_S01..S27, SIM_P001..P030)
│   ├── raw/                        # Open-access datasets (EXOSTIM SCI RCT, PhysioNet gait, CWRU, SDALLE)
│   └── simulated/                  # 50 Hz prototype Cosmos telemetry & actuator degradation traces
├── knowledge/                      # Q1/Q2 evidence table, clinical MCID manuals, safety_contraindications.json
├── papers/                         # 4,456 SCImago-verified Q1/Q2 papers (2016–2026) + 614 JATS full-text XMLs
├── schema/schema.sql               # 9-table relational schema
├── scripts/                        # Data ingestion, SCI active bundle preparation, and corpus builders
├── src/                            # Application modules (clinical, rag, ai, gait, maintenance, contracts, api, ui)
└── tests/                          # Pytest verification suite
```

---

## Team Datasets & Research Papers Hub (Google Drive)

Large raw datasets, prebuilt RAG caches, and team documentation PDFs are hosted on the shared **Cosmos Bionics Digital Twin Team Hub**:
- **Google Drive Hub:** https://drive.google.com/drive/folders/18kMMJZlf7ypxeON5rBiChyk6j4RYupH5
- See `data/raw/DATASET_ACCESS_GUIDE.md` for per-member download & `unzip` instructions.

---

## Quick Start

```bash
# Run unit tests in the project virtual environment
.venv/bin/pytest -v

# Refresh the Phase-1 SCI active bundle & SQLite views
.venv/bin/python scripts/prepare_sci_active.py
```
