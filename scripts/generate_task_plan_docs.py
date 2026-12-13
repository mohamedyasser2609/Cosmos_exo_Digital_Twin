#!/usr/bin/env python3
"""
Generate the Finalized v2 3-Week (36-Task) Execution Plan for the Cosmos Bionics
Exoskeleton Digital Twin & Physiotherapy AI Copilot project in three formats:
  1. TASKS_3_WEEKS.md  (Markdown documentation)
  2. TASKS_3_WEEKS.csv (Ready to import into Notion / Trello / GitHub Issues)
  3. Cosmos_Bionics_Digital_Twin_3_Week_Task_Plan.pdf (Formatted PDF handout)

v2 incorporates:
  - Balanced 6-Member Hybrid Module Ownership (6 tasks per member: 2/week each)
  - Pull-cross-module rule ONLY after each owner's Week-1 Minimum Deliverable passes
  - Contracts-first Week-1 rule for Backend & UI
  - Lightweight procedural Three.js Human + Exoskeleton twin (strict no-Blender boundary)
  - Stratified non-pooled Q1/Q2 priors, data-sufficiency badges, and fixed FITT plan catalog
  - Configurable device limits (simulated demo vs. OEM spec) & CWRU benchmark framing
  - Mid-Week-2 North-Star Milestone (1 complete end-to-end patient journey)
  - Full engineering evaluation artifacts in docs/evaluation_metrics.md
"""

import csv
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MEMBERS = [
    {
        "id": "M1",
        "name": "Member 1 — Clinical Rules & RAG Lead",
        "tasks": "W1-05, W1-08, W2-03, W2-04, W3-06, W3-08",
        "w1_min": "Retrieve a relevant Q1/Q2 paper passage with a traceable DOI citation (offline-capable).",
        "guardrail": "Strict Q1/Q2 grounding; zero fabricated citations or autonomous clinical orders.",
    },
    {
        "id": "M2",
        "name": "Member 2 — Patient AI, Priors & Forecasting Lead",
        "tasks": "W1-03, W1-06, W2-01, W2-02, W3-03, W3-05",
        "w1_min": "Produce a stratified baseline forecast with an 80% uncertainty interval for 10MWT/6MWT/BBS.",
        "guardrail": "Never pool Stroke & SCI; fixed guideline FITT catalog (no LLM-invented plans); show data-sufficiency badge.",
    },
    {
        "id": "M3",
        "name": "Member 3 — 3D Human+Exo Twin & Gait Processing Lead",
        "tasks": "W1-07, W1-09, W2-07, W2-08, W3-01, W3-07",
        "w1_min": "Process 1 sample session (cadence/stance/symmetry/fatigue) AND render a procedural Three.js human+exo skeleton with joint sliders.",
        "guardrail": "Strict scope boundary: procedural Three.js cylinders/joints only — no Blender, CAD meshing, or collision physics.",
    },
    {
        "id": "M4",
        "name": "Member 4 — Clinician Dashboard UI & Clinical Reports Lead",
        "tasks": "W1-11, W1-12, W2-09, W2-11, W3-02, W3-11",
        "w1_min": "Audit dataset suitability across all 60 patients AND render 1 patient session in the Streamlit shell using frozen JSON contracts.",
        "guardrail": "Display provenance (measured/calculated/simulated) and data-sufficiency badges on every clinical view.",
    },
    {
        "id": "M5",
        "name": "Member 5 — Predictive Maintenance & Offline Ops Lead",
        "tasks": "W1-04, W1-10, W2-10, W2-12, W3-09, W3-10",
        "w1_min": "Load CWRU bearing .mat files, extract vibration features, and run a baseline fault classification.",
        "guardrail": "Frame CWRU as a transferable bearing benchmark (not Cosmos validation); keep 65 C / current in config as simulated demo thresholds.",
    },
    {
        "id": "M6",
        "name": "Member 6 — Backend API, Contracts, Security & Integration Lead",
        "tasks": "W1-01, W1-02, W2-05, W2-06, W3-04, W3-12",
        "w1_min": "Freeze all JSON API schemas/units by Day 3, enforce patient-isolated DB access, and serve 1 live patient endpoint + smoke test.",
        "guardrail": "Contracts before features; lead the Mid-Week-2 End-to-End 1-Patient Integration milestone.",
    },
]

WEEKS_META = {
    1: {
        "title": "Week 1 — Contracts, Data Suitability, Core Engines & Minimum Deliverables",
        "goal": (
            "Target: 35% completion. Freeze shared JSON schemas and units by Day 3, verify dataset "
            "suitability, and have EVERY module owner pass their standalone Week-1 Minimum "
            "Deliverable gate (2 tasks per member = 12 tasks)."
        ),
        "accent": "#1B4F72",
        "bg": "#EBF5FB",
    },
    2: {
        "title": "Week 2 — Intelligence Modules & Mid-Week End-to-End Patient Journey",
        "goal": (
            "Target: 75% completion. North-Star Gate by Mid-Week 2: run ONE patient end-to-end "
            "(session data -> gait analysis -> Bayesian 80% forecast -> cited FITT recommendation "
            "-> synchronized human+exo 3D replay -> clinician sign-off) before polishing all 4 tabs."
        ),
        "accent": "#117864",
        "bg": "#E8F8F5",
    },
    3: {
        "title": "Week 3 — Engineering Validation, Isolation Audit, Offline Mode & Final Demo",
        "goal": (
            "Target: 100% demo completion. Populate docs/evaluation_metrics.md (calibration, "
            "stratified MAE, citation audit, zero-leakage isolation, CWRU benchmark + limitations), "
            "harden 100% offline execution, export 1-page clinical PDFs, and record backup video."
        ),
        "accent": "#6C3483",
        "bg": "#F5EEF8",
    },
}

