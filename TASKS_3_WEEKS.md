# Cosmos Bionics Digital Twin — Finalized 3-Week Execution Plan (v2)

## 1. Verified Repository Baseline (On-Disk Audit)

All data assets in `/home/mohamed-yasser/workspace/projects/exo-digital-twin` are **verified on disk**:
- **`data/exo_digital_twin.db` (9 tables):** `60` patient profiles, `500` rehab sessions, `90` clinical assessments, `40` real Zenodo foot-IMU & PhysioNet plantar-pressure gait records, `2,400` 50 Hz exoskeleton telemetry rows, `461` maintenance events, and `4,456` 2016–2026 Q1/Q2 papers.
- **`papers/` & `knowledge/`:** `614` open-access full-text XMLs, `evidence_table.csv` (`624` high-evidence rows), `clinical_assessments_manual.json` (10 outcome scales + MCIDs/MDCs), and `safety_contraindications.json` (5 contraindications + 5 automated warning flags).
- **`data/patients/` & `data/raw/`:** `30` isolated longitudinal patient directories (`SIM_P001..SIM_P030`, 16 sessions each), `150` Zenodo stroke IMU files, `43` PhysioNet gait files, and `161` CWRU bearing `.mat` files (teammates cloning from Git pull CWRU via the 1-line command in `README.md`).

---

## 2. Hybrid 6-Member Module Ownership & Week-1 Minimum Deliverables

- **Balanced Ownership + Flexible Assist:** Each member is the primary owner of **1 module (6 tasks total: 2 tasks/week)**. Members pull cross-module tasks **only after** their own **Week-1 Minimum Deliverable** is working and tested.
- **North-Star Integration Gate (Mid-Week 2):** Before polishing secondary views, **one complete patient journey** must run end-to-end (`Session data -> Gait analysis -> Bayesian 80% forecast -> Cited FITT recommendation -> Human+Exo 3D replay -> Clinician sign-off & report`).

| Member & Role | Primary Tasks (6 Each: 2/wk) | Week-1 Minimum Deliverable (Mandatory Gate) | Key Scope & Scientific Guardrail |
|---|---|---|---|
| **M, P, F (Combined — Track 1) — Clinical Rules & RAG Lead** | `W1-05, W1-08, W2-03, W2-04, W3-06, W3-08` | Retrieve a relevant Q1/Q2 paper passage with a traceable DOI citation (offline-capable). | Strict Q1/Q2 grounding; zero fabricated citations or autonomous clinical orders. |
| **Salma (Member 2) — Patient AI, Priors & Forecasting Lead** | `W1-03, W1-06, W2-01, W2-02, W3-03, W3-05` | Produce a stratified baseline forecast with an 80% uncertainty interval for 10MWT/6MWT/BBS. | Never pool Stroke & SCI; fixed guideline FITT catalog (no LLM-invented plans); show data-sufficiency badge. |
| **Omar (Member 3) — 3D Human+Exo Twin & Gait Processing Lead** | `W1-07, W1-09, W2-07, W2-08, W3-01, W3-07` | Process 1 sample session (cadence/stance/symmetry/fatigue) AND render a procedural Three.js human+exo skeleton with joint sliders. | Strict scope boundary: procedural Three.js cylinders/joints only — no Blender, CAD meshing, or collision physics. |
| **Hany (Member 4) — Clinician Dashboard UI & Clinical Reports Lead** | `W1-11, W1-12, W2-09, W2-11, W3-02, W3-11` | Audit dataset suitability across all 60 patients AND render 1 patient session in the Streamlit shell using frozen JSON contracts. | Display provenance (measured/calculated/simulated) and data-sufficiency badges on every clinical view. |
| **M, P, F (Combined — Track 5) — Predictive Maintenance & Offline Ops Lead** | `W1-04, W1-10, W2-10, W2-12, W3-09, W3-10` | Load CWRU bearing .mat files, extract vibration features, and run a baseline fault classification. | Frame CWRU as a transferable bearing benchmark (not Cosmos validation); keep 65 C / current in config as simulated demo thresholds. |
| **M, P, F (Combined — Track 6) — Backend API, Contracts, Security & Integration Lead** | `W1-01, W1-02, W2-05, W2-06, W3-04, W3-12` | Freeze all JSON API schemas/units by Day 3, enforce patient-isolated DB access, and serve 1 live patient endpoint + smoke test. | Contracts before features; lead the Mid-Week-2 End-to-End 1-Patient Integration milestone. |

## 3. Non-Negotiable Scientific & Engineering Safeguards

1. **Data Availability != Data Suitability (`W1-11`):** Verify completeness and repeated-measure suitability first; only multi-session trajectories enter longitudinal forecast calibration, while 1–2 visit Zenodo/PhysioNet records validate real-sensor gait processing.
2. **Stratified Priors & Fixed FITT Catalog (`W1-03`, `W2-02`):** Never pool Stroke and SCI or mix outcome scales; preserve primary-RCT sample sizes/SDs; rank only pre-validated guideline FITT options (never LLM-invented plans); show a **data-sufficiency indicator** on every forecast.
3. **Benchmarks & Demo Thresholds != OEM Validation (`W1-04`, `W1-10`, `W3-09`):** Label CWRU results as a *transferable bearing benchmark* and keep `65 C` / peak current in `config/device_limits.yaml` as *simulated demo thresholds* until Cosmos Bionics supplies OEM limits.
4. **Engineering Evaluation Artifacts (`docs/evaluation_metrics.md`):** Store empirical 80% interval calibration plots, stratified MAE by condition/outcome, RAG citation audit, zero-leakage patient-isolation test results, CWRU benchmark metrics, and explicit limitations for technical defense.

