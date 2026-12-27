# Agent Context & Full Project Handoff (`AGENT_CONTEXT.md`)

> **Purpose:** This document captures the **complete architectural history, CEO decisions, dataset inventory, completed code APIs, data quirks, and step-by-step member tasks** for the **Cosmos Bionics Exoskeleton Digital Twin & Physiotherapy AI Copilot**.  
> Giving this single file to Antigravity (or any coding agent) on any teammate's local PC gives that agent the exact same project memory as the lead session.

---

## Quick-Start Prompt for Teammates Using Antigravity

Copy and paste this into your first Antigravity message after cloning the repo:

```text
Read @docs/AGENT_CONTEXT.md and @README.md in full before doing anything.
I am working on [Member 2 - Salma / Member 3 - Omar / Member 4 - Hany / Track 1 / Track 5 / Track 6].
Follow every architectural rule, file path, and data-isolation guardrail in docs/AGENT_CONTEXT.md, check what is already built in src/ and tests/, and guide/build my next task step by step.
```

---

## 1. Project Context & Non-Negotiable Rules (From CEO Dr. Mina Ashraf Sadek)

We are building a **3-week functional prototype** of a lower-limb exoskeleton Digital Twin and Physiotherapy AI Copilot for **Cosmos Bionics** (CEO: **Dr. Mina Ashraf Sadek**).

After our design review with Dr. Mina, the following **6 hard rules** govern every line of code in this repository:

1. **Clinical Decision-Support Copilot Only (Never Autonomous):**
   - The system monitors 50 Hz gait & hardware telemetry, flags safety contraindications, retrieves peer-reviewed Q1/Q2 clinical evidence, ranks safe therapy options, and forecasts expected recovery ranges.
   - It **never** diagnoses autonomously or executes treatment changes on the exoskeleton. Every recommendation carries `requires_clinician_signoff = True` and must go through the licensed physiotherapist's **`Approve / Modify / Reject`** workflow in the UI (`doctor_reports` table).
2. **Strict Per-Patient Isolation (`0.000%` Cross-Patient Learning or Pooling):**
   - Dr. Mina explicitly rejected cross-patient collaborative filtering ("Patient B progressed like X, so Patient A will too") and black-box human recovery point predictions.
   - **Rule:** Two patients with the exact same SCI level and baseline scores **must never** share session weights or force the same treatment plan. Forecasts start strictly from **stratified published Q1/Q2 & RCT literature priors** (`sci_exostim_priors_by_arm.json` + `sci_evidence_table.csv`) and update using **only that single patient's own longitudinal sessions** (`data/patients/<patient_id>/` and `WHERE patient_id = ?`).
3. **80% Credible Uncertainty Ranges + MCID (Never Point Predictions):**
   - Because human neuromuscular recovery is noisy, `AI 2` must output **80% credible intervals** (`[ci_lower_80, predicted_mean, ci_upper_80]`) alongside published **MCID** (Minimal Clinically Important Difference) thresholds (`10MWT`, `6MWT`, `LEMS`, `WISCI-II`, `SCIM-III`) — never bare single-number forecasts.
4. **Phase 1 = Spinal Cord Injury (SCI-First); Stroke Preserved Untouched for Phase 2:**
   - Active Phase-1 runtime uses **only Spinal Cord Injury (SCI)** patients and SCI/general-exoskeleton Q1/Q2 literature (`data/processed/sci_active/` and SQLite views `v_sci_patients`, `v_sci_assessments`, `v_sci_sessions`, `v_sci_research`).
   - All **Stroke** datasets remain **100% intact** in `data/exo_digital_twin.db`, `data/patients/SIM_P001..P015/`, `data/raw/`, and `papers/` for Phase 2. **Do not delete Stroke files, and do not pool Stroke rows into Phase-1 SCI models.**
5. **Explicit Data Provenance & Biomechanical Honesty:**
   - Every database row and UI card must display its provenance: `measured`, `calculated`, `simulated`, or `published_aggregate`.
   - Never conflate **`robot_joint_angle`** with **`anatomical_joint_angle`**, or **`measured_motor_torque`** with **`estimated_human_joint_torque`**.
   - Hardware limits in `config/device_limits.yaml` (`65 °C` motor temp, `12 A` current) are tagged `simulated_demo_threshold` until Cosmos Bionics provides OEM actuator datasheets.
   - The CWRU bearing model (`AI 3`) is presented strictly as a **transferable bearing vibration fault-detection benchmark**, never as OEM validation of Cosmos actuators.