# 36 tasks: strictly 2 tasks per member per week (6 tasks total per member)
TASKS = [
    # ==================== WEEK 1 (12 TASKS: 2 PER MEMBER) ====================
    {
        "id": "W1-01",
        "week": 1,
        "owner": "M6 — Backend & Integration",
        "title": "Project Skeleton, Frozen JSON Contracts & Smoke Integration Test",
        "effort": "1.5 days",
        "depends_on": "None (Deliver schemas Day 3)",
        "inputs": "Existing repo root, .venv, schema/schema.sql",
        "deliverable": "src/ package layout, requirements.txt, src/contracts/schemas.py, tests/test_smoke.py",
        "explanation": (
            "Set up src/ modules and pin dependencies, then DELIVER CONTRACTS BEFORE FEATURES: "
            "define frozen Pydantic/JSON schemas, physical units (m/s, deg, Nm, C), ISO timestamps, "
            "provenance enums, and missing-data rules for patient, session, gait, forecast, "
            "maintenance alert, and evidence payloads, plus 1 sample JSON each and a minimal pytest."
        ),
    },
    {
        "id": "W1-02",
        "week": 1,
        "owner": "M6 — Backend & Integration",
        "title": "Patient-Isolated DB Layer & First Live Patient API Endpoint",
        "effort": "1.5 days",
        "depends_on": "W1-01",
        "inputs": "data/exo_digital_twin.db, schema/schema.sql, data/patients/<patient_id>/",
        "deliverable": "src/db.py + live GET/POST /patients/{id}/sessions endpoint (W1 Min Deliverable)",
        "explanation": (
            "Wrap exo_digital_twin.db so every patient query requires a single explicit patient_id "
            "and blocks cross-patient SQL joins. Expose one working FastAPI endpoint that stores "
            "and retrieves a patient session matching src/contracts/schemas.py so UI and AI owners "
            "can test real HTTP calls in Week 1."
        ),
    },
    {
        "id": "W1-03",
        "week": 1,
        "owner": "M2 — Forecasting & Priors",
        "title": "Curate Stratified, Non-Pooled Numeric Priors from Q1/Q2 Studies",
        "effort": "2 days",
        "depends_on": "None",
        "inputs": "knowledge/evidence_table.csv (624 rows), papers/fulltext/ (614 OA XMLs)",
        "deliverable": "knowledge/priors_clean.json keyed by (condition, stage, outcome, dosage_tier)",
        "explanation": (
            "Extract verified baseline-to-post gains (mean, SD, sample size n, study DOI) for "
            "10MWT, 6MWT, and BBS ONLY. Keep Stroke and SCI strictly separated, never mix outcome "
            "scales, stratify by dosage/chronicity, and avoid double-counting primary RCTs inside "
            "meta-analyses so priors are scientifically defensible."
        ),
    },
    {
        "id": "W1-04",
        "week": 1,
        "owner": "M5 — Maintenance & Offline",
        "title": "Configurable Device Limits & 50 Hz Telemetry for 4 Demo Cases",
        "effort": "1.5 days",
        "depends_on": "None",
        "inputs": "scripts/generate_simulated_data.py, data/simulated/cosmos_telemetry.csv",
        "deliverable": "config/device_limits.yaml + 4-case 50 Hz waveforms in exoskeleton_telemetry",
        "explanation": (
            "Put motor temperature (65 C) and current limits into config/device_limits.yaml "
            "explicitly flagged as 'simulated_demo_threshold' (replaceable by Cosmos OEM specs). "
            "Extend 50 Hz bilateral hip/knee angle, torque, current, temp, and foot-pressure "
            "streams across 4 showcase sessions (normal, >15% asymmetry, fatigue, thermal spike)."
        ),
    },
    {
        "id": "W1-05",
        "week": 1,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "Clinical Contraindication & Configurable Safety-Flag Engine",
        "effort": "1.5 days",
        "depends_on": "None",
        "inputs": "knowledge/safety_contraindications.json, config/device_limits.yaml",
        "deliverable": "src/clinical/safety_rules.py + unit tests for all 5 CONTRA & 5 FLAG rules",
        "explanation": (
            "Implement deterministic checks for CONTRA_01..05 (blocking exo plans when unsafe) and "
            "FLAG_SPASTICITY, FLAG_ASYMMETRY, FLAG_FATIGUE, FLAG_PLATEAU, and "
            "FLAG_ACTUATOR_THERMAL_CURRENT (reading thresholds from config/device_limits.yaml and "
            "labeling whether an alert uses a clinical rule vs. simulated hardware limit)."
        ),
    },
    {
        "id": "W1-06",
        "week": 1,
        "owner": "M2 — Forecasting & Priors",
        "title": "MCID Evaluator & Baseline Prior-Interval Forecast Prototype",
        "effort": "1.5 days",
        "depends_on": "W1-03",
        "inputs": "knowledge/clinical_assessments_manual.json, knowledge/priors_clean.json",
        "deliverable": "src/clinical/mcid.py + baseline 80% interval generator (W1 Min Deliverable)",
        "explanation": (
            "Score patient baseline-to-current deltas against published MCID/MDC cutoffs and "
            "ambulation tiers (10MWT, 6MWT, BBS, FMA-LE, LEMS, TUG, MAS), and implement the "
            "Week-1 standalone baseline forecaster that outputs an initial literature-backed 80% "
            "uncertainty interval for a patient profile."
        ),
    },
    {
        "id": "W1-07",
        "week": 1,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Focused 50 Hz Gait-Cycle & Fatigue Signal Processor",
        "effort": "2 days",
        "depends_on": "None",
        "inputs": "exoskeleton_telemetry & gait_measurements (1 real Zenodo + 1 simulated session)",
        "deliverable": "src/gait/telemetry_features.py processing 1 session end-to-end (W1 Min Deliverable)",
        "explanation": (
            "Keep signal-processing scope tight and reliable: segment steps from 50 Hz hip/knee "
            "angles or foot pressure and output 4 core metrics—cadence, stance/swing proportions, "
            "left-right symmetry index, and early-vs-late session cadence/speed fatigue trend—"
            "preserving measured vs. simulated provenance."
        ),
    },
    {
        "id": "W1-08",
        "week": 1,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "Q1/Q2 XML/Abstract Chunker & Offline Citation Retriever",
        "effort": "2 days",
        "depends_on": "None",
        "inputs": "papers/fulltext/ (614 XMLs), research_documents (4,456 Q1/Q2 papers)",
        "deliverable": "src/rag/chunk_papers.py + src/rag/retriever.py (W1 Min Deliverable)",
        "explanation": (
            "Chunk the 614 JATS full-text XMLs (by section) and 4,456 Q1/Q2 abstracts with DOI, "
            "quartile, condition, and evidence_level metadata, and build a fast offline-capable "
            "BM25/TF-IDF index so Week 1 ends with a working query->cited-passage retriever."
        ),
    },
    {
        "id": "W1-09",
        "week": 1,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Procedural Three.js Human Skeleton + Exoskeleton Rig",
        "effort": "1.5 days",
        "depends_on": "None",
        "inputs": "Bilateral hip & knee kinematic link dimensions (no Blender / CAD meshes)",
        "deliverable": "src/ui/components/exo_replay_3d.html with interactive angle sliders (W1 Min Deliverable)",
        "explanation": (
            "Build a lightweight, self-contained Three.js scene showing BOTH an inner human "
            "lower-limb skeleton (pelvis, thighs, shanks, feet) and surrounding exoskeleton "
            "links, cuffs, and hip/knee actuator hubs using procedural geometry, driven by "
            "controllable hip/knee joint angles."
        ),
    },
    {
        "id": "W1-10",
        "week": 1,
        "owner": "M5 — Maintenance & Offline",
        "title": "CWRU Bearing Vibration Feature Extractor & Fault Classifier",
        "effort": "2 days",
        "depends_on": "None",
        "inputs": "maintenance_events table, data/raw/maint_bearing/cwru_dataset/ (161 .mat files)",
        "deliverable": "src/maintenance/bearing_classifier.py + saved model (W1 Min Deliverable)",
        "explanation": (
            "Load CWRU .mat recordings, extract RMS, kurtosis, crest factor, and FFT spectral "
            "band features, and train a Random Forest classifying Normal vs. Inner Race, Outer "
            "Race, and Ball faults. Tag outputs explicitly as 'CWRU transferable bearing benchmark'."
        ),
    },
    {
        "id": "W1-11",
        "week": 1,
        "owner": "M4 — Dashboard & Reports",
        "title": "Dataset Suitability Audit & 4 Showcase Demo Case Specs",
        "effort": "1.5 days",
        "depends_on": "None",
        "inputs": "exo_digital_twin.db (60 patients, 500 sessions: simulated, Zenodo IMU, PhysioNet)",
        "deliverable": "scripts/audit_data_suitability.py + docs/demo_cases.md",
        "explanation": (
            "Verify completeness, condition labels, outcome definitions, and repeated-measure "
            "suitability across all 60 patients (flagging which cohorts support longitudinal "
            "forecasting vs. single/two-visit real IMU gait validation). Lock the 4 showcase demo "
            "patients (Stroke steady, Stroke identical-baseline plateau, SCI spastic/asymmetric, "
            "Real Zenodo measured-IMU stroke)."
        ),
    },
    {
        "id": "W1-12",
        "week": 1,
        "owner": "M4 — Dashboard & Reports",
        "title": "Streamlit Clinician UI Shell Wired to Frozen API Contract",
        "effort": "1.5 days",
        "depends_on": "W1-01, W1-02",
        "inputs": "src/contracts/schemas.py + Member 6's live Week-1 patient endpoint",
        "deliverable": "src/ui/app.py rendering 1 patient session + provenance badges (W1 Min Deliverable)",
        "explanation": (
            "Create the 4-tab Streamlit application layout with patient/session selectors, "
            "standardized provenance pills (Measured / Calculated / Simulated / Literature Prior), "
            "and data-sufficiency badge placeholders, fetching 1 real patient session through "
            "Member 6's Week-1 API."
        ),
    },
    # ==================== WEEK 2 (12 TASKS: 2 PER MEMBER) ====================
    {
        "id": "W2-01",
        "week": 2,
        "owner": "M2 — Forecasting & Priors",
        "title": "Per-Patient Bayesian Trajectory Forecaster & Data-Sufficiency Badge",
        "effort": "2 days",
        "depends_on": "W1-02, W1-03, W1-06",
        "inputs": "priors_clean.json + ONLY single patient's sessions.csv & assessments.csv",
        "deliverable": "src/ai/forecaster.py writing 80% CI & data_quality_tier to model_predictions",
        "explanation": (
            "Update the stratified literature prior sequentially using ONLY the target patient's "
            "own observations for 10MWT, 6MWT, and BBS. Output 4–8 week mean + 80% credible bounds "
            "plus an explicit data-sufficiency indicator (e.g., '<=2 sessions: Prior-dominated / "
            "Low personal data' vs. '>=6 sessions: Patient-calibrated')."
        ),
    },
    {
        "id": "W2-02",
        "week": 2,
        "owner": "M2 — Forecasting & Priors",
        "title": "Fixed-Catalog Evidence-Backed FITT Therapy Plan Ranker",
        "effort": "1.5 days",
        "depends_on": "W1-05, W2-01",
        "inputs": "Curated catalog of 6 guideline FITT interventions, safety_rules.py, forecaster.py",
        "deliverable": "src/ai/plan_ranker.py ranking safe candidate plans with transparent criteria",
        "explanation": (
            "Define 5–6 clinician-verifiable FITT intervention templates from Q1 guidelines (e.g., "
            "Hornby 2020 high-intensity stepping, shorter bouts/rest splits for fatigue, exo + "
            "balance training, cadence/assist taper). Filter via safety constraints and rank using "
            "evidence-supported outcome estimates—never letting an LLM invent treatments."
        ),
    },
    {
        "id": "W2-03",
        "week": 2,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "Evidence-Boosted Hybrid Retrieval & Gait Impairment Mapper",
        "effort": "1.5 days",
        "depends_on": "W1-06, W1-07, W1-08",
        "inputs": "retriever.py, telemetry_features.py, clinical_assessments",
        "deliverable": "src/clinical/diagnosis_support.py mapping gait anomalies to Q1 citations",
        "explanation": (
            "Add guideline/meta-analysis ranking boosts and condition filters to retriever.py, and "
            "map measured gait anomalies (low knee ROM, >15% stance asymmetry, MAS >= 2, slow TUG) "
            "to structured decision-support impairment observations (stiff-knee, circumduction, "
            "stance instability) with traceable Q1 DOIs."
        ),
    },
    {
        "id": "W2-04",
        "week": 2,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "Grounded Physiotherapy Literature Q&A Copilot (Offline Fallback)",
        "effort": "2 days",
        "depends_on": "W1-08, W2-03",
        "inputs": "retriever.py, diagnosis_support.py, patient context summary",
        "deliverable": "src/rag/copilot.py with strict DOI grounding + local/cached offline mode",
        "explanation": (
            "Connect retrieved Q1/Q2 passages to an LLM (local Ollama or API with pre-cached/"
            "deterministic template fallback when offline). Enforce strict citation grounding "
            "against research_documents, display journal quartile & evidence level, and refuse "
            "autonomous diagnosis or unverified advice."
        ),
    },
    {
        "id": "W2-05",
        "week": 2,
        "owner": "M6 — Backend & Integration",
        "title": "FastAPI Patient, Gait Telemetry & Safety-Flag Endpoints",
        "effort": "1.5 days",
        "depends_on": "W1-02, W1-05, W1-06, W1-07",
        "inputs": "db.py, safety_rules.py, mcid.py, telemetry_features.py",
        "deliverable": "src/api/routes_patients.py conforming strictly to frozen JSON schemas",
        "explanation": (
            "Implement GET /patients, GET /patients/{id}/overview, GET /patients/{id}/sessions/"
            "{sid}/telemetry, and GET /patients/{id}/flags, ensuring every metric carries its "
            "provenance tag (measured, calculated, simulated, published_aggregate)."
        ),
    },
    {
        "id": "W2-06",
        "week": 2,
        "owner": "M6 — Backend & Integration",
        "title": "FastAPI AI/Device Endpoints & Mid-Week-2 End-to-End Wire-Up",
        "effort": "2 days",
        "depends_on": "W2-01, W2-02, W2-04, W2-05",
        "inputs": "forecaster.py, plan_ranker.py, copilot.py, maintenance modules",
        "deliverable": "src/api/routes_ai.py + MID-WEEK-2 MILESTONE: 1 full patient journey live",
        "explanation": (
            "Expose /forecast, /plan-options, /copilot-ask, /device/{id}/health, and POST /review "
            "(saving clinician Approve/Modify/Reject to doctor_reports). Drive the team's primary "
            "Mid-Week-2 gate: verify 1 complete patient journey runs end-to-end across all modules."
        ),
    },
    {
        "id": "W2-07",
        "week": 2,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Synchronized 50 Hz Human-Exoskeleton Session Playback",
        "effort": "1.5 days",
        "depends_on": "W1-04, W1-09",
        "inputs": "exo_replay_3d.html + 50 Hz hip/knee JSON from /sessions/{sid}/telemetry",
        "deliverable": "Synchronized human + exo kinematic animation with Play/Pause & speed slider",
        "explanation": (
            "Connect the procedural human lower-limb skeleton and exoskeleton rig to 50 Hz "
            "session telemetry streams so both human legs and exo joints move in lockstep, with "
            "Play/Pause, timeline scrubber, 0.25x–1x speed toggle, and live angle readouts."
        ),
    },
    {
        "id": "W2-08",
        "week": 2,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Color-Coded Asymmetry & Simulated Fault Highlighting on 3D Twin",
        "effort": "1 day",
        "depends_on": "W2-07",
        "inputs": "Synchronized 3D viewer + gait symmetry & device threshold flags",
        "deliverable": "Dynamic amber asymmetry glow & red actuator alert markers on 3D joints",
        "explanation": (
            "Highlight affected human/exo joints in amber during >15% left-right stance or ROM "
            "asymmetry and pulse the actuator hub red when simulated thermal/current thresholds "
            "trigger, synchronized with the playback timeline."
        ),
    },
    {
        "id": "W2-09",
        "week": 2,
        "owner": "M4 — Dashboard & Reports",
        "title": "Dashboard Tabs 1 & 2 — Patient Monitor, MCIDs & 80% Forecast Chart",
        "effort": "1.5 days",
        "depends_on": "W1-12, W2-05, W2-06",
        "inputs": "Live patient monitoring, MCID, forecast, and plan-comparison API payloads",
        "deliverable": "src/ui/tab_monitor.py + src/ui/tab_forecast.py with data-sufficiency badges",
        "explanation": (
            "Build Tab 1 (safety banners, speed/cadence/symmetry trends, MCID progress bars, "
            "provenance pills) and Tab 2 (Plotly fan chart comparing Current Plan vs. Candidate "
            "Plan B 80% credible bands, MCID target line, plateau marker, and data-sufficiency badge)."
        ),
    },
    {
        "id": "W2-10",
        "week": 2,
        "owner": "M5 — Maintenance & Offline",
        "title": "Actuator Thermal & Current Degradation Health Scorer",
        "effort": "1.5 days",
        "depends_on": "W1-04",
        "inputs": "data/simulated/actuator_degradation.csv, config/device_limits.yaml",
        "deliverable": "src/maintenance/actuator_health.py outputting 0–100% health & alerts",
        "explanation": (
            "Score actuator wear and overheating trends from operating hours, motor temperature, "
            "current draw, and vibration RMS against config/device_limits.yaml, clearly labeling "
            "simulated degradation thresholds vs. manufacturer-verified limits."
        ),
    },
    {
        "id": "W2-11",
        "week": 2,
        "owner": "M4 — Dashboard & Reports",
        "title": "Dashboard Tab 3 — Evidence Copilot & Clinician Sign-Off Workflow",
        "effort": "1.5 days",
        "depends_on": "W2-04, W2-06",
        "inputs": "plan_ranker, diagnosis_support, copilot-ask, and POST /review endpoints",
        "deliverable": "src/ui/tab_copilot.py with Q1/Q2 citations & Approve/Modify/Reject persistence",
        "explanation": (
            "Render gait decision-support observations, ranked FITT candidate cards with clickable "
            "Q1/Q2 citations, the literature Q&A prompt box, and clinician Approve / Modify / "
            "Reject controls with notes persisted to doctor_reports."
        ),
    },
    {
        "id": "W2-12",
        "week": 2,
        "owner": "M5 — Maintenance & Offline",
        "title": "Dashboard Tab 4 — Device Health & Predictive Maintenance View",
        "effort": "1.5 days",
        "depends_on": "W1-10, W2-10, W2-06",
        "inputs": "bearing_classifier.py, actuator_health.py, GET /device/{id}/health",
        "deliverable": "src/ui/tab_maintenance.py with clear benchmark & demo-threshold disclaimers",
        "explanation": (
            "Display joint actuator health scores (0–100%), thermal/current time series, bearing "
            "FFT spectrum and fault class (explicitly badged as CWRU Transferable Bearing "
            "Benchmark), and recommended preventive inspection actions."
        ),
    },
    # ==================== WEEK 3 (12 TASKS: 2 PER MEMBER) ====================
    {
        "id": "W3-01",
        "week": 3,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Embed Synchronized Human+Exo 3D Replay Inside Dashboard Tab 1",
        "effort": "1.5 days",
        "depends_on": "W2-08, W2-09",
        "inputs": "exo_replay_3d.html, tab_monitor.py",
        "deliverable": "Embedded Streamlit 3D human+exo twin synced to patient & session dropdowns",
        "explanation": (
            "Embed the Three.js human+exoskeleton viewer seamlessly in Tab 1 so selecting any "
            "showcase patient or session immediately loads the matching 50 Hz kinematics, gait "
            "metrics, provenance badge, and joint highlight states."
        ),
    },
    {
        "id": "W3-02",
        "week": 3,
        "owner": "M4 — Dashboard & Reports",
        "title": "1-Page Clinical Session PDF Report Exporter",
        "effort": "1.5 days",
        "depends_on": "W2-09, W2-11",
        "inputs": "Session gait summary, MCIDs, 80% forecast + data quality, clinician sign-off",
        "deliverable": "src/reports/pdf_export.py + 'Export 1-Page Clinical PDF' button",
        "explanation": (
            "Generate a clean 1-page ReportLab PDF summarizing patient profile, data provenance, "
            "session gait & asymmetry metrics, 80% forecast band with data-sufficiency note, the "
            "physiotherapist's approved/modified plan, cited Q1/Q2 DOIs, and CDS disclaimer."
        ),
    },
    {
        "id": "W3-03",
        "week": 3,
        "owner": "M2 — Forecasting & Priors",
        "title": "'Identical Baseline, Divergent Response' Personalization Proof",
        "effort": "1 day",
        "depends_on": "W1-11, W2-01, W2-02",
        "inputs": "Showcase Cases A & B (identical initial profiles, divergent session histories)",
        "deliverable": "Side-by-side UI comparison view + automated personalization proof script",
        "explanation": (
            "Demonstrate side-by-side how two patients with identical initial injury profiles "
            "begin with the same Q1 literature prior at Session 1, then diverge in 80% forecast "
            "trajectories and top-ranked FITT adjustments purely from their own subsequent sessions."
        ),
    },
    {
        "id": "W3-04",
        "week": 3,
        "owner": "M6 — Backend & Integration",
        "title": "Automated Zero-Leakage Patient Isolation Security Audit",
        "effort": "1.5 days",
        "depends_on": "W1-02, W2-01, W2-02",
        "inputs": "db.py, forecaster.py, plan_ranker.py across all 60 patient profiles",
        "deliverable": "tests/test_patient_isolation.py + isolation audit table in evaluation_metrics.md",
        "explanation": (
            "Run an automated perturbation audit that modifies or wipes Patient A's records and "
            "asserts bitwise-identical (0.000000 delta) forecasts, plan rankings, and DB rows "
            "for all other patients—proving strict patient-level isolation."
        ),
    },
    {
        "id": "W3-05",
        "week": 3,
        "owner": "M2 — Forecasting & Priors",
        "title": "Forecast Calibration & Stratified Error Engineering Benchmark",
        "effort": "2 days",
        "depends_on": "W2-01",
        "inputs": "30 multi-session longitudinal patients (SIM_P001..SIM_P030 × 16 sessions)",
        "deliverable": "scripts/evaluate_forecaster.py + calibration plot & MAE tables in evaluation_metrics.md",
        "explanation": (
            "Run leave-future-out validation (fit on 1..k, predict k+1..16 per patient). Save an "
            "empirical 80% interval calibration plot, coverage %, and MAE stratified separately "
            "by Stroke vs. SCI and by outcome (10MWT, 6MWT, BBS) plus explicit model limitations "
            "into docs/evaluation_metrics.md."
        ),
    },
    {
        "id": "W3-06",
        "week": 3,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "20-Question RAG Citation Grounding & Zero-Hallucination Audit",
        "effort": "1.5 days",
        "depends_on": "W2-04",
        "inputs": "20 Stroke & SCI clinical test questions, research_documents table",
        "deliverable": "tests/test_rag_citations.py + citation audit section in evaluation_metrics.md",
        "explanation": (
            "Verify automatically across 20 clinical prompts that 100% of cited DOIs exist in "
            "research_documents, match Q1/Q2 or guideline sources, accurately reflect passage "
            "content, and never issue autonomous diagnoses."
        ),
    },
    {
        "id": "W3-07",
        "week": 3,
        "owner": "M3 — 3D Twin & Gait",
        "title": "Drop-In Real Cosmos Bionics CSV/JSON Session Log Importer",
        "effort": "1 day",
        "depends_on": "W1-02, W1-07",
        "inputs": "Configurable column-mapping YAML + file upload handler",
        "deliverable": "scripts/import_cosmos_log.py + 'Import Cosmos Log' UI uploader",
        "explanation": (
            "Allow importing an external Cosmos exoskeleton CSV/JSON log via column-mapping config "
            "so if Dr. Mina provides an anonymised device recording, it loads as "
            "provenance='measured' and animates the human+exo twin immediately."
        ),
    },
    {
        "id": "W3-08",
        "week": 3,
        "owner": "M1 — Clinical Rules & RAG",
        "title": "1-Page Regulatory, Safety, Provenance & Privacy Brief",
        "effort": "1 day",
        "depends_on": "W1-05",
        "inputs": "Cosmos ISO 13485 context, safety_contraindications.json, device_limits.yaml",
        "deliverable": "docs/regulatory_and_privacy.md",
        "explanation": (
            "Document how the prototype aligns with Cosmos Bionics' ISO 13485 quality framework: "
            "IEC 62304 CDS positioning, ISO 14971 top 5 hazards, Egypt Data Protection Law "
            "151/2020 isolation, and transparent separation of measured data, simulated demo "
            "thresholds, and CWRU benchmarks."
        ),
    },
    {
        "id": "W3-09",
        "week": 3,
        "owner": "M5 — Maintenance & Offline",
        "title": "Maintenance Benchmark Report & 100% Offline Demo Launcher",
        "effort": "1.5 days",
        "depends_on": "W1-10, W2-10, W3-01",
        "inputs": "bearing_classifier.py, full FastAPI + Streamlit + local Three.js/Plotly assets",
        "deliverable": "CWRU metrics in evaluation_metrics.md + offline ./run_demo.sh launcher",
        "explanation": (
            "Record CWRU bearing classification accuracy/confusion matrix (explicitly labeled as "
            "benchmark results + transfer limitations) in docs/evaluation_metrics.md, and bundle "
            "all JS assets, indexes, and cached responses so ./run_demo.sh runs with Wi-Fi off."
        ),
    },
    {
        "id": "W3-10",
        "week": 3,
        "owner": "M5 — Maintenance & Offline",
        "title": "End-to-End Bug Bash, Provenance Check & UI Polish",
        "effort": "1.5 days",
        "depends_on": "W3-01, W3-02, W3-03",
        "inputs": "All 4 showcase cases (A, B, C, D) across all 4 dashboard tabs",
        "deliverable": "Zero-crash walkthrough & consistent provenance/unit/quality badges",
        "explanation": (
            "Co-lead full team integration testing across all 4 showcase cases: verify every "
            "chart, 3D replay, PDF export, provenance pill, data-sufficiency indicator, and "
            "offline fallback runs smoothly with sub-second responsiveness."
        ),
    },
    {
        "id": "W3-11",
        "week": 3,
        "owner": "M4 — Dashboard & Reports",
        "title": "Record 3-Minute Narrated Backup Demo Video",
        "effort": "1.5 days",
        "depends_on": "W3-09, W3-10",
        "inputs": "Offline-hardened demo + 4 documented showcase cases",
        "deliverable": "docs/demo_backup.mp4 demonstrating the complete end-to-end clinical journey",
        "explanation": (
            "Screen-record a crisp 3-minute walkthrough covering: Stroke Case A monitoring & "
            "human+exo 3D replay -> 80% forecast & cited FITT approval -> Case B identical-"
            "baseline divergence proof -> Case D real measured Zenodo IMU gait -> device health "
            "tab -> 1-page PDF report."
        ),
    },
    {
        "id": "W3-12",
        "week": 3,
        "owner": "M6 — Backend & Integration",
        "title": "Final Pitch Deck, Evaluation Figures & Dr. Mina Q&A Defense Sheet",
        "effort": "1.5 days",
        "depends_on": "W3-04, W3-05, W3-06, W3-08, W3-09",
        "inputs": "docs/evaluation_metrics.md figures, regulatory brief, live demo",
        "deliverable": "Final presentation slides + 1-page technical Q&A sheet for all 6 members",
        "explanation": (
            "Assemble the final slides featuring selected calibration, isolation-proof, citation-"
            "audit, and CWRU-benchmark figures from docs/evaluation_metrics.md, explicit "
            "scientific limitations, and a concise Q&A defense sheet for Dr. Mina's review."
        ),
    },
]