---

## Week 1 — Contracts, Data Suitability, Core Engines & Minimum Deliverables

> **Target: 35% completion. Freeze shared JSON schemas and units by Day 3, verify dataset suitability, and have EVERY module owner pass their standalone Week-1 Minimum Deliverable gate (2 tasks per member = 12 tasks).**

| ID | Owner | Effort | Task | Depends On | Deliverable |
|---|---|---|---|---|---|
| **W1-01** | M, P, F (M6) — Backend & Integration | 1.5 days | Project Skeleton, Frozen JSON Contracts & Smoke Integration Test | `None (Deliver schemas Day 3)` | src/ package layout, requirements.txt, src/contracts/schemas.py, tests/test_smoke.py |
| **W1-02** | M, P, F (M6) — Backend & Integration | 1.5 days | Patient-Isolated DB Layer & First Live Patient API Endpoint | `W1-01` | src/db.py + live GET/POST /patients/{id}/sessions endpoint (W1 Min Deliverable) |
| **W1-03** | Salma (M2) — Forecasting & Priors | 2 days | Curate Stratified, Non-Pooled Numeric Priors from Q1/Q2 Studies | `None` | knowledge/priors_clean.json keyed by (condition, stage, outcome, dosage_tier) |
| **W1-04** | M, P, F (M5) — Maintenance & Offline | 1.5 days | Configurable Device Limits & 50 Hz Telemetry for 4 Demo Cases | `None` | config/device_limits.yaml + 4-case 50 Hz waveforms in exoskeleton_telemetry |
| **W1-05** | M, P, F (M1) — Clinical Rules & RAG | 1.5 days | Clinical Contraindication & Configurable Safety-Flag Engine | `None` | src/clinical/safety_rules.py + unit tests for all 5 CONTRA & 5 FLAG rules |
| **W1-06** | Salma (M2) — Forecasting & Priors | 1.5 days | MCID Evaluator & Baseline Prior-Interval Forecast Prototype | `W1-03` | src/clinical/mcid.py + baseline 80% interval generator (W1 Min Deliverable) |
| **W1-07** | Omar (M3) — 3D Twin & Gait | 2 days | Focused 50 Hz Gait-Cycle & Fatigue Signal Processor | `None` | src/gait/telemetry_features.py processing 1 session end-to-end (W1 Min Deliverable) |
| **W1-08** | M, P, F (M1) — Clinical Rules & RAG | 2 days | Q1/Q2 XML/Abstract Chunker & Offline Citation Retriever | `None` | src/rag/chunk_papers.py + src/rag/retriever.py (W1 Min Deliverable) |
| **W1-09** | Omar (M3) — 3D Twin & Gait | 1.5 days | Procedural Three.js Human Skeleton + Exoskeleton Rig | `None` | src/ui/components/exo_replay_3d.html with interactive angle sliders (W1 Min Deliverable) |
| **W1-10** | M, P, F (M5) — Maintenance & Offline | 2 days | CWRU Bearing Vibration Feature Extractor & Fault Classifier | `None` | src/maintenance/bearing_classifier.py + saved model (W1 Min Deliverable) |
| **W1-11** | Hany (M4) — Dashboard & Reports | 1.5 days | Dataset Suitability Audit & 4 Showcase Demo Case Specs | `None` | scripts/audit_data_suitability.py + docs/demo_cases.md |
| **W1-12** | Hany (M4) — Dashboard & Reports | 1.5 days | Streamlit Clinician UI Shell Wired to Frozen API Contract | `W1-01, W1-02` | src/ui/app.py rendering 1 patient session + provenance badges (W1 Min Deliverable) |

### Week 1 — Detailed Task Explanations

#### W1-01 [M, P, F (M6) — Backend & Integration]: Project Skeleton, Frozen JSON Contracts & Smoke Integration Test (1.5 days)
- **Depends on:** `None (Deliver schemas Day 3)`
- **Inputs:** `Existing repo root, .venv, schema/schema.sql`
- **Deliverable (Done When):** src/ package layout, requirements.txt, src/contracts/schemas.py, tests/test_smoke.py
- **Brief Explanation:** Set up src/ modules and pin dependencies, then DELIVER CONTRACTS BEFORE FEATURES: define frozen Pydantic/JSON schemas, physical units (m/s, deg, Nm, C), ISO timestamps, provenance enums, and missing-data rules for patient, session, gait, forecast, maintenance alert, and evidence payloads, plus 1 sample JSON each and a minimal pytest.

#### W1-02 [M, P, F (M6) — Backend & Integration]: Patient-Isolated DB Layer & First Live Patient API Endpoint (1.5 days)
- **Depends on:** `W1-01`
- **Inputs:** `data/exo_digital_twin.db, schema/schema.sql, data/patients/<patient_id>/`
- **Deliverable (Done When):** src/db.py + live GET/POST /patients/{id}/sessions endpoint (W1 Min Deliverable)
- **Brief Explanation:** Wrap exo_digital_twin.db so every patient query requires a single explicit patient_id and blocks cross-patient SQL joins. Expose one working FastAPI endpoint that stores and retrieves a patient session matching src/contracts/schemas.py so UI and AI owners can test real HTTP calls in Week 1.