6. **100% Offline Execution:**
   - The entire demo (`FastAPI` + `Streamlit` + `Three.js` 3D viewer + `BM25` RAG + local `Ollama qwen2.5:7b` with cached JSON fallback) must run cleanly with **Wi-Fi turned completely OFF** (zero CDN links; bundle `three.min.js` locally).

---

## 2. Why Classical ML / Bayesian / DSP Was Chosen Over Deep Learning (`AI 1` – `AI 5`)

With `27` real longitudinal SCI RCT patients (`EXOSTIM`), `15` synthetic longitudinal SCI patients, `161` CWRU bearing `.mat` files, and strict `N = 1` per-patient isolation, Deep Learning on tabular/trajectory data would severely overfit and violate Dr. Mina's isolation rule. We follow a 5-module hybrid architecture:

| Module | Owner | Algorithm / Stack | Inputs | Outputs | How We Verify It Works |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`AI 1` · Gait & 3D Twin** | **Omar** (`Member 3`) | 4th-order zero-phase Butterworth DSP (`scipy`) + **Unity 3D Human+Exo Twin** (`src/gait/unity_bridge.py`, with `Three.js` fallback) | 50 Hz joint angles, foot pressure, IMU / motor temp (`cosmos_telemetry.csv`, `physionet_gaitndd`, `SDALLE`) | Cadence, L/R stance %, Symmetry Index %, hip/knee ROM, peak angular velocity, fatigue drop %, `cosmos_unity_replay_v1` 50 Hz 3D replay frames | Cadence within `±5%` on ground truth; realistic `60–65%` stance phase; Unity 3D joints color-coded nominal/amber (`>15%` asym)/red (`>65 °C`) offline |
| **`AI 2` · Patient Forecaster & Plan Ranker** | **Salma** (`Member 2`) | Closed-form Normal-Normal Conjugate Bayesian Regression (`y(t) = y0 + β ln(1+t)`) + MCID + Safety-Filtered FITT Ranker | Stratified SCI priors (`sci_exostim_priors_by_arm.json`) + **1 patient's** own sessions (`v_sci_assessments`, `v_sci_sessions`) | `[ci_lower_80, mean, ci_upper_80]` at 4–8 weeks, confidence tier, plateau flag, MCID delta, ranked safe FITT plans | `70–90%` empirical 80%-interval coverage; identical-baseline SCI patients diverge after diverging sessions; `0.000%` cross-patient leakage |
| **`AI 3` · Predictive Maintenance** | **M + P + F** (`Track 5`) | `RandomForestClassifier` (time + FFT features on **file-split** CWRU) + `IsolationForest` + deterministic margin scorer | 161 CWRU `.mat` vibration files; 50 Hz motor temp, current, torque, wear (`actuator_degradation.csv`, `device_limits.yaml`) | Bearing fault class (`Normal`, `IR`, `OR`, `Ball`) + `0–100%` per-joint Health Score (`Healthy` / `Inspect` / `Critical`) | Held-out **file-split** Macro-F1 `>= 0.90` (zero window overlap); normal bouts score `85–100%`, thermal spike `<40%` |
| **`AI 4` · Safety Rules & Clinical RAG** | **M + P + F** (`Track 1`) | Deterministic Rule Engine (`safety_rules.py`) + Offline `rank-bm25` (`retriever.py`) over Q1/Q2 JATS XMLs & abstracts | Patient profile, vitals, MAS, gait flags, clinical query | Active `CONTRA_01..05` / `FLAG_*` alerts + top-5 verified 2016–2026 Q1/Q2 SCI passages with DB-verified DOIs | **`M1-1` & `M1-2` ALREADY BUILT (`20/20` pytest passing, `~82 ms` offline query, `0` Stroke-only leakage)** |
| **`AI 5` · Clinical Report Copilot** | **M + P + F** (`Track 1`) | Local `Qwen2.5-7B-Instruct` via Ollama (`temperature=0.1`) + deterministic DOI whitelist filter + offline cache | Validated outputs of `AI 1`–`AI 4` + clinician question | Grounded physiotherapy synthesis with clickable `[DOI]` citations (`requires_clinician_signoff = True`) | `100%` of cited DOIs exist in `exo_digital_twin.db` (`0` hallucinated citations); Recall@5 `>= 85%` on 20-question audit |