def write_markdown(out_path: Path) -> None:
    lines = [
        "# Cosmos Bionics Digital Twin — Finalized 3-Week Execution Plan (v2)",
        "",
        "## 1. Verified Repository Baseline (On-Disk Audit)",
        "",
        "All data assets in `/home/mohamed-yasser/workspace/projects/exo-digital-twin` are **verified on disk**:",
        "- **`data/exo_digital_twin.db` (9 tables):** `60` patient profiles, `500` rehab sessions, `90` clinical assessments, `40` real Zenodo foot-IMU & PhysioNet plantar-pressure gait records, `2,400` 50 Hz exoskeleton telemetry rows, `461` maintenance events, and `4,456` 2016–2026 Q1/Q2 papers.",
        "- **`papers/` & `knowledge/`:** `614` open-access full-text XMLs, `evidence_table.csv` (`624` high-evidence rows), `clinical_assessments_manual.json` (10 outcome scales + MCIDs/MDCs), and `safety_contraindications.json` (5 contraindications + 5 automated warning flags).",
        "- **`data/patients/` & `data/raw/`:** `30` isolated longitudinal patient directories (`SIM_P001..SIM_P030`, 16 sessions each), `150` Zenodo stroke IMU files, `43` PhysioNet gait files, and `161` CWRU bearing `.mat` files (teammates cloning from Git pull CWRU via the 1-line command in `README.md`).",
        "",
        "---",
        "",
        "## 2. Hybrid 6-Member Module Ownership & Week-1 Minimum Deliverables",
        "",
        "- **Balanced Ownership + Flexible Assist:** Each member is the primary owner of **1 module (6 tasks total: 2 tasks/week)**. Members pull cross-module tasks **only after** their own **Week-1 Minimum Deliverable** is working and tested.",
        "- **North-Star Integration Gate (Mid-Week 2):** Before polishing secondary views, **one complete patient journey** must run end-to-end (`Session data -> Gait analysis -> Bayesian 80% forecast -> Cited FITT recommendation -> Human+Exo 3D replay -> Clinician sign-off & report`).",
        "",
        "| Member & Role | Primary Tasks (6 Each: 2/wk) | Week-1 Minimum Deliverable (Mandatory Gate) | Key Scope & Scientific Guardrail |",
        "|---|---|---|---|",
    ]
    for m in MEMBERS:
        lines.append(
            f"| **{m['name']}** | `{m['tasks']}` | {m['w1_min']} | {m['guardrail']} |"
        )

    lines += [
        "",
        "## 3. Non-Negotiable Scientific & Engineering Safeguards",
        "",
        "1. **Data Availability != Data Suitability (`W1-11`):** Verify completeness and repeated-measure suitability first; only multi-session trajectories enter longitudinal forecast calibration, while 1–2 visit Zenodo/PhysioNet records validate real-sensor gait processing.",
        "2. **Stratified Priors & Fixed FITT Catalog (`W1-03`, `W2-02`):** Never pool Stroke and SCI or mix outcome scales; preserve primary-RCT sample sizes/SDs; rank only pre-validated guideline FITT options (never LLM-invented plans); show a **data-sufficiency indicator** on every forecast.",
        "3. **Benchmarks & Demo Thresholds != OEM Validation (`W1-04`, `W1-10`, `W3-09`):** Label CWRU results as a *transferable bearing benchmark* and keep `65 C` / peak current in `config/device_limits.yaml` as *simulated demo thresholds* until Cosmos Bionics supplies OEM limits.",
        "4. **Engineering Evaluation Artifacts (`docs/evaluation_metrics.md`):** Store empirical 80% interval calibration plots, stratified MAE by condition/outcome, RAG citation audit, zero-leakage patient-isolation test results, CWRU benchmark metrics, and explicit limitations for technical defense.",
        "",
    ]

    for wk in (1, 2, 3):
        meta = WEEKS_META[wk]
        wk_tasks = [t for t in TASKS if t["week"] == wk]
        lines += [
            "---",
            "",
            f"## {meta['title']}",
            "",
            f"> **{meta['goal']}**",
            "",
            "| ID | Owner | Effort | Task | Depends On | Deliverable |",
            "|---|---|---|---|---|---|",
        ]
        for t in wk_tasks:
            lines.append(
                f"| **{t['id']}** | {t['owner']} | {t['effort']} | {t['title']} | `{t['depends_on']}` | {t['deliverable']} |"
            )
        lines.append("")
        lines.append(f"### Week {wk} — Detailed Task Explanations")
        lines.append("")
        for t in wk_tasks:
            lines += [
                f"#### {t['id']} [{t['owner']}]: {t['title']} ({t['effort']})",
                f"- **Depends on:** `{t['depends_on']}`",
                f"- **Inputs:** `{t['inputs']}`",
                f"- **Deliverable (Done When):** {t['deliverable']}",
                f"- **Brief Explanation:** {t['explanation']}",
                "",
            ]

    out_path.write_text("\n".join(lines), encoding="utf-8")