#### W1-03 [Salma (M2) — Forecasting & Priors]: Curate Stratified, Non-Pooled Numeric Priors from Q1/Q2 Studies (2 days)
- **Depends on:** `None`
- **Inputs:** `knowledge/evidence_table.csv (624 rows), papers/fulltext/ (614 OA XMLs)`
- **Deliverable (Done When):** knowledge/priors_clean.json keyed by (condition, stage, outcome, dosage_tier)
- **Brief Explanation:** Extract verified baseline-to-post gains (mean, SD, sample size n, study DOI) for 10MWT, 6MWT, and BBS ONLY. Keep Stroke and SCI strictly separated, never mix outcome scales, stratify by dosage/chronicity, and avoid double-counting primary RCTs inside meta-analyses so priors are scientifically defensible.

#### W1-04 [M, P, F (M5) — Maintenance & Offline]: Configurable Device Limits & 50 Hz Telemetry for 4 Demo Cases (1.5 days)
- **Depends on:** `None`
- **Inputs:** `scripts/generate_simulated_data.py, data/simulated/cosmos_telemetry.csv`
- **Deliverable (Done When):** config/device_limits.yaml + 4-case 50 Hz waveforms in exoskeleton_telemetry
- **Brief Explanation:** Put motor temperature (65 C) and current limits into config/device_limits.yaml explicitly flagged as 'simulated_demo_threshold' (replaceable by Cosmos OEM specs). Extend 50 Hz bilateral hip/knee angle, torque, current, temp, and foot-pressure streams across 4 showcase sessions (normal, >15% asymmetry, fatigue, thermal spike).

#### W1-05 [M, P, F (M1) — Clinical Rules & RAG]: Clinical Contraindication & Configurable Safety-Flag Engine (1.5 days)
- **Depends on:** `None`
- **Inputs:** `knowledge/safety_contraindications.json, config/device_limits.yaml`
- **Deliverable (Done When):** src/clinical/safety_rules.py + unit tests for all 5 CONTRA & 5 FLAG rules
- **Brief Explanation:** Implement deterministic checks for CONTRA_01..05 (blocking exo plans when unsafe) and FLAG_SPASTICITY, FLAG_ASYMMETRY, FLAG_FATIGUE, FLAG_PLATEAU, and FLAG_ACTUATOR_THERMAL_CURRENT (reading thresholds from config/device_limits.yaml and labeling whether an alert uses a clinical rule vs. simulated hardware limit).

#### W1-06 [Salma (M2) — Forecasting & Priors]: MCID Evaluator & Baseline Prior-Interval Forecast Prototype (1.5 days)
- **Depends on:** `W1-03`
- **Inputs:** `knowledge/clinical_assessments_manual.json, knowledge/priors_clean.json`
- **Deliverable (Done When):** src/clinical/mcid.py + baseline 80% interval generator (W1 Min Deliverable)
- **Brief Explanation:** Score patient baseline-to-current deltas against published MCID/MDC cutoffs and ambulation tiers (10MWT, 6MWT, BBS, FMA-LE, LEMS, TUG, MAS), and implement the Week-1 standalone baseline forecaster that outputs an initial literature-backed 80% uncertainty interval for a patient profile.

#### W1-07 [Omar (M3) — 3D Twin & Gait]: Focused 50 Hz Gait-Cycle & Fatigue Signal Processor (2 days)
- **Depends on:** `None`
- **Inputs:** `exoskeleton_telemetry & gait_measurements (1 real Zenodo + 1 simulated session)`
- **Deliverable (Done When):** src/gait/telemetry_features.py processing 1 session end-to-end (W1 Min Deliverable)
- **Brief Explanation:** Keep signal-processing scope tight and reliable: segment steps from 50 Hz hip/knee angles or foot pressure and output 4 core metrics—cadence, stance/swing proportions, left-right symmetry index, and early-vs-late session cadence/speed fatigue trend—preserving measured vs. simulated provenance.

#### W1-08 [M, P, F (M1) — Clinical Rules & RAG]: Q1/Q2 XML/Abstract Chunker & Offline Citation Retriever (2 days)
- **Depends on:** `None`
- **Inputs:** `papers/fulltext/ (614 XMLs), research_documents (4,456 Q1/Q2 papers)`
- **Deliverable (Done When):** src/rag/chunk_papers.py + src/rag/retriever.py (W1 Min Deliverable)
- **Brief Explanation:** Chunk the 614 JATS full-text XMLs (by section) and 4,456 Q1/Q2 abstracts with DOI, quartile, condition, and evidence_level metadata, and build a fast offline-capable BM25/TF-IDF index so Week 1 ends with a working query->cited-passage retriever.

#### W1-09 [Omar (M3) — 3D Twin & Gait]: Procedural Three.js Human Skeleton + Exoskeleton Rig (1.5 days)
- **Depends on:** `None`
- **Inputs:** `Bilateral hip & knee kinematic link dimensions (no Blender / CAD meshes)`
- **Deliverable (Done When):** src/ui/components/exo_replay_3d.html with interactive angle sliders (W1 Min Deliverable)
- **Brief Explanation:** Build a lightweight, self-contained Three.js scene showing BOTH an inner human lower-limb skeleton (pelvis, thighs, shanks, feet) and surrounding exoskeleton links, cuffs, and hip/knee actuator hubs using procedural geometry, driven by controllable hip/knee joint angles.