---

## 3. Everything Built & Completed So Far

### 3.1 Curated 2016–2026 Q1/Q2 Clinical Research Corpus (`papers/` & `knowledge/`)
- Scraped via Europe PMC + OpenAlex APIs and strictly filtered against official SCImago SJR rankings (`papers/sjr_latest.csv`, 32,527 journals):
  - **4,456 active 2016–2026 Q1 & Q2 papers** (`2,853 Q1` in `papers/q1_papers.csv`, `1,603 Q2` in `papers/q2_papers.csv`; all Q3/Q4/unranked papers dropped; pre-2016 papers archived separately in `papers/archive_2005_2015_q1q2.csv`).
  - **614 open-access JATS full-text XMLs** downloaded in `papers/fulltext/` (`612` map to active 2016–2026 Q1/Q2 records in `exo_digital_twin.db`).
- Structured clinical knowledge files in `knowledge/`:
  - `knowledge/evidence_table.csv` & `.json` (`624` structured intervention/dosage/outcome rows; `144` SCI-specific rows exported to `data/processed/sci_active/sci_evidence_table.csv`).
  - `knowledge/clinical_assessments_manual.json` (10 clinical scales with scoring rules, clinical tiers, and published MCID/MDC cutoffs: `10MWT`, `6MWT`, `TUG`, `LEMS`, `WISCI-II`, `SCIM-III`, `MAS`, `FMA-LE`, `BBS`, `FAC`).
  - `knowledge/safety_contraindications.json` (5 absolute exoskeleton contraindications `CONTRA_01..05` + 5 automated session/clinical flags `FLAG_SPASTICITY`, `FLAG_ASYMMETRY`, `FLAG_FATIGUE`, `FLAG_PLATEAU`, `FLAG_ACTUATOR_THERMAL_CURRENT`).

### 3.2 Unified 9-Table SQLite Database (`data/exo_digital_twin.db` & `schema/schema.sql`)
- Verified `PRAGMA integrity_check = ok`, `0` foreign-key violations.
- **9 Tables:** `patient_profiles` (`87`), `clinical_assessments` (`171`), `rehabilitation_sessions` (`581`), `gait_measurements` (`40`), `exoskeleton_telemetry` (`2,400` rows @ 50 Hz), `maintenance_events` (`461`), `research_documents` (`4,456`), `model_predictions` (`0`, runtime), `doctor_reports` (`0`, runtime).
- **4 Phase-1 SCI SQLite Views (Use These by Default!):**
  - `v_sci_patients` (`42` SCI patients = **27 real** `EXOSTIM_S01..S27` + **15 synthetic** `SIM_P016..SIM_P030`)
  - `v_sci_assessments` (`126` SCI assessments = **81 real** EXOSTIM Pre/Post/FU + **45 synthetic**)
  - `v_sci_sessions` (`321` SCI sessions)
  - `v_sci_research` (`2,030` SCI/exoskeleton research rows)

### 3.3 Real Incomplete-SCI Exoskeleton RCT Dataset (`EXOSTIM`, Zenodo `10995944`) & Active SCI Bundle
- Raw file tracked in Git: `data/raw/sci_rct_zenodo_10995944/PUBLIC DATASET EXOSTIM_clean.xlsx` (`CC-BY-4.0`).
- Ingested via `scripts/prepare_sci_active.py` into:
  - Per-patient isolated folders: `data/patients/EXOSTIM_S01/` .. `data/patients/EXOSTIM_S27/` (`profile.json`, `assessments.csv`, `sessions.csv`).
  - Active Phase-1 bundle in `data/processed/sci_active/`:
    - `sci_patients.csv` (`42` SCI patients)
    - `sci_assessments.csv` (`126` SCI assessments across `LEMS`, `MAS`, `10MWT`, `6MWT`, `TUG`, `WISCI-II`, `SCIM-III`)
    - `sci_exostim_priors_by_arm.json` (real Pre → Post → Follow-Up mean/SD deltas split by RCT arm: `tscs` [Exo + transcutaneous spinal cord stimulation, `n=14`] vs `sham` [Exo + sham stimulation, `n=13`])
    - `sci_evidence_table.csv` (`144` rows)
    - `sci_papers_q1_q2.csv` (`1,769` SCI & exoskeleton Q1/Q2 papers)