def write_csv(out_path: Path) -> None:
    fields = [
        "task_id",
        "week",
        "primary_owner",
        "title",
        "effort",
        "depends_on",
        "inputs",
        "deliverable",
        "brief_explanation",
        "status",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for t in TASKS:
            writer.writerow(
                {
                    "task_id": t["id"],
                    "week": f"Week {t['week']}",
                    "primary_owner": t["owner"],
                    "title": t["title"],
                    "effort": t["effort"],
                    "depends_on": t["depends_on"],
                    "inputs": t["inputs"],
                    "deliverable": t["deliverable"],
                    "brief_explanation": t["explanation"],
                    "status": "Todo",
                }
            )


def _draw_footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(colors.HexColor("#D5D8DC"))
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 12 * mm, A4[0] - 15 * mm, 12 * mm)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#566573"))
    canvas.drawString(
        15 * mm,
        7.5 * mm,
        "Cosmos Bionics Exoskeleton Digital Twin & AI Copilot — Finalized 3-Week Plan (v2: Hybrid 6-Member Ownership)",
    )
    canvas.drawRightString(A4[0] - 15 * mm, 7.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def write_pdf(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Cosmos Bionics Digital Twin — Finalized 3-Week Execution Plan (v2)",
        author="Cosmos Bionics Digital Twin Team",
    )
    usable_w = A4[0] - 30 * mm
    styles = getSampleStyleSheet()

    s_title = ParagraphStyle(
        "DocTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=16.5,
        leading=20.5,
        textColor=colors.white,
        alignment=0,
        spaceAfter=2,
    )
    s_subtitle = ParagraphStyle(
        "DocSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.2,
        leading=12.8,
        textColor=colors.HexColor("#D6EAF8"),
    )
    s_h2 = ParagraphStyle(
        "SecH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.2,
        leading=14,
        textColor=colors.HexColor("#1B2631"),
        spaceBefore=6,
        spaceAfter=3,
    )
    s_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.4,
        leading=11.5,
        textColor=colors.HexColor("#212F3D"),
        spaceAfter=2.5,
    )
    s_bullet = ParagraphStyle(
        "BulletItem",
        parent=s_body,
        leftIndent=10,
        bulletIndent=2,
        spaceAfter=2,
    )
    s_wk_banner = ParagraphStyle(
        "WkBanner",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=15.5,
        textColor=colors.white,
        spaceAfter=0,
    )
    s_wk_goal = ParagraphStyle(
        "WkGoal",
        parent=s_body,
        fontSize=8.4,
        leading=11.5,
        textColor=colors.HexColor("#1C2833"),
    )
    s_tbl_hdr = ParagraphStyle(
        "TblHdr",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=7.6,
        leading=9.6,
        textColor=colors.white,
    )
    s_tbl_cell = ParagraphStyle(
        "TblCell",
        parent=s_body,
        fontSize=7.4,
        leading=9.8,
        spaceAfter=0,
    )
    s_card_title = ParagraphStyle(
        "CardTitle",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=9.2,
        leading=12,
        textColor=colors.HexColor("#1B2631"),
        spaceAfter=0,
    )
    s_card_badge = ParagraphStyle(
        "CardBadge",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=7.6,
        leading=10,
        alignment=2,
        textColor=colors.HexColor("#1B4F72"),
        spaceAfter=0,
    )
    s_card_meta = ParagraphStyle(
        "CardMeta",
        parent=s_body,
        fontSize=7.8,
        leading=10.5,
        textColor=colors.HexColor("#34495E"),
        spaceAfter=1.5,
    )
    s_card_desc = ParagraphStyle(
        "CardDesc",
        parent=s_body,
        fontSize=8.3,
        leading=11.4,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=0,
    )

    story = []

    # Hero Box
    hero = Table(
        [
            [
                Paragraph(
                    "Cosmos Bionics Exoskeleton Digital Twin &amp; AI Copilot (v2 Final)",
                    s_title,
                )
            ],
            [
                Paragraph(
                    "3-Week Prototype Execution Plan — Hybrid 6-Member Module Ownership + 36 Bite-Sized Tasks (2 Tasks/Member/Week)",
                    s_subtitle,
                )
            ],
        ],
        colWidths=[usable_w],
    )
    hero.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#154360")),
                ("TOPPADDING", (0, 0), (-1, 0), 9),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 9),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ]
        )
    )
    story.append(hero)
    story.append(Spacer(1, 3.5 * mm))

    # Section 1: Verified On-Disk Baseline
    story.append(Paragraph("1. Verified On-Disk Repository Baseline (Audited Before Sprint Start)", s_h2))
    bullets_done = [
        "<b>SQLite Database (data/exo_digital_twin.db — 9 Tables):</b> Verified 60 patients, 500 sessions, 90 assessments, 40 real Zenodo foot-IMU &amp; PhysioNet gait records, 2,400 50 Hz telemetry rows, 461 maintenance records, and 4,456 Q1/Q2 papers with strict provenance columns.",
        "<b>Knowledge Base &amp; Raw Files Verified on Disk:</b> 614 OA full-text XMLs, <i>evidence_table.csv</i> (624 rows), <i>clinical_assessments_manual.json</i> (10 scales + MCIDs), <i>safety_contraindications.json</i>, 30 isolated patient folders, 150 Zenodo files, 43 PhysioNet files, and 161 CWRU bearing <i>.mat</i> files.",
    ]
    for b in bullets_done:
        story.append(Paragraph(f"&bull; {b}", s_bullet))

    # Section 2: Hybrid 6-Member Ownership & Week-1 Gate Table
    story.append(Paragraph("2. Hybrid 6-Member Ownership &amp; Mandatory Week-1 Minimum Deliverables", s_h2))
    story.append(
        Paragraph(
            "Each member owns <b>one module (6 tasks: 2 per week)</b>. Members pull cross-module tasks <b>only after</b> their own Week-1 Minimum Deliverable works standalone. <b>Mid-Week-2 North-Star Milestone:</b> run <b>one complete patient journey end-to-end</b> across all 6 modules before polishing secondary views.",
            s_body,
        )
    )

    m_rows = [
        [
            Paragraph("Module Owner", s_tbl_hdr),
            Paragraph("Assigned Tasks (6)", s_tbl_hdr),
            Paragraph("Week-1 Minimum Deliverable Gate", s_tbl_hdr),
            Paragraph("Key Scope &amp; Scientific Guardrail", s_tbl_hdr),
        ]
    ]
    for m in MEMBERS:
        m_rows.append(
            [
                Paragraph(f"<b>{escape(m['name'])}</b>", s_tbl_cell),
                Paragraph(escape(m["tasks"]), s_tbl_cell),
                Paragraph(escape(m["w1_min"]), s_tbl_cell),
                Paragraph(escape(m["guardrail"]), s_tbl_cell),
            ]
        )
    m_tbl = Table(
        m_rows,
        colWidths=[40 * mm, 29 * mm, 55 * mm, usable_w - 124 * mm],
        repeatRows=1,
    )
    m_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B4F72")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F7")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D8DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(m_tbl)
    story.append(Spacer(1, 2 * mm))

    # Section 3: Scientific & Integration Guardrails
    story.append(Paragraph("3. Core Scientific, Clinical &amp; Engineering Guardrails", s_h2))
    guardrails = [
        "<b>Data Suitability &amp; Provenance:</b> Audit completeness first (W1-11)—use multi-session cohorts for trajectory calibration and 1–2 visit Zenodo/PhysioNet records for real-sensor gait validation. Display provenance &amp; data-sufficiency badges on every forecast.",
        "<b>Stratified Priors &amp; Fixed FITT Catalog:</b> Never pool Stroke with SCI or mix outcome scales; preserve primary-RCT sample sizes/SDs (W1-03); rank only pre-validated guideline FITT templates filtered by safety rules—never LLM-invented regimens (W2-02).",
        "<b>Honest Hardware Framing &amp; Technical Defense:</b> Frame CWRU as a transferable bearing benchmark and keep 65 C / current in <i>config/device_limits.yaml</i> as simulated demo thresholds until Cosmos OEM specs are supplied. Store calibration, stratified MAE, citation audit, isolation proof, CWRU metrics, and limitations in <i>docs/evaluation_metrics.md</i>.",
    ]
    for g in guardrails:
        story.append(Paragraph(f"&bull; {g}", s_bullet))

    # Weekly sections
    for wk in (1, 2, 3):
        story.append(PageBreak())
        meta = WEEKS_META[wk]
        accent = colors.HexColor(meta["accent"])
        bg = colors.HexColor(meta["bg"])
        wk_tasks = [t for t in TASKS if t["week"] == wk]

        banner = Table(
            [
                [Paragraph(escape(meta["title"]), s_wk_banner)],
                [Paragraph(f"<b>Week {wk} Plan:</b> {escape(meta['goal'])}", s_wk_goal)],
            ],
            colWidths=[usable_w],
        )
        banner.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (0, 0), accent),
                    ("BACKGROUND", (0, 1), (0, 1), bg),
                    ("BOX", (0, 0), (-1, -1), 0.8, accent),
                    ("TOPPADDING", (0, 0), (-1, -1), 5.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 9),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.append(banner)
        story.append(Spacer(1, 3.5 * mm))

        # Summary Table
        tbl_rows = [
            [
                Paragraph("ID", s_tbl_hdr),
                Paragraph("Owner", s_tbl_hdr),
                Paragraph("Effort", s_tbl_hdr),
                Paragraph("Task Title", s_tbl_hdr),
                Paragraph("Depends", s_tbl_hdr),
                Paragraph("Key Deliverable", s_tbl_hdr),
            ]
        ]
        for t in wk_tasks:
            short_owner = t["owner"].split("—")[0].strip()
            tbl_rows.append(
                [
                    Paragraph(f"<b>{escape(t['id'])}</b>", s_tbl_cell),
                    Paragraph(f"<b>{escape(short_owner)}</b>", s_tbl_cell),
                    Paragraph(escape(t["effort"]), s_tbl_cell),
                    Paragraph(escape(t["title"]), s_tbl_cell),
                    Paragraph(escape(t["depends_on"]), s_tbl_cell),
                    Paragraph(escape(t["deliverable"]), s_tbl_cell),
                ]
            )

        summary_tbl = Table(
            tbl_rows,
            colWidths=[13 * mm, 12 * mm, 14 * mm, 53 * mm, 25 * mm, usable_w - 117 * mm],
            repeatRows=1,
        )
        summary_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), accent),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8F9F9")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D8DC")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 3.5),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        story.append(summary_tbl)
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(f"Week {wk} — Task Cards &amp; Brief Explanations", s_h2))
        story.append(Spacer(1, 1 * mm))

        for t in wk_tasks:
            badge_style = ParagraphStyle(
                f"Badge_{t['id']}",
                parent=s_card_badge,
                textColor=accent,
            )
            hdr_row = Table(
                [
                    [
                        Paragraph(f"{escape(t['id'])} — {escape(t['title'])}", s_card_title),
                        Paragraph(
                            f"{escape(t['owner'])}  |  {escape(t['effort'])}  |  Dep: {escape(t['depends_on'])}",
                            badge_style,
                        ),
                    ]
                ],
                colWidths=[usable_w * 0.57 - 6 * mm, usable_w * 0.43 - 2 * mm],
            )
            hdr_row.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                    ]
                )
            )

            card = Table(
                [
                    [hdr_row],
                    [
                        Paragraph(
                            f"<b>Inputs:</b> {escape(t['inputs'])}<br/>"
                            f"<b>Deliverable (Done When):</b> {escape(t['deliverable'])}",
                            s_card_meta,
                        )
                    ],
                    [Paragraph(escape(t["explanation"]), s_card_desc)],
                ],
                colWidths=[usable_w],
            )
            card.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), bg),
                        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#AEB6BF")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, accent),
                        ("LINEBELOW", (0, 0), (-1, 0), 0.4, colors.HexColor("#D5D8DC")),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.append(KeepTogether([card, Spacer(1, 2.8 * mm)]))

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)


def main() -> None:
    md_path = PROJECT_ROOT / "TASKS_3_WEEKS.md"
    csv_path = PROJECT_ROOT / "TASKS_3_WEEKS.csv"
    pdf_path = PROJECT_ROOT / "Cosmos_Bionics_Digital_Twin_3_Week_Task_Plan.pdf"

    write_markdown(md_path)
    write_csv(csv_path)
    write_pdf(pdf_path)

    print(f"Wrote: {md_path} ({md_path.stat().st_size:,} bytes)")
    print(f"Wrote: {csv_path} ({csv_path.stat().st_size:,} bytes)")
    print(f"Wrote: {pdf_path} ({pdf_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