#### W1-10 [M, P, F (M5) — Maintenance & Offline]: CWRU Bearing Vibration Feature Extractor & Fault Classifier (2 days)
- **Depends on:** `None`
- **Inputs:** `maintenance_events table, data/raw/maint_bearing/cwru_dataset/ (161 .mat files)`
- **Deliverable (Done When):** src/maintenance/bearing_classifier.py + saved model (W1 Min Deliverable)
- **Brief Explanation:** Load CWRU .mat recordings, extract RMS, kurtosis, crest factor, and FFT spectral band features, and train a Random Forest classifying Normal vs. Inner Race, Outer Race, and Ball faults. Tag outputs explicitly as 'CWRU transferable bearing benchmark'.

#### W1-11 [Hany (M4) — Dashboard & Reports]: Dataset Suitability Audit & 4 Showcase Demo Case Specs (1.5 days)
- **Depends on:** `None`
- **Inputs:** `exo_digital_twin.db (60 patients, 500 sessions: simulated, Zenodo IMU, PhysioNet)`
- **Deliverable (Done When):** scripts/audit_data_suitability.py + docs/demo_cases.md
- **Brief Explanation:** Verify completeness, condition labels, outcome definitions, and repeated-measure suitability across all 60 patients (flagging which cohorts support longitudinal forecasting vs. single/two-visit real IMU gait validation). Lock the 4 showcase demo patients (Stroke steady, Stroke identical-baseline plateau, SCI spastic/asymmetric, Real Zenodo measured-IMU stroke).

#### W1-12 [Hany (M4) — Dashboard & Reports]: Streamlit Clinician UI Shell Wired to Frozen API Contract (1.5 days)
- **Depends on:** `W1-01, W1-02`
- **Inputs:** `src/contracts/schemas.py + F's live Week-1 patient endpoint`
- **Deliverable (Done When):** src/ui/app.py rendering 1 patient session + provenance badges (W1 Min Deliverable)
- **Brief Explanation:** Create the 4-tab Streamlit application layout with patient/session selectors, standardized provenance pills (Measured / Calculated / Simulated / Literature Prior), and data-sufficiency badge placeholders, fetching 1 real patient session through F's Week-1 API.

---

## Week 2 — Intelligence Modules & Mid-Week End-to-End Patient Journey

> **Target: 75% completion. North-Star Gate by Mid-Week 2: run ONE patient end-to-end (session data -> gait analysis -> Bayesian 80% forecast -> cited FITT recommendation -> synchronized human+exo 3D replay -> clinician sign-off) before polishing all 4 tabs.**

| ID | Owner | Effort | Task | Depends On | Deliverable |
|---|---|---|---|---|---|
| **W2-01** | Salma (M2) — Forecasting & Priors | 2 days | Per-Patient Bayesian Trajectory Forecaster & Data-Sufficiency Badge | `W1-02, W1-03, W1-06` | src/ai/forecaster.py writing 80% CI & data_quality_tier to model_predictions |
| **W2-02** | Salma (M2) — Forecasting & Priors | 1.5 days | Fixed-Catalog Evidence-Backed FITT Therapy Plan Ranker | `W1-05, W2-01` | src/ai/plan_ranker.py ranking safe candidate plans with transparent criteria |
| **W2-03** | M, P, F (M1) — Clinical Rules & RAG | 1.5 days | Evidence-Boosted Hybrid Retrieval & Gait Impairment Mapper | `W1-06, W1-07, W1-08` | src/clinical/diagnosis_support.py mapping gait anomalies to Q1 citations |
| **W2-04** | M, P, F (M1) — Clinical Rules & RAG | 2 days | Grounded Physiotherapy Literature Q&A Copilot (Offline Fallback) | `W1-08, W2-03` | src/rag/copilot.py with strict DOI grounding + local/cached offline mode |
| **W2-05** | M, P, F (M6) — Backend & Integration | 1.5 days | FastAPI Patient, Gait Telemetry & Safety-Flag Endpoints | `W1-02, W1-05, W1-06, W1-07` | src/api/routes_patients.py conforming strictly to frozen JSON schemas |
| **W2-06** | M, P, F (M6) — Backend & Integration | 2 days | FastAPI AI/Device Endpoints & Mid-Week-2 End-to-End Wire-Up | `W2-01, W2-02, W2-04, W2-05` | src/api/routes_ai.py + MID-WEEK-2 MILESTONE: 1 full patient journey live |
| **W2-07** | Omar (M3) — 3D Twin & Gait | 1.5 days | Synchronized 50 Hz Human-Exoskeleton Session Playback | `W1-04, W1-09` | Synchronized human + exo kinematic animation with Play/Pause & speed slider |
| **W2-08** | Omar (M3) — 3D Twin & Gait | 1 day | Color-Coded Asymmetry & Simulated Fault Highlighting on 3D Twin | `W2-07` | Dynamic amber asymmetry glow & red actuator alert markers on 3D joints |
| **W2-09** | Hany (M4) — Dashboard & Reports | 1.5 days | Dashboard Tabs 1 & 2 — Patient Monitor, MCIDs & 80% Forecast Chart | `W1-12, W2-05, W2-06` | src/ui/tab_monitor.py + src/ui/tab_forecast.py with data-sufficiency badges |
| **W2-10** | M, P, F (M5) — Maintenance & Offline | 1.5 days | Actuator Thermal & Current Degradation Health Scorer | `W1-04` | src/maintenance/actuator_health.py outputting 0–100% health & alerts |
| **W2-11** | Hany (M4) — Dashboard & Reports | 1.5 days | Dashboard Tab 3 — Evidence Copilot & Clinician Sign-Off Workflow | `W2-04, W2-06` | src/ui/tab_copilot.py with Q1/Q2 citations & Approve/Modify/Reject persistence |
| **W2-12** | M, P, F (M5) — Maintenance & Offline | 1.5 days | Dashboard Tab 4 — Device Health & Predictive Maintenance View | `W1-10, W2-10, W2-06` | src/ui/tab_maintenance.py with clear benchmark & demo-threshold disclaimers |