### 3.4 Large Local / Team Google Drive Datasets (`data/raw/DATASET_ACCESS_GUIDE.md`)
Large binary datasets are `.gitignore`d so Git stays fast and lightweight (`<15 MB`), and are packaged on our **Team Google Drive Hub** (`https://drive.google.com/drive/folders/18kMMJZlf7ypxeON5rBiChyk6j4RYupH5` — see `data/raw/DATASET_ACCESS_GUIDE.md` for 1-command `unzip` instructions):
- `01_Research_Papers_Q1_Q2_and_RAG_Index.zip` (`44 MB`) → `papers/`, `knowledge/`, `data/processed/rag/`
- `02_Phase1_SCI_Clinical_DB_and_Datasets.zip` (`3.3 MB`) → `data/exo_digital_twin.db`, `data/processed/sci_active/`, `data/patients/`, `data/simulated/`
- `03_Omar_Exoskeleton_IMU_SDALLE.rar` (`160 MB`, Zenodo `14841611`) → `data/raw/exo_sdalle_zenodo_14841611/` (for **Omar**)
- `04_Track5_CWRU_Bearing_Fault_Dataset.zip` (`234 MB`, 161 `.mat` files) → `data/raw/maint_bearing/cwru_dataset/` (for **Track 5**)
- `05_AbleBodied_138Subjects_Normalized_Gait.zip` (`36 MB`) → `papers/data/` (optional healthy reference)

### 3.5 Completed Code Modules & Ready-to-Import Python APIs (`20/20` Pytest Passing)

#### A. `config/device_limits.yaml` + `src/clinical/safety_rules.py` (`M1-1` ✅ Done)
Evaluates `CONTRA_01..05` and `FLAG_*` without hardcoding thresholds:
```python
from src.clinical.safety_rules import (
    check_patient,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
)

# 1. Evaluate a single patient's profile + assessment + gait/telemetry dicts:
alerts = check_patient(profile_dict, latest_assessment=assess_dict, gait_metrics=gait_dict)
# Returns list[dict] of active CONTRA_01..05 and FLAG_* alerts; each alert has:
#   id, severity, blocks_exoskeleton (bool), reason, source, recommended_action, requires_clinician_signoff=True

# 2. Filter candidate therapy plans (Salma MUST call this in M2-4 before ranking plans!):
filtered = filter_safe_plans(candidate_plans, alerts)
# filtered["allowed_plans"], filtered["blocked_plans"]
```
- *Note:* `is_lesion_at_or_above_t6("C4") -> True`, `is_lesion_at_or_above_t6("D5") -> True` (handles European `"D"` dorsal thoracic notation used in `EXOSTIM`!).

#### B. `src/rag/chunk_papers.py` + `src/rag/retriever.py` (`M1-2` ✅ Done)
Offline BM25 clinical evidence retriever over **23,059 verified 2016–2026 Q1/Q2 chunks** (`612` JATS full-text XMLs with `<ref-list>`/acknowledgments/funding stripped + `1,769` SCI abstracts; `9,848` SCI-eligible chunks; `100%` DB-verified DOIs; Stroke-only papers blocked when `condition="sci"`):
```python
from src.rag import search

hits = search(
    "autonomic dysreflexia T6 blood pressure spinal cord injury exoskeleton",
    k=5,
    condition="sci",       # blocks Stroke-only papers; use 'stroke' in Phase 2 or 'all'
    require_doi=True,      # 100% of returned DOIs exist in exo_digital_twin.db
    max_per_paper=1,       # returns 5 distinct Q1/Q2 papers
)
# Each hit dict contains:
#   rank, score, chunk_id, uid, doi, pmid, pmcid, title, journal, year,
#   journal_quartile ('Q1'|'Q2'), evidence_level, section, source_type ('fulltext_xml'|'abstract'),
#   condition_tags, citation_label ('[DOI: ... | Q1 | 2022]'), provenance, text
```
- *Auto-build behavior:* `data/processed/rag/chunks.jsonl` (`40 MB`) and `bm25_cache.pkl` are `.gitignore`d so Git stays lightweight. If missing on a teammate's PC, calling `search(...)` or `.venv/bin/python -m src.rag.chunk_papers` automatically builds them in ~3 seconds from `papers/`!

