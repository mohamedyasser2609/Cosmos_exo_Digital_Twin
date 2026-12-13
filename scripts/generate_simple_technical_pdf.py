#!/usr/bin/env python3
"""
Generate a Simplified, Clear Technical Edition of the 3-Week Member Plan:
  Cosmos_Bionics_Digital_Twin_Simple_Technical_Guide.pdf

Keeps both previous PDFs untouched:
  - Cosmos_Bionics_Digital_Twin_3_Week_Task_Plan.pdf
  - Cosmos_Bionics_Digital_Twin_Member_Task_Plan.pdf

Designed to be crystal-clear and easy to read while preserving all essential
technical terms and clearly explaining each member's end-to-end technical process.
"""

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

MEMBERS_SIMPLE = [
    {
        "id": "M1",
        "name": "Member 1 — Clinical Safety Rules & Research RAG Copilot",
        "accent": "#1B4F72",
        "bg": "#EBF5FB",
        "plain_role": (
            "You build the medical safety guardrail and the research Q&A assistant so every "
            "clinical warning and physiotherapy explanation is backed by real Q1/Q2 research papers."
        ),
        "tech_process": (
            "JATS XML & Abstract Parsing -> Text Chunking -> Offline BM25 / Hybrid Retrieval Index "
            "-> Rule-Based Safety Filtering (Contraindications & Flags) -> Grounded LLM Answer with DOI Citations"
        ),
        "tech_terms": (
            "RAG (Retrieval-Augmented Generation), BM25 / TF-IDF, JATS XML, Contraindications, "
            "Modified Ashworth Scale (MAS), Citation Grounding, IEC 62304 / ISO 14971"
        ),
        "w1_checkpoint": "Type a clinical question offline and get back a relevant Q1/Q2 paper passage with its real DOI.",
        "tasks": [
            {
                "id": "W1-05",
                "week": 1,
                "effort": "1.5 days",
                "depends": "None",
                "title": "Clinical Safety & Warning-Flag Rule Engine",
                "goal": "Automatically block unsafe exoskeleton therapy suggestions and raise warnings when a patient or motor enters a risky state.",
                "process": (
                    "Read our JSON safety rules and device threshold config -> run deterministic if/then checks on "
                    "patient vitals, spasticity (MAS >= 3), gait asymmetry (>15%), fatigue (>15% speed drop), and "
                    "motor temperature -> output structured warning/critical alerts."
                ),
                "done_when": "All 5 absolute contraindications and 5 warning flags trigger accurately in automated unit tests.",
            },
            {
                "id": "W1-08",
                "week": 1,
                "effort": "2 days",
                "depends": "None",
                "title": "Research Paper Chunker & Offline Search Index",
                "goal": "Make our 4,456 Q1/Q2 papers and 614 full-text XML articles searchable locally without needing internet.",
                "process": (
                    "Parse JATS XML sections (Methods, Results, Discussion) and abstracts -> split into ~400-word "
                    "overlapping chunks tagged with DOI, journal quartile (Q1/Q2), and condition -> build a local "
                    "BM25 / TF-IDF retrieval index."
                ),
                "done_when": "A query returns the top-5 matching Q1/Q2 passages with their titles, quartiles, and DOIs in under 0.5 s.",
            },
            {
                "id": "W2-03",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-07, W1-08",
                "title": "Gait Anomaly to Clinical Observation Mapper",
                "goal": "Translate raw gait problems (like low knee bend or uneven stance time) into clear clinical notes backed by papers.",
                "process": (
                    "Boost clinical guidelines and meta-analyses in search ranking -> match detected gait anomalies "
                    "(e.g., reduced swing knee ROM, >15% stance asymmetry, slow Timed Up and Go) to likely movement "
                    "patterns (stiff-knee gait, circumduction) -> attach supporting Q1 DOIs."
                ),
                "done_when": "Given a patient's gait metrics, it outputs clear decision-support observations with real Q1 references.",
            },
            {
                "id": "W2-04",
                "week": 2,
                "effort": "2 days",
                "depends": "W1-08, W2-03",
                "title": "Grounded Physiotherapy Q&A Copilot (With Offline Fallback)",
                "goal": "Let the physiotherapist ask clinical questions in natural language and receive strictly cited answers.",
                "process": (
                    "Retrieve top Q1/Q2 passages -> feed passages + patient context into an LLM prompt (local Ollama "
                    "or API, with cached/template fallback when Wi-Fi is off) -> enforce strict citation grounding "
                    "so the model never invents references or gives autonomous medical orders."
                ),
                "done_when": "Answers physiotherapy questions clearly, cites valid DOIs, and still works when Wi-Fi is turned off.",
            },
            {
                "id": "W3-06",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W2-04",
                "title": "20-Question Citation & Zero-Hallucination Audit",
                "goal": "Prove mathematically for our technical defense that the AI copilot does not hallucinate fake papers.",
                "process": (
                    "Run 20 standard Stroke and SCI rehab questions through the RAG copilot -> automatically cross-check "
                    "every returned DOI against our SQLite research_documents table -> log citation accuracy to our "
                    "engineering evaluation report."
                ),
                "done_when": "100% of cited DOIs exist in our Q1/Q2 database and audit results are saved in docs/evaluation_metrics.md.",
            },
            {
                "id": "W3-08",
                "week": 3,
                "effort": "1 day",
                "depends": "W1-05",
                "title": "1-Page Medical Safety, Regulatory & Privacy Summary",
                "goal": "Show Cosmos Bionics how our prototype fits medical-device standards and Egyptian data privacy rules.",
                "process": (
                    "Summarize how our Clinical Decision Support design aligns with Cosmos's ISO 13485 framework, "
                    "IEC 62304 software safety, ISO 14971 top-5 hazard mitigations, Egypt Data Protection Law 151/2020, "
                    "and honest labeling of simulated thresholds vs. real data."
                ),
                "done_when": "A clear 1-page markdown brief (docs/regulatory_and_privacy.md) is reviewed and ready for Q&A.",
            },
        ],
    },
    {
        "id": "M2",
        "name": "Member 2 — Patient Recovery Forecasting & Therapy Plan Ranking",
        "accent": "#117864",
        "bg": "#E8F8F5",
        "plain_role": (
            "You build the personalized math engine that estimates a patient's recovery range and "
            "compares therapy options—starting from published research and updating using ONLY that one patient's sessions."
        ),
        "tech_process": (
            "Stratified Literature Priors (Mean/SD) -> MCID Clinical Scoring -> Per-Patient Bayesian "
            "Updating (80% Credible Interval) -> Data-Sufficiency Badge -> Safe FITT Plan Ranking"
        ),
        "tech_terms": (
            "Bayesian Prior & Posterior, 80% Credible Interval, MCID (Minimum Clinically Important Difference), "
            "10MWT / 6MWT / Berg Balance (BBS), FITT Dosage, Calibration & Leave-Future-Out Validation"
        ),
        "w1_checkpoint": "Generate a baseline 80% recovery interval from stratified Q1/Q2 literature priors for 10MWT, 6MWT, and BBS.",
        "tasks": [
            {
                "id": "W1-03",
                "week": 1,
                "effort": "2 days",
                "depends": "None",
                "title": "Extract Stratified Numeric Priors from Q1/Q2 Papers",
                "goal": "Turn published Stroke and SCI clinical trial results into clean starting numbers (priors) for our forecaster.",
                "process": (
                    "Extract baseline-to-post gains (mean, standard deviation, sample size n, DOI) from our full-text "
                    "XMLs and evidence table for 3 metrics only: 10MWT speed, 6MWT distance, and BBS balance -> keep "
                    "Stroke and SCI strictly separate and group by chronicity and therapy dosage."
                ),
                "done_when": "knowledge/priors_clean.json has verified, non-pooled numeric priors without double-counting studies.",
            },
            {
                "id": "W1-06",
                "week": 1,
                "effort": "1.5 days",
                "depends": "W1-03",
                "title": "MCID Clinical Progress Scorer & Baseline Interval Prototype",
                "goal": "Measure whether a patient's improvement is clinically meaningful and output a Week-1 starting forecast band.",
                "process": (
                    "Compare a patient's score changes against published MCID cutoffs and ambulation tiers (household "
                    "vs. community walker) -> generate the initial prior-based 80% uncertainty range for their condition."
                ),
                "done_when": "Given a patient profile, the code returns MCID status plus an initial 80% baseline forecast range.",
            },
            {
                "id": "W2-01",
                "week": 2,
                "effort": "2 days",
                "depends": "W1-02, W1-03, W1-06",
                "title": "Per-Patient Bayesian Forecaster & Data-Sufficiency Badge",
                "goal": "Narrow and adapt the patient's 4-to-8-week recovery curve after each session without touching any other patient's data.",
                "process": (
                    "Start from the stratified literature prior -> apply sequential Bayesian / Gaussian updating using "
                    "ONLY that single patient's session history -> output mean + 80% credible bounds + a data-quality "
                    "label (e.g., '<=2 sessions: Prior-dominated' vs. '>=6 sessions: Patient-calibrated')."
                ),
                "done_when": "Forecasts save cleanly to model_predictions with an 80% band that adapts as sessions are added.",
            },
            {
                "id": "W2-02",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-05, W2-01",
                "title": "Fixed-Catalog FITT Therapy Plan Comparator",
                "goal": "Compare 2–3 safe, guideline-backed therapy adjustments so the physiotherapist can see expected trade-offs.",
                "process": (
                    "Define a fixed catalog of 6 pre-validated FITT adjustments from clinical guidelines (e.g., shorter "
                    "bouts with rest for fatigue, added balance work, assist taper) -> filter out unsafe options via "
                    "M1's safety rules -> project 80% outcome ranges and rank transparently (never LLM-invented plans)."
                ),
                "done_when": "Returns top-ranked safe therapy options with projected 80% ranges and supporting Q1 DOIs.",
            },
            {
                "id": "W3-03",
                "week": 3,
                "effort": "1 day",
                "depends": "W1-11, W2-01, W2-02",
                "title": "'Same Injury, Different Response' Personalization Proof",
                "goal": "Directly answer Dr. Mina's challenge by proving two identical-baseline patients get personalized trajectories.",
                "process": (
                    "Run Showcase Patient A (steady responder) and Patient B (same initial injury, plateaus/fatigues) -> "
                    "show they share the exact same literature prior at Session 1, then diverge in 80% forecasts and "
                    "recommended FITT plans purely from their own sessions."
                ),
                "done_when": "Automated script and UI comparison dataset clearly show Session-1 match and Session-8 divergence.",
            },
            {
                "id": "W3-05",
                "week": 3,
                "effort": "2 days",
                "depends": "W2-01",
                "title": "Forecast Calibration & Stratified Error Benchmark",
                "goal": "Prove our 80% forecast bands actually contain real future outcomes ~80% of the time.",
                "process": (
                    "Run leave-future-out testing on our 30 longitudinal patients (fit on sessions 1..k, test on k+1..16) "
                    "-> compute empirical 80% interval coverage (calibration curve) and Mean Absolute Error (MAE) "
                    "separately for Stroke vs. SCI and 10MWT / 6MWT / BBS."
                ),
                "done_when": "Calibration plot, stratified MAE tables, and model limitations are saved in docs/evaluation_metrics.md.",
            },
        ],
    },
    {
        "id": "M3",
        "name": "Member 3 — 3D Human+Exoskeleton Twin & Gait Signal Processing",
        "accent": "#7D3C98",
        "bg": "#F5EEF8",
        "plain_role": (
            "You turn raw 50 Hz movement waveforms into clean gait metrics AND animate a lightweight "
            "3D human-leg + exoskeleton viewer that visually highlights gait asymmetry and motor alerts."
        ),
        "tech_process": (
            "50 Hz Joint-Angle & Foot-Pressure Streams -> Step Segmentation -> Spatiotemporal Gait Metrics "
            "-> Procedural Three.js Human + Exoskeleton Kinematics -> Color-Coded Fault/Asymmetry Replay"
        ),
        "tech_terms": (
            "50 Hz Telemetry, Gait Cycle Segmentation (Heel-Strike), Cadence, Stance/Swing Ratio, "
            "Symmetry Index, Three.js Procedural Kinematics, Forward Joint Rotation (No Blender)"
        ),
        "w1_checkpoint": "Extract gait metrics from 1 session AND move a procedural Three.js human+exo leg rig with joint sliders.",
        "tasks": [
            {
                "id": "W1-07",
                "week": 1,
                "effort": "2 days",
                "depends": "None",
                "title": "Focused 50 Hz Gait-Cycle & Fatigue Signal Processor",
                "goal": "Calculate reliable clinical walking metrics from 50 Hz exoskeleton and foot-IMU time-series data.",
                "process": (
                    "Detect step boundaries (heel-strike events) from 50 Hz hip/knee angles or foot pressure -> calculate "
                    "4 core metrics: cadence (steps/min), stance vs. swing %, left-right symmetry index, and early-vs-late "
                    "session cadence drop (intra-session fatigue)."
                ),
                "done_when": "Processes 1 real Zenodo session and 1 simulated session accurately while keeping provenance tags.",
            },
            {
                "id": "W1-09",
                "week": 1,
                "effort": "1.5 days",
                "depends": "None",
                "title": "Procedural Three.js Human Legs + Exoskeleton Skeleton",
                "goal": "Build a clean, fast 3D visual twin of human legs inside the exoskeleton without wasting time on Blender meshes.",
                "process": (
                    "Use Three.js procedural shapes (cylinders/spheres/boxes) to build a hierarchical kinematic rig: "
                    "inner human pelvis, thighs, shanks, and feet surrounded by outer exoskeleton frames, cuffs, and "
                    "hip/knee motor hubs -> add test sliders for hip and knee flexion angles."
                ),
                "done_when": "Opening the HTML file in a browser lets you smoothly rotate left/right human+exo hips and knees.",
            },
            {
                "id": "W2-07",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-04, W1-09",
                "title": "Synchronized 50 Hz Session Gait Playback",
                "goal": "Drive the 3D human+exoskeleton rig smoothly from recorded 50 Hz rehabilitation session data.",
                "process": (
                    "Load 50 Hz bilateral hip and knee angle arrays from the backend JSON -> animate human and exo joints "
                    "in lockstep using requestAnimationFrame -> add Play/Pause, timeline scrubber, speed control (0.25x–1x), "
                    "and live degree readouts."
                ),
                "done_when": "A recorded session replays smoothly at real-time and slow-motion speeds with synchronized human+exo legs.",
            },
            {
                "id": "W2-08",
                "week": 2,
                "effort": "1 day",
                "depends": "W2-07",
                "title": "Color-Coded Asymmetry & Motor-Alert Highlighting",
                "goal": "Make movement problems and motor overheating immediately visible on the 3D twin during replay.",
                "process": (
                    "Read active safety flag timestamps -> tint the affected joint/limb amber when left-right asymmetry "
                    "exceeds 15% and pulse the motor hub red when simulated temperature/current limits are exceeded."
                ),
                "done_when": "Asymmetry and simulated motor-fault moments visibly light up on the 3D twin in sync with the timeline.",
            },
            {
                "id": "W3-01",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W2-08, W2-09",
                "title": "Embed Synchronized 3D Twin Inside Dashboard Tab 1",
                "goal": "Place the 3D human+exoskeleton viewer right inside the clinician's main Streamlit monitoring screen.",
                "process": (
                    "Embed the self-contained Three.js HTML viewer via Streamlit components -> bind it to the selected "
                    "patient ID and session ID so switching patients updates both 2D charts and the 3D replay together."
                ),
                "done_when": "Selecting any showcase patient in the dashboard updates and plays their 3D gait replay offline.",
            },
            {
                "id": "W3-07",
                "week": 3,
                "effort": "1 day",
                "depends": "W1-02, W1-07",
                "title": "Drop-In Real Cosmos Bionics CSV/JSON Log Importer",
                "goal": "Let us load and replay a real Cosmos exoskeleton log in 10 seconds if Dr. Mina shares one.",
                "process": (
                    "Build a configurable column-mapping YAML + upload script that maps external CSV/JSON sensor columns "
                    "to our telemetry schema, tags records as provenance='measured', and runs gait feature extraction."
                ),
                "done_when": "Uploading a sample external CSV populates a session and replays it in the 3D viewer without code edits.",
            },
        ],
    },
    {
        "id": "M4",
        "name": "Member 4 — Clinician Dashboard UI, Case Audits & Clinical Reports",
        "accent": "#B9770E",
        "bg": "#FEF9E7",
        "plain_role": (
            "You audit which patient datasets fit which tasks, build the clinician-facing dashboard "
            "screens, and generate the 1-page printable clinical PDF report and backup demo video."
        ),
        "tech_process": (
            "Dataset Suitability Audit -> Frozen JSON Contract Binding -> Streamlit Clinical Views "
            "& Plotly Credible-Band Charts -> Clinician Sign-Off Workflow -> ReportLab 1-Page PDF Export"
        ),
        "tech_terms": (
            "Streamlit Components, Plotly Credible Fan Charts, Data Provenance Badges, "
            "Data-Sufficiency Indicators, Human-in-the-Loop Sign-Off, ReportLab PDF Generation"
        ),
        "w1_checkpoint": "Complete the 60-patient suitability check AND render 1 patient session in Streamlit from the API contract.",
        "tasks": [
            {
                "id": "W1-11",
                "week": 1,
                "effort": "1.5 days",
                "depends": "None",
                "title": "60-Patient Dataset Suitability Check & 4 Demo Case Specs",
                "goal": "Verify every dataset's completeness and pick the 4 best patients to tell a clear story in our live demo.",
                "process": (
                    "Query all 60 patients and 500 sessions -> verify missing values, labels, and visit counts (separating "
                    "16-session longitudinal patients for forecasting from 1–2 visit real Zenodo/PhysioNet sensor records) "
                    "-> document Showcase Cases A, B, C, and D."
                ),
                "done_when": "Suitability script runs cleanly and docs/demo_cases.md defines all 4 showcase patients and expected alerts.",
            },
            {
                "id": "W1-12",
                "week": 1,
                "effort": "1.5 days",
                "depends": "W1-01, W1-02",
                "title": "Streamlit UI Shell Wired to Frozen API Contract",
                "goal": "Get the dashboard skeleton running in Week 1 using agreed JSON schemas so there are no Week-3 surprises.",
                "process": (
                    "Create the 4-tab Streamlit layout with patient/session selectors -> connect to Member 6's live "
                    "Week-1 endpoint -> build reusable UI pills showing Provenance (Measured vs. Simulated) and Data Sufficiency."
                ),
                "done_when": "Dashboard launches locally, loads 1 patient from the API, and displays clean provenance badges.",
            },
            {
                "id": "W2-09",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-12, W2-05, W2-06",
                "title": "Tabs 1 & 2 — Gait Monitoring, MCIDs & 80% Forecast Fan Chart",
                "goal": "Show the physiotherapist how the patient is walking today and compare forecasted 80% recovery bands.",
                "process": (
                    "Build Tab 1 (safety banners, speed/cadence/symmetry charts, MCID progress bars) and Tab 2 (interactive "
                    "Plotly fan chart showing past sessions + shaded 80% credible bands for Current Plan vs. Plan B + "
                    "plateau alerts and data-sufficiency badge)."
                ),
                "done_when": "Tabs 1 and 2 render live backend data clearly for our Mid-Week-2 end-to-end patient journey.",
            },
            {
                "id": "W2-11",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W2-04, W2-06",
                "title": "Tab 3 — Evidence Copilot & Physiotherapist Sign-Off",
                "goal": "Give the clinician cited therapy options, a research Q&A box, and final Approve / Modify / Reject control.",
                "process": (
                    "Display gait decision-support notes and ranked FITT plan cards with expandable Q1/Q2 citations -> "
                    "wire the Q&A input to M1's RAG endpoint -> wire Approve/Modify/Reject buttons + notes to save into "
                    "the doctor_reports SQLite table."
                ),
                "done_when": "A clinician's approval or modification saves to the database with timestamp and 'Decision Support Only' banner.",
            },
            {
                "id": "W3-02",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W2-09, W2-11",
                "title": "1-Page Printable Clinical Session PDF Exporter",
                "goal": "Let the physiotherapist download a clean 1-page session summary for the patient's medical folder.",
                "process": (
                    "Use ReportLab to format a 1-page PDF containing patient info, provenance, gait & symmetry summary, "
                    "MCID status, 80% forecast range + data sufficiency, clinician-approved plan, cited Q1/Q2 DOIs, and "
                    "medical decision-support disclaimer."
                ),
                "done_when": "Clicking 'Export Clinical PDF' in the dashboard downloads a clean, single-page PDF report.",
            },
            {
                "id": "W3-11",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W3-09, W3-10",
                "title": "Record 3-Minute Narrated Backup Demo Video",
                "goal": "Guarantee a flawless presentation even if a laptop freezes during the live meeting.",
                "process": (
                    "Record a 1080p walkthrough of our complete demo story: Stroke Case A monitoring & 3D replay -> "
                    "80% forecast & cited FITT approval -> Case B identical-baseline divergence proof -> Case D real "
                    "measured Zenodo IMU data -> hardware maintenance tab -> 1-page PDF export."
                ),
                "done_when": "docs/demo_backup.mp4 plays clearly in 3 minutes and covers every core capability.",
            },
        ],
    },
    {
        "id": "M5",
        "name": "Member 5 — Exoskeleton Predictive Maintenance & Offline Packaging",
        "accent": "#922B21",
        "bg": "#FDEDEC",
        "plain_role": (
            "You monitor the exoskeleton's own hardware health (bearings, motor heat, current draw) "
            "and package the entire application so it runs 100% offline on demo day."
        ),
        "tech_process": (
            "Configurable Hardware Thresholds + Bearing Vibration Signals (.mat) -> Time/Frequency "
            "Feature Extraction (RMS, Kurtosis, FFT) -> Random Forest Fault Classifier & Actuator Health "
            "Scorer -> Device Dashboard & Offline Bundle"
        ),
        "tech_terms": (
            "Predictive Maintenance, CWRU Bearing Benchmark, FFT (Fast Fourier Transform), RMS & Kurtosis, "
            "Random Forest Classifier, Thermal/Current Degradation, Configurable OEM vs. Demo Thresholds"
        ),
        "w1_checkpoint": "Load CWRU bearing .mat files, extract vibration features, and run a working fault classifier.",
        "tasks": [
            {
                "id": "W1-04",
                "week": 1,
                "effort": "1.5 days",
                "depends": "None",
                "title": "Configurable Device Limits & 4-Case 50 Hz Telemetry",
                "goal": "Separate simulated demo limits (like 65 C) from real manufacturer specs and generate test waveforms for 4 demo cases.",
                "process": (
                    "Create config/device_limits.yaml storing motor temp and current limits explicitly tagged as "
                    "'simulated_demo_threshold' -> generate 50 Hz hip/knee angle, current, torque, and temperature "
                    "waveforms for normal walking, >15% asymmetry, fatigue, and motor overheating."
                ),
                "done_when": "Telemetry table has rich 50 Hz sessions for all 4 demo cases and thresholds load from YAML.",
            },
            {
                "id": "W1-10",
                "week": 1,
                "effort": "2 days",
                "depends": "None",
                "title": "Bearing Vibration Feature Extractor & Fault Classifier",
                "goal": "Detect mechanical bearing wear from vibration signals using transferable signal-processing techniques.",
                "process": (
                    "Load the 161 CWRU .mat vibration files -> compute time-domain (RMS, kurtosis, crest factor) and "
                    "frequency-domain (FFT spectral band energy) features -> train a scikit-learn Random Forest to "
                    "classify Normal vs. Inner Race, Outer Race, and Ball faults."
                ),
                "done_when": "Saved classifier predicts bearing fault types accurately and labels outputs as CWRU benchmark results.",
            },
            {
                "id": "W2-10",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-04",
                "title": "Actuator Thermal & Current Degradation Health Scorer",
                "goal": "Give clinicians and engineers a simple 0–100% joint motor health score before an actuator overheats in therapy.",
                "process": (
                    "Analyze operating hours, motor temperature rise, peak current draw, and vibration RMS from "
                    "actuator_degradation.csv against config/device_limits.yaml -> output a 0–100% joint health score "
                    "and Normal / Warning / Critical status."
                ),
                "done_when": "Module returns clean joint health scores and distinguishes simulated demo thresholds from OEM limits.",
            },
            {
                "id": "W2-12",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-10, W2-10, W2-06",
                "title": "Tab 4 — Cosmos Hardware Health & Maintenance Dashboard",
                "goal": "Visualize motor temperature, current draw, bearing FFT fault status, and maintenance alerts in the UI.",
                "process": (
                    "Build Streamlit Tab 4 showing hip/knee actuator health gauges, temperature/current plots, bearing "
                    "FFT spectrum + fault prediction (clearly badged as CWRU Transferable Benchmark), and suggested "
                    "preventive inspection actions."
                ),
                "done_when": "Tab 4 displays live hardware health and honest benchmark/threshold badges via the backend API.",
            },
            {
                "id": "W3-09",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W1-10, W2-10, W3-01",
                "title": "Maintenance Benchmark Metrics & 100% Offline Launcher",
                "goal": "Document our maintenance model performance and make the entire demo work with laptop Wi-Fi turned off.",
                "process": (
                    "Save CWRU confusion matrix, accuracy, and transfer limitations to docs/evaluation_metrics.md -> "
                    "bundle local Three.js/Plotly scripts, search indexes, and cached RAG responses into a single "
                    "./run_demo.sh offline startup script."
                ),
                "done_when": "Turning Wi-Fi completely off and running ./run_demo.sh launches the full working app with zero errors.",
            },
            {
                "id": "W3-10",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W3-01, W3-02, W3-03",
                "title": "Full-System Bug Bash & Badge Consistency Check",
                "goal": "Test every click across all 4 showcase patients so nothing crashes or shows confusing units on demo day.",
                "process": (
                    "Walk through Cases A, B, C, and D across all 4 tabs -> verify units (m/s, deg, Nm, C), provenance "
                    "badges, data-sufficiency indicators, 3D replay sync, and PDF downloads -> fix UI/API edge cases."
                ),
                "done_when": "All 4 showcase cases run smoothly from start to PDF export with sub-second tab transitions.",
            },
        ],
    },
    {
        "id": "M6",
        "name": "Member 6 — Backend API, Data Contracts, Isolation Security & Integration",
        "accent": "#1F618D",
        "bg": "#EAF2F8",
        "plain_role": (
            "You are the system glue: you lock the shared JSON data formats in Week 1, enforce strict "
            "per-patient database isolation, expose the FastAPI endpoints, and lead integration & technical defense."
        ),
        "tech_process": (
            "Pydantic JSON Schemas (Contracts First) -> Patient-Scoped SQLite Layer -> FastAPI REST "
            "Endpoints -> Mid-Week-2 End-to-End Integration -> Zero-Leakage Isolation Perturbation Test"
        ),
        "tech_terms": (
            "FastAPI, Pydantic Data Contracts, SQLite Foreign-Key & Partition Isolation, REST Endpoints, "
            "Data Provenance Enums, Perturbation Security Testing, End-to-End Integration"
        ),
        "w1_checkpoint": "Freeze JSON contracts by Day 3, block cross-patient DB queries, and serve 1 live patient session endpoint.",
        "tasks": [
            {
                "id": "W1-01",
                "week": 1,
                "effort": "1.5 days",
                "depends": "None (Schemas by Day 3)",
                "title": "Repo Skeleton, Frozen JSON Contracts & Smoke Test",
                "goal": "Give all 6 teammates agreed JSON input/output shapes by Day 3 so everyone builds compatible code.",
                "process": (
                    "Create src/ folders and requirements.txt -> write Pydantic schemas defining exact field names, "
                    "units (m/s, deg, C), timestamps, provenance tags, and sample JSON payloads for patients, gait, "
                    "forecasts, alerts, and citations -> add 1 minimal pytest smoke check."
                ),
                "done_when": "Every teammate can import src/contracts/schemas.py and validate sample JSON payloads on Day 3.",
            },
            {
                "id": "W1-02",
                "week": 1,
                "effort": "1.5 days",
                "depends": "W1-01",
                "title": "Patient-Isolated SQLite Layer & First Live Endpoint",
                "goal": "Enforce in code that no query can mix two patients' records, and give the UI its first working API call.",
                "process": (
                    "Build src/db.py requiring an explicit single patient_id on every patient read/write and rejecting "
                    "cross-patient joins -> launch one live FastAPI endpoint (GET/POST /patients/{id}/sessions) "
                    "returning contract-validated JSON."
                ),
                "done_when": "Unit tests confirm cross-patient queries are blocked and Member 4's UI fetches 1 patient via HTTP.",
            },
            {
                "id": "W2-05",
                "week": 2,
                "effort": "1.5 days",
                "depends": "W1-02, W1-05, W1-06, W1-07",
                "title": "FastAPI Endpoints for Patient Monitoring, Gait & Flags",
                "goal": "Connect M1's safety rules, M2's MCID scorer, and M3's gait processor into clean REST endpoints.",
                "process": (
                    "Wire GET /patients, /patients/{id}/overview, /sessions/{sid}/telemetry, and /flags -> validate "
                    "every response against our Pydantic contracts and include provenance tags on every metric."
                ),
                "done_when": "Frontend and 3D viewer can request any patient's gait summary, 50 Hz telemetry, and active flags.",
            },
            {
                "id": "W2-06",
                "week": 2,
                "effort": "2 days",
                "depends": "W2-01, W2-02, W2-04, W2-05",
                "title": "FastAPI AI/Device Routes & Mid-Week-2 End-to-End Gate",
                "goal": "Connect forecasting, plan ranking, RAG, sign-off, and maintenance—and run 1 full patient flow by Mid-Week 2.",
                "process": (
                    "Expose /forecast, /plan-options, /copilot-ask, /device/{id}/health, and POST /review (saving "
                    "clinician decisions to doctor_reports) -> coordinate the Mid-Week-2 milestone proving 1 patient "
                    "works end-to-end across all 6 modules."
                ),
                "done_when": "One showcase patient runs from session data -> gait -> forecast -> RAG -> 3D replay -> clinician sign-off.",
            },
            {
                "id": "W3-04",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W1-02, W2-01, W2-02",
                "title": "Automated Zero-Leakage Patient Isolation Security Audit",
                "goal": "Prove with an automated test that changing Patient A's history has zero effect on Patient B's AI outputs.",
                "process": (
                    "Write a pytest perturbation test that alters or deletes Patient A's sessions -> re-run forecasts "
                    "and plan rankings for other patients -> verify 0.000000 difference across all outputs and log "
                    "results to docs/evaluation_metrics.md."
                ),
                "done_when": "Isolation test passes with bitwise-zero cross-patient leakage and writes an audit summary table.",
            },
            {
                "id": "W3-12",
                "week": 3,
                "effort": "1.5 days",
                "depends": "W3-04, W3-05, W3-06, W3-08, W3-09",
                "title": "Final Presentation Deck & Dr. Mina Technical Q&A Guide",
                "goal": "Bring together our evaluation plots, limitations, and live demo into a clear, honest engineering pitch.",
                "process": (
                    "Pull key charts from docs/evaluation_metrics.md (80% calibration, isolation proof, citation audit, "
                    "CWRU benchmark) -> build final slides + a 1-page Q&A cheat-sheet so all 6 teammates can defend "
                    "their technical choices confidently."
                ),
                "done_when": "Slide deck and 1-page Q&A defense sheet are complete and rehearsed by all 6 members.",
            },
        ],
    },
]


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
        "Cosmos Bionics Exoskeleton Digital Twin — Clear Technical Guide by Member (3-Week Prototype Plan)",
    )
    canvas.drawRightString(A4[0] - 15 * mm, 7.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def build_pdf(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Cosmos Bionics Digital Twin — Simple Technical Member Guide",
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
        fontSize=9.3,
        leading=13,
        textColor=colors.HexColor("#D6EAF8"),
    )
    s_h2 = ParagraphStyle(
        "SecH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.2,
        leading=14.2,
        textColor=colors.HexColor("#1B2631"),
        spaceBefore=6,
        spaceAfter=3,
    )
    s_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.6,
        leading=12,
        textColor=colors.HexColor("#212F3D"),
        spaceAfter=2.5,
    )
    s_bullet = ParagraphStyle(
        "BulletItem",
        parent=s_body,
        leftIndent=10,
        bulletIndent=2,
        spaceAfter=2.2,
    )
    s_tbl_hdr = ParagraphStyle(
        "TblHdr",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=7.8,
        leading=9.8,
        textColor=colors.white,
    )
    s_tbl_cell = ParagraphStyle(
        "TblCell",
        parent=s_body,
        fontSize=7.6,
        leading=10.2,
        spaceAfter=0,
    )
    s_mem_banner = ParagraphStyle(
        "MemBanner",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=12.2,
        leading=15.5,
        textColor=colors.white,
        spaceAfter=0,
    )
    s_mem_box = ParagraphStyle(
        "MemBox",
        parent=s_body,
        fontSize=8.3,
        leading=11.6,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=1.5,
    )
    s_card_title = ParagraphStyle(
        "CardTitle",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=9.4,
        leading=12.2,
        textColor=colors.HexColor("#1B2631"),
        spaceAfter=0,
    )
    s_card_badge = ParagraphStyle(
        "CardBadge",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=7.8,
        leading=10.2,
        alignment=2,
        spaceAfter=0,
    )
    s_card_line = ParagraphStyle(
        "CardLine",
        parent=s_body,
        fontSize=8.3,
        leading=11.5,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=1.8,
    )

    story = []

    # ==================== PAGE 1: SIMPLE TECHNICAL OVERVIEW ====================
    hero = Table(
        [
            [
                Paragraph(
                    "Cosmos Bionics Digital Twin — Clear Technical Guide by Member",
                    s_title,
                )
            ],
            [
                Paragraph(
                    "Plain, Easy-to-Follow Technical Processes &amp; 36 Tasks (6 Members × 6 Tasks Each Across 3 Weeks)",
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

    story.append(Paragraph("1. What We Are Building (In Plain Technical Terms)", s_h2))
    story.append(
        Paragraph(
            "We are building an <b>AI Clinical Decision-Support &amp; Digital Twin layer</b> on top of the Cosmos Bionics hip-knee exoskeleton. "
            "It reads <b>50 Hz gait telemetry</b> and clinical test scores, animates a <b>3D human-leg + exoskeleton twin</b>, checks <b>actuator &amp; bearing health</b>, "
            "answers physiotherapy questions using <b>RAG over 4,456 Q1/Q2 papers</b>, and forecasts each patient's <b>80% recovery range using Bayesian updating</b>—"
            "strictly isolated per patient, with a physiotherapist always approving, modifying, or rejecting any suggestion.",
            s_body,
        )
    )

    story.append(Paragraph("2. Data Already Ready on Disk (No Need to Build from Scratch)", s_h2))
    ready_items = [
        "<b>SQLite Database (9 tables):</b> 60 patients, 500 sessions, 90 clinical assessments, 40 real Zenodo IMU &amp; PhysioNet gait records, 2,400 50 Hz telemetry rows, and 461 hardware maintenance records—all tagged with data provenance (<i>measured, calculated, simulated, published_aggregate</i>).",
        "<b>Clinical &amp; Hardware Knowledge:</b> 4,456 Q1/Q2 papers + 614 full-text JATS XMLs, 624 evidence-table rows, 10 clinical outcome manuals with MCID cutoffs, 10 safety/contraindication rules, 30 isolated longitudinal patient folders, and 161 real CWRU bearing vibration <i>.mat</i> files.",
    ]
    for item in ready_items:
        story.append(Paragraph(f"&bull; {item}", s_bullet))

    story.append(Paragraph("3. How the 6 Roles Connect (Who Owns Which Technical Process)", s_h2))
    m_rows = [
        [
            Paragraph("Member &amp; Area", s_tbl_hdr),
            Paragraph("Core Technical Process Owned", s_tbl_hdr),
            Paragraph("End-of-Week-1 Checkpoint", s_tbl_hdr),
        ]
    ]
    for m in MEMBERS_SIMPLE:
        m_rows.append(
            [
                Paragraph(f"<b>{escape(m['name'])}</b>", s_tbl_cell),
                Paragraph(escape(m["tech_process"]), s_tbl_cell),
                Paragraph(escape(m["w1_checkpoint"]), s_tbl_cell),
            ]
        )

    m_tbl = Table(
        m_rows,
        colWidths=[48 * mm, 76 * mm, usable_w - 124 * mm],
        repeatRows=1,
    )
    m_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B4F72")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F7")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D8DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(m_tbl)
    story.append(Spacer(1, 2 * mm))

    story.append(Paragraph("4. Four Simple Team Rules That Keep Us Out of Trouble", s_h2))
    rules = [
        "<b>Rule 1 — Pass Your Week-1 Checkpoint First:</b> Everyone has 2 tasks/week (6 total). Finish your own Week-1 checkpoint before helping on another module.",
        "<b>Rule 2 — Mid-Week-2 End-to-End Patient Flow:</b> By the middle of Week 2, connect <b>1 full patient journey</b> from database -> gait -> forecast -> RAG -> 3D twin -> clinician sign-off.",
        "<b>Rule 3 — Strict Patient Isolation &amp; Stratified Science:</b> Never mix two patients' data, never pool Stroke with SCI, never let an LLM invent treatment plans (use fixed guideline FITT options), and always show a data-sufficiency badge on forecasts.",
        "<b>Rule 4 — Honest Engineering Labels:</b> Label CWRU bearing results as a <i>transferable benchmark</i> (not verified Cosmos gearbox failures) and keep 65 C / current limits in a config file labeled <i>simulated demo threshold</i> until Cosmos shares OEM specs.",
    ]
    for r in rules:
        story.append(Paragraph(f"&bull; {r}", s_bullet))

    # ==================== PAGES 2..13: MEMBER GUIDES ====================
    for m in MEMBERS_SIMPLE:
        story.append(PageBreak())
        accent = colors.HexColor(m["accent"])
        bg = colors.HexColor(m["bg"])

        banner = Table(
            [
                [Paragraph(escape(m["name"]), s_mem_banner)],
                [
                    Paragraph(
                        f"<b>What You Own:</b> {escape(m['plain_role'])}<br/>"
                        f"<b>Your Technical Process:</b> {escape(m['tech_process'])}<br/>"
                        f"<b>Key Technical Terms:</b> <i>{escape(m['tech_terms'])}</i><br/>"
                        f"<b>Mandatory Week-1 Checkpoint:</b> {escape(m['w1_checkpoint'])}",
                        s_mem_box,
                    )
                ],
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

        for t in m["tasks"]:
            badge_style = ParagraphStyle(
                f"SimpleBadge_{t['id']}",
                parent=s_card_badge,
                textColor=accent,
            )
            hdr_row = Table(
                [
                    [
                        Paragraph(f"{escape(t['id'])} — {escape(t['title'])}", s_card_title),
                        Paragraph(
                            f"Week {t['week']}  |  {escape(t['effort'])}  |  Depends: {escape(t['depends'])}",
                            badge_style,
                        ),
                    ]
                ],
                colWidths=[usable_w * 0.60 - 6 * mm, usable_w * 0.40 - 2 * mm],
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

            body_para = Paragraph(
                f"<b>1. Goal (Why):</b> {escape(t['goal'])}<br/>"
                f"<b>2. Technical Process (How):</b> {escape(t['process'])}<br/>"
                f"<b>3. Done When:</b> {escape(t['done_when'])}",
                s_card_line,
            )

            card = Table(
                [
                    [hdr_row],
                    [body_para],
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
                        ("TOPPADDING", (0, 0), (-1, -1), 4.2),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.2),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.append(KeepTogether([card, Spacer(1, 2.8 * mm)]))

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)


def main() -> None:
    out_pdf = PROJECT_ROOT / "Cosmos_Bionics_Digital_Twin_Simple_Technical_Guide.pdf"
    build_pdf(out_pdf)
    print(f"Wrote: {out_pdf} ({out_pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