### Week 2 — Detailed Task Explanations

#### W2-01 [Salma (M2) — Forecasting & Priors]: Per-Patient Bayesian Trajectory Forecaster & Data-Sufficiency Badge (2 days)
- **Depends on:** `W1-02, W1-03, W1-06`
- **Inputs:** `priors_clean.json + ONLY single patient's sessions.csv & assessments.csv`
- **Deliverable (Done When):** src/ai/forecaster.py writing 80% CI & data_quality_tier to model_predictions
- **Brief Explanation:** Update the stratified literature prior sequentially using ONLY the target patient's own observations for 10MWT, 6MWT, and BBS. Output 4–8 week mean + 80% credible bounds plus an explicit data-sufficiency indicator (e.g., '<=2 sessions: Prior-dominated / Low personal data' vs. '>=6 sessions: Patient-calibrated').

#### W2-02 [Salma (M2) — Forecasting & Priors]: Fixed-Catalog Evidence-Backed FITT Therapy Plan Ranker (1.5 days)
- **Depends on:** `W1-05, W2-01`
- **Inputs:** `Curated catalog of 6 guideline FITT interventions, safety_rules.py, forecaster.py`
- **Deliverable (Done When):** src/ai/plan_ranker.py ranking safe candidate plans with transparent criteria
- **Brief Explanation:** Define 5–6 clinician-verifiable FITT intervention templates from Q1 guidelines (e.g., Hornby 2020 high-intensity stepping, shorter bouts/rest splits for fatigue, exo + balance training, cadence/assist taper). Filter via safety constraints and rank using evidence-supported outcome estimates—never letting an LLM invent treatments.

#### W2-03 [M, P, F (M1) — Clinical Rules & RAG]: Evidence-Boosted Hybrid Retrieval & Gait Impairment Mapper (1.5 days)
- **Depends on:** `W1-06, W1-07, W1-08`
- **Inputs:** `retriever.py, telemetry_features.py, clinical_assessments`
- **Deliverable (Done When):** src/clinical/diagnosis_support.py mapping gait anomalies to Q1 citations
- **Brief Explanation:** Add guideline/meta-analysis ranking boosts and condition filters to retriever.py, and map measured gait anomalies (low knee ROM, >15% stance asymmetry, MAS >= 2, slow TUG) to structured decision-support impairment observations (stiff-knee, circumduction, stance instability) with traceable Q1 DOIs.

#### W2-04 [M, P, F (M1) — Clinical Rules & RAG]: Grounded Physiotherapy Literature Q&A Copilot (Offline Fallback) (2 days)
- **Depends on:** `W1-08, W2-03`
- **Inputs:** `retriever.py, diagnosis_support.py, patient context summary`
- **Deliverable (Done When):** src/rag/copilot.py with strict DOI grounding + local/cached offline mode
- **Brief Explanation:** Connect retrieved Q1/Q2 passages to an LLM (local Ollama or API with pre-cached/deterministic template fallback when offline). Enforce strict citation grounding against research_documents, display journal quartile & evidence level, and refuse autonomous diagnosis or unverified advice.

#### W2-05 [M, P, F (M6) — Backend & Integration]: FastAPI Patient, Gait Telemetry & Safety-Flag Endpoints (1.5 days)
- **Depends on:** `W1-02, W1-05, W1-06, W1-07`
- **Inputs:** `db.py, safety_rules.py, mcid.py, telemetry_features.py`
- **Deliverable (Done When):** src/api/routes_patients.py conforming strictly to frozen JSON schemas
- **Brief Explanation:** Implement GET /patients, GET /patients/{id}/overview, GET /patients/{id}/sessions/{sid}/telemetry, and GET /patients/{id}/flags, ensuring every metric carries its provenance tag (measured, calculated, simulated, published_aggregate).

#### W2-06 [M, P, F (M6) — Backend & Integration]: FastAPI AI/Device Endpoints & Mid-Week-2 End-to-End Wire-Up (2 days)
- **Depends on:** `W2-01, W2-02, W2-04, W2-05`
- **Inputs:** `forecaster.py, plan_ranker.py, copilot.py, maintenance modules`
- **Deliverable (Done When):** src/api/routes_ai.py + MID-WEEK-2 MILESTONE: 1 full patient journey live
- **Brief Explanation:** Expose /forecast, /plan-options, /copilot-ask, /device/{id}/health, and POST /review (saving clinician Approve/Modify/Reject to doctor_reports). Drive the team's primary Mid-Week-2 gate: verify 1 complete patient journey runs end-to-end across all modules.