---

## 4. The 4 Agreed Phase-1 SCI Showcase Patients (Use Across All Demos & Tests)

1. **`EXOSTIM_S01`** (`provenance="measured"`, `T9`, `AIS D`): **Real Fast Responder** (`LEMS 24 → 34`, `6MWT 0 → 118 m`).
2. **`EXOSTIM_S03`** (`provenance="measured"`, `D10` [=T10], `AIS D`): **Real Similar-Injury Plateau** (`LEMS 19 → 24 → 24`, minimal walking gain — pairs with `EXOSTIM_S01` for Salma's `M2-5` *"Same Injury, Different Trajectory"* proof!).
3. **`EXOSTIM_S04`** (`provenance="measured"`, `T4`, `AIS C`, `MAS = 3.0`): **Real High-Spasticity & Upper-Thoracic (`<= T6`) Safety Case** (triggers `FLAG_SPASTICITY` and tests `CONTRA_05` Autonomic Dysreflexia vigil).
4. **`SIM_P016`** (`provenance="simulated"`, `16` longitudinal SCI sessions + 50 Hz telemetry): **Full 16-Session Trajectory + 3D Exoskeleton Replay & Motor Thermal Fault Demo Case**.

---

## 5. Team Ownership & Step-by-Step Tasks (`36 Tasks = 6 Tracks × 6 Steps`)

### Recommended Build Order
1. **Do First:** **Track 6 `M6-1` (`src/contracts/schemas.py`) + `M6-2` (`src/db.py`)** so every teammate imports identical Pydantic schemas, field names, units, and the single-patient DB guard.
2. **Parallel Core Build:** Salma (`M2-1..M2-4`), Omar (`M3-1..M3-5`), Track 1 (`M1-3..M1-4`), Track 5 (`M5-1..M5-4`), Hany (`M4-1..M4-4`).
3. **Integration & Week-3 Proofs:** FastAPI wiring (`M6-3..M6-4`), 1-Page PDF (`M4-5`), `0.000%` Cross-Patient Leakage Test (`M6-5`), Forecast Calibration (`M2-6`), 20-Question Citation Audit (`M1-5`), Offline Launcher (`M5-5`).

---

### Track 1 — M + P + F (`mohamed yasser`, `Pete`, `Farha Khalil`) · Safety Rules, RAG & LLM Copilot (`AI 4` & `AI 5`)
- **`M1-1` (W1) ✅ DONE:** `config/device_limits.yaml`, `src/clinical/safety_rules.py`, `tests/test_safety_rules.py` (`13/13` tests passing).
- **`M1-2` (W1) ✅ DONE:** `src/rag/chunk_papers.py`, `src/rag/retriever.py`, `tests/test_retriever.py` (`7/7` tests passing, `~35-82 ms` search).
- **`M1-3` (W2) ✅ DONE:** `src/clinical/diagnosis_support.py`, `tests/test_diagnosis_support.py` (`5/5` tests passing; schema-agnostic mapper across 7 SCI patterns + cited Q1/Q2 DOIs).
- **`M1-4` (W2) ✅ DONE:** `src/rag/copilot.py`, `tests/test_copilot.py` (`3/3` tests passing; local Ollama `qwen2.5:7b` + deterministic DOI citation firewall + `answer_cache.json` + offline extractive fallback).
- **`M1-5` (W3):** `scripts/audit_citations.py` → `docs/citation_audit.md` — Run 20 SCI clinical questions; assert `100%` of cited DOIs exist in `exo_digital_twin.db` and Recall@5 `>= 85%`.
- **`M1-6` (W3):** `docs/safety_and_privacy.md` — 1-page governance brief for Dr. Mina.

---

### Member 2 — Salma (`Salma essam`) · Patient Recovery ML, Priors & Plan Ranker (`AI 2`)
- **`M2-1` (W1):** `src/ai/build_priors.py` → `knowledge/priors_clean.json` — Extract stratified SCI priors `(mean_gain, sd_gain, n, source_dois)` keyed by `(condition="sci", ais_grade, outcome, plan_id)` from `data/processed/sci_active/sci_exostim_priors_by_arm.json` (`tscs` vs `sham`) + `sci_evidence_table.csv`. Never pool Stroke.
- **`M2-2` (W1):** `src/clinical/mcid.py` + `tests/test_mcid.py` — Load `knowledge/clinical_assessments_manual.json`; implement `score_progress(outcome, baseline_val, current_val)` (`SCI 10MWT MCID = 0.10 m/s`, `6MWT = 45.8 m`, `LEMS = 4 pts`, `WISCI-II = 2`) and `day1_prior_interval(...)` (`mean ± 1.28 * sd`, `data_confidence="Prior Only (0 sessions)"`).
- **`M2-3` (W2):** `src/ai/forecaster.py` + `tests/test_forecaster.py` — Per-patient closed-form Normal-Normal Conjugate Bayesian Regression on $y(t) = y_0 + \beta \ln(1 + t) + \varepsilon$:
  - $\sigma_{\text{post}}^{-2} = \sigma_{\text{prior}}^{-2} + \sigma_{\varepsilon}^{-2}\sum x_i^2$ and $\mu_{\text{post}} = \sigma_{\text{post}}^2(\sigma_{\text{prior}}^{-2}\mu_{\text{prior}} + \sigma_{\varepsilon}^{-2}\sum x_i(y_i - y_0))$ where $x_i = \ln(1 + t_i)$.
  - Fits on **one patient's sessions only**. Outputs `predicted_mean`, `ci_lower_80`, `ci_upper_80`, `data_confidence` (`Low` 1–2 | `Medium` 3–5 | `High` 6+), and `plateau_flag` (`True` if last 3 sessions `< ci_lower_80`).
- **`M2-4` (W2):** `src/ai/plan_ranker.py` + `knowledge/fitt_plans_sci.json` — Define 5 evidence-backed SCI FITT plans; call `filter_safe_plans(plans, alerts)` from `src/clinical/safety_rules.py` **first**; rank remaining safe plans by 8-week forecast adjusted for `FLAG_FATIGUE` / `FLAG_SPASTICITY` (`requires_clinician_signoff = True`).
- **`M2-5` (W3):** `scripts/prove_same_injury_divergence.py` → `docs/same_injury_proof.md` — Prove on `EXOSTIM_S01` vs `EXOSTIM_S03` (and two identical-baseline synthetic twins) that identical Day-1 bands diverge into distinct forecasts and distinct top plans.
- **`M2-6` (W3):** `scripts/evaluate_forecaster.py` → `docs/forecaster_calibration.md` — Evaluate Sessions `1–8 → 9–16` on `SIM_P016..P030` and `Pre/Post → FU` on `EXOSTIM_S01..S27`; verify empirical 80% coverage lands within `70–90%`.

---

### Member 3 — Omar (`Omar Wael`) · 50 Hz Gait DSP & Unity 3D Human+Exo Twin (`AI 1`)
- **`M3-1` (W1) ✅ DONE:** `src/gait/telemetry_features.py` + `tests/test_gait_features.py` — 4th-order zero-phase Butterworth low-pass filter (`8 Hz`), heel-strike/toe-off segmentation from `foot_pressure_l_n`/`r_n` (fallback: knee peaks), outputting `cadence_steps_min`, `stance_pct_l/r`, `symmetry_index`, `hip_rom_deg`, `knee_rom_deg`, `peak_knee_ang_vel_deg_s`, and `fatigue_drop_pct`. Separates `robot_*` vs `anatomical_*` angles.
- **`M3-2` (W1) ✅ DONE (Unity Bridge + Fallback):** `src/gait/unity_bridge.py` + `tests/test_unity_bridge.py` (`cosmos_unity_replay_v1` JSON payload exporting 4 scenarios to `Assets/StreamingAssets/` or serving locally on `127.0.0.1:8765`), plus lightweight offline HTML fallback `src/ui/components/exo_replay_3d.html` (`three.min.js`).
- **`M3-3` (W2 — Unity Scene & C# Replay):** Bind `cosmos_unity_replay_v1` 50 Hz frames (`t, hip_l, hip_r, knee_l, knee_r, motor_temp_c, asym_flag, thermal_flag, alert_level`) to the Blender-to-Unity human + exoskeleton joint transforms (correct local flexion axes & signs) with Play/Pause, timeline scrubber, `0.25x / 0.5x / 1x` speed, and HUD.
- **`M3-4` (W2 — Unity Joint Color Alerts):** Drive Unity joint/motor ring materials directly from each frame's `alert_level`: cyan (`nominal`) → **Amber (`warning` / `asym_flag`)** → **Pulsing Red (`critical` / `thermal_flag` / fault code)**.
- **`M3-5` (W3 — Offline App Integration):** Export/launch Unity offline (either as a **Unity WebGL build** embedded cleanly in Streamlit or launched alongside Streamlit polling `127.0.0.1:8765`), keeping `exo_replay_3d.html` as zero-dependency fallback when Unity isn't running.
- **`M3-6` (W3):** `src/gait/log_uploader.py` — External CSV column-mapper & validator that runs `analyze_session()` and pushes a fresh `exo_replay.json` / live payload to Unity in `< 2 s`.

---

### Member 4 — Hany (`Mohamed Hany`) · Streamlit Doctor Dashboard UI, Charts & PDF Report
- **`M4-1` (W1):** `scripts/audit_data_suitability.py` → `docs/demo_cases.md` — Audit all 42 active SCI patients and document the 4 showcase demo patients (`EXOSTIM_S01`, `EXOSTIM_S03`, `EXOSTIM_S04`, `SIM_P016`).
- **`M4-2` (W1):** `src/ui/app.py` — 4-tab Streamlit clinical cockpit: **(1) Overview & Safety**, **(2) 3D Gait & Biomechanics**, **(3) Recovery Forecast & Therapy Plans**, **(4) Exoskeleton Hardware Health**, with clear `MEASURED` vs `SIMULATED` provenance pills.
- **`M4-3` (W2):** `src/ui/charts.py` — Interactive Plotly charts showing historical patient dots, Salma's shaded **80% credible fan** (`ci_lower_80`–`ci_upper_80`), dashed MCID threshold line, confidence badge, and Plan A vs Plan B bar comparison.
- **`M4-4` (W2):** `src/ui/copilot_panel.py` — Ranked & blocked plans view, cited Doctor Q&A box (clickable `[DOI]` pills), and mandatory **Approve / Modify / Reject** clinician sign-off form writing to `doctor_reports`.
- **`M4-5` (W3):** `src/reports/pdf_report.py` — 1-page printable ReportLab clinical PDF with SCI profile, provenance badge, gait metrics, safety alerts, 80% forecast table, cited Q1/Q2 DOIs, clinician sign-off, and decision-support disclaimer.
- **`M4-6` (W3):** Record 3-minute offline backup demo video across all 4 showcase SCI patients.

---

### Track 5 — M + P + F · Predictive Maintenance (`AI 3`), Sensor Scenarios & Offline Ops
- **`M5-1` (W1):** `src/maintenance/simulate_scenarios.py` — Generate 4 deterministic 50 Hz telemetry bouts (`Normal`, `>18% Asymmetry`, `Late-Session Fatigue Drop`, `>67 °C Thermal Spike`) reading thresholds from `config/device_limits.yaml` (`provenance="simulated"`).
- **`M5-2` (W1):** `src/maintenance/bearing_classifier.py` + `tests/test_bearing_classifier.py` — Load 161 CWRU `.mat` files (`data/raw/maint_bearing/cwru_dataset/`), **split 80/20 BY `.mat` FILE** (stratified across `Normal`, `IR`, `OR`, `Ball` — **never** split random windows across train/test!), extract 12 time + FFT band features per 2,048-sample window, train `StandardScaler` + `RandomForestClassifier(n_estimators=200, random_state=42)`, save `models/cwru_rf.joblib` (target Macro-F1 `>= 0.90`).
- **`M5-3` (W2):** `src/maintenance/motor_health.py` — Fit `IsolationForest(contamination=0.05)` on normal actuator windows (`hours 0–360` of `actuator_degradation.csv`) + combine thermal/current margins (`65 °C`, `12 A`) into a `0–100%` per-joint Health Score.
- **`M5-4` (W2):** `src/ui/tab_hardware.py` — Tab 4 UI with 4 actuator health gauges, temperature/current traces (`65 °C Simulated Demo Limit`), and CWRU benchmark card (`Transferable Benchmark — Not Cosmos OEM Validation`).
- **`M5-5` (W3):** `docs/hardware_ml_metrics.md` + `run_offline.sh` — 1-command offline launcher starting FastAPI + Streamlit cleanly with Wi-Fi OFF.
- **`M5-6` (W3):** `tests/test_end_to_end_demo_cases.py` — Full integration test running all 4 showcase SCI patients (`DB → AI 1–5 → PDF bytes`).

---

### Track 6 — M + P + F · Frozen Contracts, Isolated DB, FastAPI & Leakage Proof
- **`M6-1` (W1 — DO FIRST):** `src/contracts/schemas.py` + `tests/test_contracts.py` — Freeze Pydantic v2 schemas, explicit units (`m/s`, `m`, `s`, `deg`, `Nm`, `C`, `A`), and `Provenance` enum across `PatientProfile`, `ClinicalAssessment`, `GaitSummary`, `SafetyAlert`, `ForecastResult`, `TherapyPlanOption`, `HardwareHealth`, `EvidenceChunk`, `CopilotAnswer`, `DoctorReportCreate`.
- **`M6-2` (W1 — DO FIRST):** `src/db.py` + `src/api/main.py` — `PatientIsolatedRepository(db_path)` where every patient method requires a **single non-empty `patient_id`** (raises `ValueError` on empty/wildcard/list inputs) and defaults patient queries to `v_sci_*` views (`include_phase2_stroke: bool = False`). Expose `GET /patients` and `GET /patients/{patient_id}/overview`.
- **`M6-3` (W2):** `src/api/routes_patients.py` — Wire `GET /patients/{id}/session/{sid}/analysis` (`AI 1` gait + `AI 2` MCID + `AI 4` safety alerts).
- **`M6-4` (W2):** Wire `GET /patients/{id}/forecast`, `POST /copilot/ask`, `GET /hardware/status`, and `POST /patients/{id}/reports` (persisting clinician sign-off to `doctor_reports`).
- **`M6-5` (W3):** `tests/test_patient_isolation.py` — Snapshot `Patient B` (`EXOSTIM_S03` / `SIM_P017`), mutate `Patient A` (`EXOSTIM_S01` / `SIM_P016`) to extreme values in a temp DB copy, re-run `Patient B` forecast & plan ranker, and assert **exact `0.000000` difference**.
- **`M6-6` (W3):** `docs/technical_defense_qa.md` — Team defense Q&A sheet for Dr. Mina.

---

## 6. Critical Data Quirks & Engineering Gotchas (Read Before Coding!)

1. **`EXOSTIM` 10MWT Sentinel (`138.6 s` → `0.0 m/s`):**
   - In the raw `PUBLIC DATASET EXOSTIM_clean.xlsx`, `T10 = 138.6` seconds is the authors' sentinel code for *"Not able to finish: worst result"*. `scripts/prepare_sci_active.py` already converted `T10 >= 138.5` to `walk_10m_speed_ms = 0.0` in `exo_digital_twin.db` and `sci_assessments.csv`. Do not re-parse raw `138.6` as `10 / 138.6 = 0.072 m/s`.
2. **European Dorsal (`D1`–`D12`) Thoracic Notation in `EXOSTIM`:**
   - Several real `EXOSTIM` subjects record thoracic injury levels as `D4`, `D10`, `D12` (Dorsal = Thoracic `T4`, `T10`, `T12`). Any injury-level parser **must** treat `D` identically to `T` (already handled in `src.clinical.safety_rules.is_lesion_at_or_above_t6`).
3. **Keep Git Commits Small (`< 15 MB`):**
   - Never force-add `.mat`, `.rar`, `.zip`, `data/processed/rag/*.pkl`, or `data/processed/rag/chunks.jsonl` (`40 MB`) to Git. They are `.gitignore`d on purpose so pushes never time out; `chunks.jsonl` auto-builds locally in 3 seconds, and large raw datasets live on the Team Google Drive (`data/raw/DATASET_ACCESS_GUIDE.md`).
4. **Environment & Testing Commands:**
   - Create/use a Python 3.11+ virtual environment (`.venv`), install `pandas numpy scipy scikit-learn rank-bm25 lxml pyyaml requests pytest fastapi uvicorn pydantic httpx streamlit plotly reportlab`, and run `pytest -v` from the repository root (`pyproject.toml` already sets `pythonpath = ["."]`).
