# Cosmos Bionics Digital Twin — Team Execution Guide

> **Phase 1 Scope:** Spinal Cord Injury (SCI-First) &nbsp;|&nbsp; **Core Rule:** `0%` Cross-Patient Learning &nbsp;|&nbsp; **Runtime:** 100% Offline (`Python` + `FastAPI` + `Streamlit` + `Three.js` + `Ollama Qwen2.5-7B`)

- **Antigravity Local Agent Handoff:** [docs/AGENT_CONTEXT.md](AGENT_CONTEXT.md)
- **Full Project & Decision History:** [docs/CHAT_HISTORY_README.md](CHAT_HISTORY_README.md)
- **Team Google Drive Hub (PDFs & Datasets):** https://drive.google.com/drive/folders/18kMMJZlf7ypxeON5rBiChyk6j4RYupH5
- **Notion Tasks Tracker:** https://app.notion.com/p/40eaa68578b48037ba97cc2a722e4228

---

## Quick Navigation

1. [Team Ownership Overview](#1-team-ownership-overview)
2. [Recommended Build Order](#2-recommended-build-order)
3. [Track 1 — M + P + F (`AI 4` & `AI 5`: Safety Rules, RAG & LLM Copilot)](#track-1--m--p--f-ai-4--ai-5-safety-rules-rag--llm-copilot)
4. [Member 2 — Salma (`AI 2`: Patient Recovery ML & Plan Ranker)](#member-2--salma-ai-2-patient-recovery-ml--plan-ranker)
5. [Member 3 — Omar (`AI 1`: 50 Hz Gait DSP & 3D Exoskeleton Twin)](#member-3--omar-ai-1-50-hz-gait-dsp--3d-exoskeleton-twin)
6. [Member 4 — Hany (Doctor Dashboard UI, Charts & PDF Report)](#member-4--hany-doctor-dashboard-ui-charts--pdf-report)
7. [Track 5 — M + P + F (`AI 3`: Hardware Fault ML & Offline Ops)](#track-5--m--p--f-ai-3-hardware-fault-ml--offline-ops)
8. [Track 6 — M + P + F (Frozen Contracts, Isolated DB & FastAPI)](#track-6--m--p--f-frozen-contracts-isolated-db--fastapi)
9. [Reference PDFs & Dataset Packs (Team Google Drive Hub)](#9-reference-pdfs--dataset-packs-team-google-drive-hub)

---

## 1. Team Ownership Overview

| Track | Owner(s) | Module | Primary Responsibility | Progress |
| :--- | :--- | :--- | :--- | :--- |
| **Track 1** | **M + P + F** | `AI 4` + `AI 5` | Hard safety rules, offline Q1/Q2 BM25 RAG, local `Qwen2.5-7B` cited copilot | `M1-1`, `M1-2` Done (`20/20` tests on `main`) |
| **Member 2** | **Salma** | `AI 2` | Stratified SCI priors, MCID scorer, per-patient Bayesian 80% forecaster, FITT ranker | Ready to start |
| **Member 3** | **Omar** | `AI 1` + `3D` | 50 Hz Butterworth gait analyzer, offline Three.js Human+Exo 3D viewer, CSV uploader | Ready to start |
| **Member 4** | **Hany** | `UI` + `PDF` | 4-tab Streamlit clinical cockpit, Plotly 80% fan charts, doctor sign-off, 1-page PDF | Ready to start |
| **Track 5** | **M + P + F** | `AI 3` + `Ops` | CWRU file-split Random Forest, Isolation Forest motor health (`0–100%`), `run_offline.sh` | Ready to start |
| **Track 6** | **M + P + F** | `DB` + `API` | Frozen Pydantic schemas, single-patient SQLite repository, FastAPI routes, leakage test | **Start First (`M6-1`)** |

---

## 2. Recommended Build Order

```text
[1] Track 6 (M6-1 & M6-2): Freeze schemas.py + PatientIsolatedRepository (src/db.py)
        │
        ├──► Track 1 (M1-2..M1-4): BM25 SCI Retriever ──► Diagnosis Mapper ──► Ollama Copilot
        ├──► Salma   (M2-1..M2-4): SCI Priors ──► MCID ──► Bayesian 80% Fan ──► Safe Plan Ranker
        ├──► Omar    (M3-1..M3-5): 50 Hz Gait DSP ──► Three.js 3D Rig ──► Color Alerts & Embed
        ├──► Track 5 (M5-1..M5-3): 4 Sensor Scenarios ──► CWRU RF ──► Motor Health Scorer
        │
        ▼
[2] Track 6 (M6-3 & M6-4) + Hany (M4-2..M4-5): Wire FastAPI ──► 4-Tab Streamlit UI ──► 1-Page PDF
        │
        ▼
[3] Week 3 Verification: 0.000% Leakage Proof (M6-5) + Calibration (M2-6) + Offline Demo (M5-5/M5-6)
```

---

## Track 1 — M + P + F (`AI 4` & `AI 5`: Safety Rules, RAG & LLM Copilot)

> **Setup:** `.venv` ready (`rank-bm25`, `lxml`, `pyyaml`, `requests`, `pytest`)  
> **Inputs:** `knowledge/safety_contraindications.json`, `config/device_limits.yaml`, `papers/fulltext/` (614 XMLs), `data/processed/sci_active/sci_papers_q1_q2.csv` (1,769 SCI papers)

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M1-1`** ✅ | W1 | `src/clinical/safety_rules.py`<br>`tests/test_safety_rules.py` | Deterministic `CONTRA_01..05` & `FLAG_*` evaluator + `filter_safe_plans()` + `T6` autonomic dysreflexia check. | **Completed** (`13/13` pytest passing). |
| **2 · `M1-2`** ✅ | W1 | `src/rag/chunk_papers.py`<br>`src/rag/retriever.py` | Parse 612 verified JATS XMLs (strip `<ref-list>`) + 1,769 SCI Q1/Q2 abstracts into `chunks.jsonl`; build offline BM25 `search(query, k=5, condition="sci")`. | **Completed** (`23,059` chunks, `9,848` SCI, `~82 ms` query, `7/7` tests). |
| **3 · `M1-3`** | W2 | `src/clinical/diagnosis_support.py`<br>`tests/test_diagnosis_support.py` | Map gait/clinical anomalies (`asymmetry > 15%`, low knee/hip ROM, fatigue drop, `MAS >= 3`, `<= T6` autonomic) to hypotheses + top 2–3 cited Q1/Q2 papers. | Asymmetric input outputs cited SCI evidence tagged `decision_support_only`. |
| **4 · `M1-4`** | W2 | `src/rag/copilot.py` | Prompt local Ollama `qwen2.5:7b` strictly with top-5 BM25 chunks; strip any unretrieved DOIs; save fallback answers to `answer_cache.json`. | Answers clinical SCI questions offline with `0` hallucinated DOIs. |
| **5 · `M1-5`** | W3 | `scripts/audit_citations.py`<br>`docs/citation_audit.md` | Benchmark 20 SCI physiotherapy prompts; verify 100% of cited DOIs exist in `exo_digital_twin.db` and Recall@5 `>= 85%`. | Audit report passes 20/20 citation validity checks. |
| **6 · `M1-6`** | W3 | `docs/safety_and_privacy.md` | 1-page clinical governance brief for Dr. Mina (clinician sign-off, single-patient isolation, provenance badges, simulated `65 °C` demo limits). | Ready for Week-3 review packet. |

---

## Member 2 — Salma (`AI 2`: Patient Recovery ML & Plan Ranker)

> **Setup:** `mkdir -p src/ai && touch src/ai/__init__.py` (`numpy`, `scipy`, `pandas`, `pytest`)  
> **Inputs:** `data/processed/sci_active/sci_patients.csv` (42 SCI), `sci_assessments.csv` (126), `sci_exostim_priors_by_arm.json`, `sci_evidence_table.csv` (144), `knowledge/clinical_assessments_manual.json`

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M2-1`** | W1 | `src/ai/build_priors.py`<br>`knowledge/priors_clean.json` | Combine real `EXOSTIM` arm gains (`tscs` vs `sham`) + `sci_evidence_table.csv` into priors keyed by `(condition="sci", ais_grade, outcome, plan_id)`. | `priors_clean.json` loads `(mean_gain, sd_gain, source_dois)` with zero Stroke pooling. |
| **2 · `M2-2`** | W1 | `src/clinical/mcid.py`<br>`tests/test_mcid.py` | Compare patient deltas against SCI MCID (`10MWT: 0.10 m/s`, `6MWT: 45.8 m`, `LEMS: 4 pts`) + return wide Day-1 80% prior band (`mean ± 1.28*sd`). | `pytest` flags `EXOSTIM_S01` (`LEMS 24→34`) meaningful and `EXOSTIM_S11` (`4→4`) plateau. |
| **3 · `M2-3`** | W2 | `src/ai/forecaster.py`<br>`tests/test_forecaster.py` | Fit $y(t) = y_0 + \beta\ln(1+t)$ via closed-form Normal-Normal Bayesian update on **one patient's sessions only**; return `[ci_lower_80, predicted_mean, ci_upper_80]`. | 80% band shrinks smoothly from Session 1 → 12 and reads `0` rows from other patients. |
| **4 · `M2-4`** | W2 | `src/ai/plan_ranker.py`<br>`knowledge/fitt_plans_sci.json` | Filter 5 SCI FITT therapy plans through `filter_safe_plans()` first, then rank safe plans by 8-week forecast adjusted for fatigue/spasticity flags. | `FLAG_FATIGUE` ranks *Short-Bout Exo* above *60-min Continuous*; `CONTRA_01` blocks all exo plans. |
| **5 · `M2-5`** | W3 | `scripts/prove_same_injury_divergence.py` | Run forecaster + ranker on similar-baseline SCI pairs (`EXOSTIM_S01` vs `EXOSTIM_S03` + twin synthetic pair) to prove divergent curves & plans. | Saves `docs/same_injury_proof.md` + divergence chart for Dr. Mina. |
| **6 · `M2-6`** | W3 | `scripts/evaluate_forecaster.py` | Evaluate Sessions `1–8 → 9–16` (`SIM_P016..030`) and `Pre/Post → FU` (`EXOSTIM_S01..S27`) reporting MAE and empirical 80% coverage. | Empirical coverage lands within `70–90%` in `docs/forecaster_calibration.md`. |

<details>
<summary><strong>Salma's Bayesian Update Formula (Click to expand)</strong></summary>

For patient sessions $t_1 \dots t_k$ with $x_i = \ln(1 + t_i)$ and baseline $y_0$:

$$\sigma_{\text{post}}^{-2} = \sigma_{\text{prior}}^{-2} + \sigma_{\varepsilon}^{-2}\sum_{i=1}^{k} x_i^2, \qquad \mu_{\text{post}} = \sigma_{\text{post}}^2\left(\sigma_{\text{prior}}^{-2}\mu_{\text{prior}} + \sigma_{\varepsilon}^{-2}\sum_{i=1}^{k} x_i(y_i - y_0)\right)$$

- **Confidence Tier:** `Prior Only` (0 sessions) · `Low` (1–2) · `Medium` (3–5) · `High` (6+)
- **Plateau Flag:** `True` when the last 3 measured sessions fall below `ci_lower_80`.
</details>

---

## Member 3 — Omar (`AI 1`: 50 Hz Gait DSP & 3D Exoskeleton Twin)

> **Setup:** `mkdir -p src/gait src/ui/components/vendor && touch src/gait/__init__.py` (save `three.min.js` locally in `vendor/` for offline mode)  
> **Inputs:** `data/simulated/cosmos_telemetry.csv` (2,400 rows @ 50 Hz), `data/raw/biomech_georgia_tech/physionet_gaitndd/`, optional `Dataset_SDALLE.rar`

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M3-1`** | W1 | `src/gait/telemetry_features.py`<br>`tests/test_gait_features.py` | 4th-order Butterworth low-pass (`8 Hz`), heel-strike/toe-off detection, cadence, L/R stance %, Symmetry Index, hip/knee ROM, peak velocity, fatigue drop %. | `pytest` validates cadence within `±5%` and realistic `60–65%` stance on real gait trials. |
| **2 · `M3-2`** | W1 | `src/ui/components/exo_replay_3d.html` | Procedural Three.js lower-body skeleton (pelvis, thighs, shanks, feet) inside exoskeleton struts, cuffs, and hip/knee motor hubs with 4 angle test sliders. | Opening HTML in browser smoothly bends legs + exo frame at 60 FPS with mouse orbit. |
| **3 · `M3-3`** | W2 | `src/ui/components/exo_replay_3d.html` | Bind 50 Hz frame JSON `[{t, hip_l, hip_r, knee_l, knee_r, temp_c, asym_flag, error_code}]` with Play/Pause, scrubber, speed (`0.25x–1x`), and angle HUD. | 200-frame bout from `cosmos_telemetry.csv` walks smoothly in browser. |
| **4 · `M3-4`** | W2 | `src/ui/components/exo_replay_3d.html` | Dynamic joint glow: steel-cyan normal → **Amber (`#F59E0B`)** when `symmetry_index > 15%` → **Pulsing Red (`#EF4444`)** when `motor_temp_c > 65 °C` or fault code. | Fault session `SIM_P001_S05` turns overheating joint red at frame 120. |
| **5 · `M3-5`** | W3 | `src/ui/components/viewer_3d.py` | Wrap `exo_replay_3d.html` + bundled local `three.min.js` via `streamlit.components.v1.html()` (`render_exo_3d(frames, summary)`). | 3D viewer renders inside Streamlit with Wi-Fi turned **OFF**. |
| **6 · `M3-6`** | W3 | `src/gait/log_uploader.py` | External CSV column-mapper (`timestamp`, `hip_l/r`, `knee_l/r`, `motor_temp_c`, `motor_current_a`) → validates units → runs DSP → animates 3D twin. | Uploading an external CSV animates and scores gait in `< 2 s` with zero code edits. |

---

## Member 4 — Hany (Doctor Dashboard UI, Charts & PDF Report)

> **Setup:** `mkdir -p src/ui src/reports && .venv/bin/pip install --no-cache-dir streamlit plotly reportlab`  
> **Inputs:** Track 6 FastAPI endpoints (`/patients`, `/analysis`, `/forecast`, `/copilot/ask`, `/hardware/status`, `/reports`)

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M4-1`** | W1 | `scripts/audit_data_suitability.py`<br>`docs/demo_cases.md` | Audit all 42 active SCI profiles and lock 4 showcase patients: `EXOSTIM_S01` (fast responder), `EXOSTIM_S03` (plateau), `EXOSTIM_S04` (`MAS=3` spasticity alert), `SIM_P016` (50 Hz 3D + thermal fault). | `docs/demo_cases.md` lists exact IDs, expected alerts, and demo script. |
| **2 · `M4-2`** | W1 | `src/ui/app.py` | 4-tab Streamlit shell: **(1) Overview & Safety**, **(2) 3D Gait & Biomechanics**, **(3) Forecast & Therapy Plans**, **(4) Exoskeleton Hardware Health**, with `MEASURED` vs `SIMULATED` badges. | `streamlit run src/ui/app.py` switches cleanly across all 4 showcase SCI patients. |
| **3 · `M4-3`** | W2 | `src/ui/charts.py` | Interactive Plotly charts: patient history dots + shaded 80% Bayesian fan (`ci_lower_80`–`ci_upper_80`) + dashed MCID threshold + Plan A vs Plan B bar comparison. | Switching `EXOSTIM_S01` ↔ `EXOSTIM_S03` updates curves, MCID lines, and confidence badges. |
| **4 · `M4-4`** | W2 | `src/ui/copilot_panel.py` | Cited Doctor Q&A box (clickable `[DOI]` pills), blocked-plan explanations, and mandatory **Approve / Modify / Reject** sign-off form saving to `doctor_reports`. | Clicking **Approve/Modify** writes a timestamped clinician record into SQLite. |
| **5 · `M4-5`** | W3 | `src/reports/pdf_report.py` | 1-page ReportLab clinical PDF: SCI profile, provenance badge, gait summary, safety flags, 80% forecast table, Q1/Q2 DOIs, clinician sign-off, and support-only disclaimer. | 1-click download in Streamlit exports a clean 1-page PDF. |
| **6 · `M4-6`** | W3 | `docs/demo_walkthrough.mp4` | Record 3-minute offline backup screen capture walking through all 4 showcase SCI cases end-to-end. | Backup video saved and verified playable offline. |

---

## Track 5 — M + P + F (`AI 3`: Hardware Fault ML & Offline Ops)

> **Setup:** `mkdir -p src/maintenance models && touch src/maintenance/__init__.py`  
> **Inputs:** `data/raw/maint_bearing/cwru_dataset/` (161 `.mat` files), `data/simulated/cosmos_telemetry.csv`, `data/simulated/actuator_degradation.csv`, `config/device_limits.yaml`

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M5-1`** | W1 | `src/maintenance/simulate_scenarios.py` | Create 4 named 50 Hz demo telemetry bouts (`Normal`, `>18% Asymmetry`, `Fatigue Drop`, `>67 °C Thermal Spike`) using `config/device_limits.yaml` (`provenance="simulated"`). | All 4 scenarios query from SQLite and trigger exact expected flags in `safety_rules.py`. |
| **2 · `M5-2`** | W1 | `src/maintenance/bearing_classifier.py`<br>`tests/test_bearing_classifier.py` | Split 161 CWRU `.mat` files **80/20 by file** (zero window leakage), slice 2,048-sample windows, extract 12 time + FFT features, train `RandomForestClassifier`, save `models/cwru_rf.joblib`. | Held-out file-split Macro-F1 `>= 0.90` and `pytest` passes. |
| **3 · `M5-3`** | W2 | `src/maintenance/motor_health.py` | Fit `IsolationForest` on normal actuator hours (`0–360 h`) + combine thermal/current margins (`65 °C`, `12 A`) into a **0–100% Joint Health Score** per actuator. | Normal bouts score `85–100%`; thermal/wear faults drop `< 40%` (`critical`). |
| **4 · `M5-4`** | W2 | `src/ui/tab_hardware.py` | Build Tab 4 UI: 4 hip/knee health gauges, temp/current traces with `65 °C Simulated Demo Limit` line, and CWRU benchmark card (`Transferable Benchmark`). | Renders cleanly inside Hany's `src/ui/app.py`. |
| **5 · `M5-5`** | W3 | `docs/hardware_ml_metrics.md`<br>`run_offline.sh` | Export CWRU confusion matrix & metrics; create 1-command `run_offline.sh` launching FastAPI + Streamlit (with `answer_cache.json` fallback if Ollama is off). | Turning Wi-Fi **OFF** and running `./run_offline.sh` boots the full app cleanly. |
| **6 · `M5-6`** | W3 | `tests/test_end_to_end_demo_cases.py` | Full integration pytest running all 4 showcase SCI cases (`DB → AI 1–5 → PDF bytes`). | `4/4` showcase cases pass end-to-end with zero errors. |

---

## Track 6 — M + P + F (Frozen Contracts, Isolated DB & FastAPI)

> **Setup:** `mkdir -p src/contracts src/api && .venv/bin/pip install --no-cache-dir fastapi uvicorn pydantic httpx`  
> **Inputs:** `data/exo_digital_twin.db` (`v_sci_patients`, `v_sci_assessments`, `v_sci_sessions`, `v_sci_research`)

| Step | Week | Target File(s) | What to Build | Done When |
| :--- | :---: | :--- | :--- | :--- |
| **1 · `M6-1`** ⚡ | W1 | `src/contracts/schemas.py`<br>`tests/test_contracts.py` | **Do First:** Freeze Pydantic v2 schemas, explicit units (`m/s`, `m`, `deg`, `Nm`, `C`, `A`), and `Provenance` enum across `PatientProfile`, `GaitSummary`, `SafetyAlert`, `ForecastResult`, `TherapyPlanOption`, `HardwareHealth`, `DoctorReportCreate`. | All tracks import `src.contracts.schemas` with zero key/unit mismatches. |
| **2 · `M6-2`** ⚡ | W1 | `src/db.py`<br>`src/api/main.py` | Build `PatientIsolatedRepository` requiring a single non-empty `patient_id` on every patient query (rejects wildcards/lists; defaults to `v_sci_*` views). Expose `GET /patients` and `GET /patients/{id}/overview`. | `uvicorn src.api.main:app` serves `EXOSTIM_S01` cleanly and blocks multi-patient queries. |
| **3 · `M6-3`** | W2 | `src/api/routes_patients.py` | Wire `GET /patients/{id}/session/{sid}/analysis` combining Omar's gait DSP + 50 Hz frames, Salma's MCID deltas, and Track 1's `SafetyAlert` list. | Populates Hany's Tabs 1 & 2 live. |
| **4 · `M6-4`** | W2 | `src/api/routes_patients.py` | Wire `GET /patients/{id}/forecast`, `POST /copilot/ask`, `GET /hardware/status`, and `POST /patients/{id}/reports` (doctor sign-off persistence). | **Mid-Week-2 Gate:** 1 SCI patient runs end-to-end `DB → AI 1–5 → 3D → Sign-Off`. |
| **5 · `M6-5`** | W3 | `tests/test_patient_isolation.py` | Mutate `Patient A`'s sessions to extreme values in a temp DB copy and assert **exact `0.000000` difference** on `Patient B`'s Bayesian forecast and plan ranking. | `pytest` passes 100% — mathematical isolation proof for Dr. Mina. |
| **6 · `M6-6`** | W3 | `docs/technical_defense_qa.md` | 1-page team Q&A cheat-sheet covering 80% uncertainty fans vs point accuracy, `0%` cross-patient leakage, `EXOSTIM` `138.6 s → 0.0 m/s` sentinel, CWRU file split, and clinician sign-off. | All 6 teammates briefed for final presentation. |

---

## 9. Reference PDFs & Dataset Packs (Team Google Drive Hub)

All printable PDF guides, workflow diagrams, and large `.gitignore`d datasets (`SDALLE`, `CWRU`, full `RAG` pack) are hosted in our **Team Google Drive Hub** (`https://drive.google.com/drive/folders/18kMMJZlf7ypxeON5rBiChyk6j4RYupH5`) — see [data/raw/DATASET_ACCESS_GUIDE.md](../data/raw/DATASET_ACCESS_GUIDE.md) for 1-command unpack instructions.