#### W2-07 [Omar (M3) — 3D Twin & Gait]: Synchronized 50 Hz Human-Exoskeleton Session Playback (1.5 days)
- **Depends on:** `W1-04, W1-09`
- **Inputs:** `exo_replay_3d.html + 50 Hz hip/knee JSON from /sessions/{sid}/telemetry`
- **Deliverable (Done When):** Synchronized human + exo kinematic animation with Play/Pause & speed slider
- **Brief Explanation:** Connect the procedural human lower-limb skeleton and exoskeleton rig to 50 Hz session telemetry streams so both human legs and exo joints move in lockstep, with Play/Pause, timeline scrubber, 0.25x–1x speed toggle, and live angle readouts.

#### W2-08 [Omar (M3) — 3D Twin & Gait]: Color-Coded Asymmetry & Simulated Fault Highlighting on 3D Twin (1 day)
- **Depends on:** `W2-07`
- **Inputs:** `Synchronized 3D viewer + gait symmetry & device threshold flags`
- **Deliverable (Done When):** Dynamic amber asymmetry glow & red actuator alert markers on 3D joints
- **Brief Explanation:** Highlight affected human/exo joints in amber during >15% left-right stance or ROM asymmetry and pulse the actuator hub red when simulated thermal/current thresholds trigger, synchronized with the playback timeline.

#### W2-09 [Hany (M4) — Dashboard & Reports]: Dashboard Tabs 1 & 2 — Patient Monitor, MCIDs & 80% Forecast Chart (1.5 days)
- **Depends on:** `W1-12, W2-05, W2-06`
- **Inputs:** `Live patient monitoring, MCID, forecast, and plan-comparison API payloads`
- **Deliverable (Done When):** src/ui/tab_monitor.py + src/ui/tab_forecast.py with data-sufficiency badges
- **Brief Explanation:** Build Tab 1 (safety banners, speed/cadence/symmetry trends, MCID progress bars, provenance pills) and Tab 2 (Plotly fan chart comparing Current Plan vs. Candidate Plan B 80% credible bands, MCID target line, plateau marker, and data-sufficiency badge).

#### W2-10 [M, P, F (M5) — Maintenance & Offline]: Actuator Thermal & Current Degradation Health Scorer (1.5 days)
- **Depends on:** `W1-04`
- **Inputs:** `data/simulated/actuator_degradation.csv, config/device_limits.yaml`
- **Deliverable (Done When):** src/maintenance/actuator_health.py outputting 0–100% health & alerts
- **Brief Explanation:** Score actuator wear and overheating trends from operating hours, motor temperature, current draw, and vibration RMS against config/device_limits.yaml, clearly labeling simulated degradation thresholds vs. manufacturer-verified limits.

#### W2-11 [Hany (M4) — Dashboard & Reports]: Dashboard Tab 3 — Evidence Copilot & Clinician Sign-Off Workflow (1.5 days)
- **Depends on:** `W2-04, W2-06`
- **Inputs:** `plan_ranker, diagnosis_support, copilot-ask, and POST /review endpoints`
- **Deliverable (Done When):** src/ui/tab_copilot.py with Q1/Q2 citations & Approve/Modify/Reject persistence
- **Brief Explanation:** Render gait decision-support observations, ranked FITT candidate cards with clickable Q1/Q2 citations, the literature Q&A prompt box, and clinician Approve / Modify / Reject controls with notes persisted to doctor_reports.

#### W2-12 [M, P, F (M5) — Maintenance & Offline]: Dashboard Tab 4 — Device Health & Predictive Maintenance View (1.5 days)
- **Depends on:** `W1-10, W2-10, W2-06`
- **Inputs:** `bearing_classifier.py, actuator_health.py, GET /device/{id}/health`
- **Deliverable (Done When):** src/ui/tab_maintenance.py with clear benchmark & demo-threshold disclaimers
- **Brief Explanation:** Display joint actuator health scores (0–100%), thermal/current time series, bearing FFT spectrum and fault class (explicitly badged as CWRU Transferable Bearing Benchmark), and recommended preventive inspection actions.

---

## Week 3 — Engineering Validation, Isolation Audit, Offline Mode & Final Demo

> **Target: 100% demo completion. Populate docs/evaluation_metrics.md (calibration, stratified MAE, citation audit, zero-leakage isolation, CWRU benchmark + limitations), harden 100% offline execution, export 1-page clinical PDFs, and record backup video.**

| ID | Owner | Effort | Task | Depends On | Deliverable |
|---|---|---|---|---|---|
| **W3-01** | Omar (M3) — 3D Twin & Gait | 1.5 days | Embed Synchronized Human+Exo 3D Replay Inside Dashboard Tab 1 | `W2-08, W2-09` | Embedded Streamlit 3D human+exo twin synced to patient & session dropdowns |
| **W3-02** | Hany (M4) — Dashboard & Reports | 1.5 days | 1-Page Clinical Session PDF Report Exporter | `W2-09, W2-11` | src/reports/pdf_export.py + 'Export 1-Page Clinical PDF' button |
| **W3-03** | Salma (M2) — Forecasting & Priors | 1 day | 'Identical Baseline, Divergent Response' Personalization Proof | `W1-11, W2-01, W2-02` | Side-by-side UI comparison view + automated personalization proof script |
| **W3-04** | M, P, F (M6) — Backend & Integration | 1.5 days | Automated Zero-Leakage Patient Isolation Security Audit | `W1-02, W2-01, W2-02` | tests/test_patient_isolation.py + isolation audit table in evaluation_metrics.md |
| **W3-05** | Salma (M2) — Forecasting & Priors | 2 days | Forecast Calibration & Stratified Error Engineering Benchmark | `W2-01` | scripts/evaluate_forecaster.py + calibration plot & MAE tables in evaluation_metrics.md |
| **W3-06** | M, P, F (M1) — Clinical Rules & RAG | 1.5 days | 20-Question RAG Citation Grounding & Zero-Hallucination Audit | `W2-04` | tests/test_rag_citations.py + citation audit section in evaluation_metrics.md |
| **W3-07** | Omar (M3) — 3D Twin & Gait | 1 day | Drop-In Real Cosmos Bionics CSV/JSON Session Log Importer | `W1-02, W1-07` | scripts/import_cosmos_log.py + 'Import Cosmos Log' UI uploader |
| **W3-08** | M, P, F (M1) — Clinical Rules & RAG | 1 day | 1-Page Regulatory, Safety, Provenance & Privacy Brief | `W1-05` | docs/regulatory_and_privacy.md |
| **W3-09** | M, P, F (M5) — Maintenance & Offline | 1.5 days | Maintenance Benchmark Report & 100% Offline Demo Launcher | `W1-10, W2-10, W3-01` | CWRU metrics in evaluation_metrics.md + offline ./run_demo.sh launcher |
| **W3-10** | M, P, F (M5) — Maintenance & Offline | 1.5 days | End-to-End Bug Bash, Provenance Check & UI Polish | `W3-01, W3-02, W3-03` | Zero-crash walkthrough & consistent provenance/unit/quality badges |
| **W3-11** | Hany (M4) — Dashboard & Reports | 1.5 days | Record 3-Minute Narrated Backup Demo Video | `W3-09, W3-10` | docs/demo_backup.mp4 demonstrating the complete end-to-end clinical journey |
| **W3-12** | M, P, F (M6) — Backend & Integration | 1.5 days | Final Pitch Deck, Evaluation Figures & Dr. Mina Q&A Defense Sheet | `W3-04, W3-05, W3-06, W3-08, W3-09` | Final presentation slides + 1-page technical Q&A sheet for all 6 members |

### Week 3 — Detailed Task Explanations

#### W3-01 [Omar (M3) — 3D Twin & Gait]: Embed Synchronized Human+Exo 3D Replay Inside Dashboard Tab 1 (1.5 days)
- **Depends on:** `W2-08, W2-09`
- **Inputs:** `exo_replay_3d.html, tab_monitor.py`
- **Deliverable (Done When):** Embedded Streamlit 3D human+exo twin synced to patient & session dropdowns
- **Brief Explanation:** Embed the Three.js human+exoskeleton viewer seamlessly in Tab 1 so selecting any showcase patient or session immediately loads the matching 50 Hz kinematics, gait metrics, provenance badge, and joint highlight states.

#### W3-02 [Hany (M4) — Dashboard & Reports]: 1-Page Clinical Session PDF Report Exporter (1.5 days)
- **Depends on:** `W2-09, W2-11`
- **Inputs:** `Session gait summary, MCIDs, 80% forecast + data quality, clinician sign-off`
- **Deliverable (Done When):** src/reports/pdf_export.py + 'Export 1-Page Clinical PDF' button
- **Brief Explanation:** Generate a clean 1-page ReportLab PDF summarizing patient profile, data provenance, session gait & asymmetry metrics, 80% forecast band with data-sufficiency note, the physiotherapist's approved/modified plan, cited Q1/Q2 DOIs, and CDS disclaimer.

#### W3-03 [Salma (M2) — Forecasting & Priors]: 'Identical Baseline, Divergent Response' Personalization Proof (1 day)
- **Depends on:** `W1-11, W2-01, W2-02`
- **Inputs:** `Showcase Cases A & B (identical initial profiles, divergent session histories)`
- **Deliverable (Done When):** Side-by-side UI comparison view + automated personalization proof script
- **Brief Explanation:** Demonstrate side-by-side how two patients with identical initial injury profiles begin with the same Q1 literature prior at Session 1, then diverge in 80% forecast trajectories and top-ranked FITT adjustments purely from their own subsequent sessions.

#### W3-04 [M, P, F (M6) — Backend & Integration]: Automated Zero-Leakage Patient Isolation Security Audit (1.5 days)
- **Depends on:** `W1-02, W2-01, W2-02`
- **Inputs:** `db.py, forecaster.py, plan_ranker.py across all 60 patient profiles`
- **Deliverable (Done When):** tests/test_patient_isolation.py + isolation audit table in evaluation_metrics.md
- **Brief Explanation:** Run an automated perturbation audit that modifies or wipes Patient A's records and asserts bitwise-identical (0.000000 delta) forecasts, plan rankings, and DB rows for all other patients—proving strict patient-level isolation.

#### W3-05 [Salma (M2) — Forecasting & Priors]: Forecast Calibration & Stratified Error Engineering Benchmark (2 days)
- **Depends on:** `W2-01`
- **Inputs:** `30 multi-session longitudinal patients (SIM_P001..SIM_P030 × 16 sessions)`
- **Deliverable (Done When):** scripts/evaluate_forecaster.py + calibration plot & MAE tables in evaluation_metrics.md
- **Brief Explanation:** Run leave-future-out validation (fit on 1..k, predict k+1..16 per patient). Save an empirical 80% interval calibration plot, coverage %, and MAE stratified separately by Stroke vs. SCI and by outcome (10MWT, 6MWT, BBS) plus explicit model limitations into docs/evaluation_metrics.md.

#### W3-06 [M, P, F (M1) — Clinical Rules & RAG]: 20-Question RAG Citation Grounding & Zero-Hallucination Audit (1.5 days)
- **Depends on:** `W2-04`
- **Inputs:** `20 Stroke & SCI clinical test questions, research_documents table`
- **Deliverable (Done When):** tests/test_rag_citations.py + citation audit section in evaluation_metrics.md
- **Brief Explanation:** Verify automatically across 20 clinical prompts that 100% of cited DOIs exist in research_documents, match Q1/Q2 or guideline sources, accurately reflect passage content, and never issue autonomous diagnoses.

#### W3-07 [Omar (M3) — 3D Twin & Gait]: Drop-In Real Cosmos Bionics CSV/JSON Session Log Importer (1 day)
- **Depends on:** `W1-02, W1-07`
- **Inputs:** `Configurable column-mapping YAML + file upload handler`
- **Deliverable (Done When):** scripts/import_cosmos_log.py + 'Import Cosmos Log' UI uploader
- **Brief Explanation:** Allow importing an external Cosmos exoskeleton CSV/JSON log via column-mapping config so if Dr. Mina provides an anonymised device recording, it loads as provenance='measured' and animates the human+exo twin immediately.

#### W3-08 [M, P, F (M1) — Clinical Rules & RAG]: 1-Page Regulatory, Safety, Provenance & Privacy Brief (1 day)
- **Depends on:** `W1-05`
- **Inputs:** `Cosmos ISO 13485 context, safety_contraindications.json, device_limits.yaml`
- **Deliverable (Done When):** docs/regulatory_and_privacy.md
- **Brief Explanation:** Document how the prototype aligns with Cosmos Bionics' ISO 13485 quality framework: IEC 62304 CDS positioning, ISO 14971 top 5 hazards, Egypt Data Protection Law 151/2020 isolation, and transparent separation of measured data, simulated demo thresholds, and CWRU benchmarks.

#### W3-09 [M, P, F (M5) — Maintenance & Offline]: Maintenance Benchmark Report & 100% Offline Demo Launcher (1.5 days)
- **Depends on:** `W1-10, W2-10, W3-01`
- **Inputs:** `bearing_classifier.py, full FastAPI + Streamlit + local Three.js/Plotly assets`
- **Deliverable (Done When):** CWRU metrics in evaluation_metrics.md + offline ./run_demo.sh launcher
- **Brief Explanation:** Record CWRU bearing classification accuracy/confusion matrix (explicitly labeled as benchmark results + transfer limitations) in docs/evaluation_metrics.md, and bundle all JS assets, indexes, and cached responses so ./run_demo.sh runs with Wi-Fi off.

#### W3-10 [M, P, F (M5) — Maintenance & Offline]: End-to-End Bug Bash, Provenance Check & UI Polish (1.5 days)
- **Depends on:** `W3-01, W3-02, W3-03`
- **Inputs:** `All 4 showcase cases (A, B, C, D) across all 4 dashboard tabs`
- **Deliverable (Done When):** Zero-crash walkthrough & consistent provenance/unit/quality badges
- **Brief Explanation:** Co-lead full team integration testing across all 4 showcase cases: verify every chart, 3D replay, PDF export, provenance pill, data-sufficiency indicator, and offline fallback runs smoothly with sub-second responsiveness.

#### W3-11 [Hany (M4) — Dashboard & Reports]: Record 3-Minute Narrated Backup Demo Video (1.5 days)
- **Depends on:** `W3-09, W3-10`
- **Inputs:** `Offline-hardened demo + 4 documented showcase cases`
- **Deliverable (Done When):** docs/demo_backup.mp4 demonstrating the complete end-to-end clinical journey
- **Brief Explanation:** Screen-record a crisp 3-minute walkthrough covering: Stroke Case A monitoring & human+exo 3D replay -> 80% forecast & cited FITT approval -> Case B identical-baseline divergence proof -> Case D real measured Zenodo IMU gait -> device health tab -> 1-page PDF report.

#### W3-12 [M, P, F (M6) — Backend & Integration]: Final Pitch Deck, Evaluation Figures & Dr. Mina Q&A Defense Sheet (1.5 days)
- **Depends on:** `W3-04, W3-05, W3-06, W3-08, W3-09`
- **Inputs:** `docs/evaluation_metrics.md figures, regulatory brief, live demo`
- **Deliverable (Done When):** Final presentation slides + 1-page technical Q&A sheet for all 6 members
- **Brief Explanation:** Assemble the final slides featuring selected calibration, isolation-proof, citation-audit, and CWRU-benchmark figures from docs/evaluation_metrics.md, explicit scientific limitations, and a concise Q&A defense sheet for Dr. Mina's review.
