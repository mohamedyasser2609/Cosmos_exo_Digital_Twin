#!/usr/bin/env python3
"""
Generate a Short, Simple, Field-Tagged Team Guide PDF:
  Cosmos_Bionics_Digital_Twin_Easy_Field_Guide.pdf

No protocols, no function names, no file paths.
Clearly labels every part and task by field (ML, 3D Modeling, Simulation, RAG,
LLM, DB, IoT / Sensors, Data Analysis, Connections, UI) and explains briefly:
  - How it is done
  - How it works
  - Tools used
"""

import csv
import re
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

SYSTEM_PARTS = [
    {
        "part": "1. ML (Machine Learning)",
        "what": (
            "Two ML models: (a) a Bayesian forecasting model that predicts each patient's 80% recovery range using "
            "published research + only that patient's sessions; (b) a Random Forest fault model + motor health scorer "
            "that detects bearing wear and overheating."
        ),
        "tools": "Python, Scikit-learn, SciPy, NumPy",
    },
    {
        "part": "2. RAG & LLM (Research & AI Chat)",
        "what": (
            "RAG searches our 4,456 medical research papers to pull matching clinical evidence. The LLM reads only "
            "those retrieved passages to explain movement issues and answer the doctor's questions with real citations."
        ),
        "tools": "Python, FAISS / Chroma (Search), Ollama / LLM",
    },
    {
        "part": "3. 3D Modeling & Simulation",
        "what": (
            "Builds a lightweight 3D human lower-body skeleton wearing the exoskeleton, replays 50 Hz walking sessions, "
            "simulates patient/motor scenarios (normal, limping, fatigue, motor heat), and highlights problem joints in color."
        ),
        "tools": "Three.js (Web 3D), JavaScript/HTML, Python",
    },
    {
        "part": "4. IoT / Sensors & Data Analysis",
        "what": (
            "Reads 50 Hz exoskeleton sensor data (joint angles, motor current, temperature, foot pressure, IMU, vibration) "
            "and analyzes walking speed, left-right symmetry, fatigue drops, and meaningful clinical improvement."
        ),
        "tools": "Python, Pandas, SciPy",
    },
    {
        "part": "5. DB, Connections & UI",
        "what": (
            "Keeps every patient's database records strictly isolated, connects all ML/LLM/3D/IoT modules together, "
            "displays everything on one doctor dashboard (with doctor Approve/Reject), exports a 1-page PDF, and runs offline."
        ),
        "tools": "SQLite (DB), FastAPI (Connections), Streamlit & Plotly (UI), ReportLab (PDF)",
    },
]

MEMBERS = [
    {
        "name": "M, P, F (Combined — Track 1) — Research Search, AI Assistant & Clinical Rules",
        "fields": "RAG · LLM · Data Analysis",
        "tools": "Python, FAISS / Chroma, Scikit-learn (Text Search), Ollama / LLM, Pandas",
        "accent": "#1B4F72",
        "bg": "#EBF5FB",
        "summary": "You turn our 4,456 medical papers into a searchable AI assistant and check clinical safety rules.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Patient Safety Alert Rules",
                "field": "Data Analysis",
                "how_done": "Turn our medical safety checklist into simple threshold rules in Python.",
                "how_works": "Reads patient scores and motor temperature -> blocks unsafe therapy plans and raises clear warning banners.",
                "tools": "Python, Pandas",
            },
            {
                "wk": "Week 1",
                "title": "2. Research Paper Search Engine",
                "field": "RAG",
                "how_done": "Split our 4,456 medical papers and 614 full texts into short paragraphs and index them locally.",
                "how_works": "Takes a clinical topic -> finds the top matching Q1/Q2 research paragraphs and their paper citations offline.",
                "tools": "Python, FAISS / Chroma or Scikit-learn",
            },
            {
                "wk": "Week 2",
                "title": "3. Walking Problem Matcher",
                "field": "Data Analysis + RAG",
                "how_done": "Link abnormal walking numbers (like low knee bend or uneven steps) to matching research evidence.",
                "how_works": "Takes walking analysis numbers -> outputs likely movement issues (such as stiff-knee gait) with supporting papers.",
                "tools": "Python, Pandas, FAISS / Chroma",
            },
            {
                "wk": "Week 2",
                "title": "4. Doctor Q&A AI Copilot",
                "field": "LLM + RAG",
                "how_done": "Connect the paper search engine to an LLM instructed to answer only from retrieved papers.",
                "how_works": "Doctor types a question -> RAG pulls real paper excerpts -> LLM writes a short, cited answer (with offline cache).",
                "tools": "Python, Ollama / LLM, FAISS / Chroma",
            },
            {
                "wk": "Week 3",
                "title": "5. Citation Accuracy Check",
                "field": "RAG + LLM + DB",
                "how_done": "Test 20 physiotherapy questions and check every cited paper against our database.",
                "how_works": "Verifies 100% of papers cited by the LLM actually exist in our database with zero fake references.",
                "tools": "Python, SQLite",
            },
            {
                "wk": "Week 3",
                "title": "6. Short Safety & Privacy Summary",
                "field": "Data Analysis",
                "how_done": "Write a 1-page note explaining how the system keeps doctors in control and protects patient privacy.",
                "how_works": "Clearly separates real measurements from simulated test limits for the Cosmos Bionics review.",
                "tools": "Markdown",
            },
        ],
    },
    {
        "name": "Salma (Member 2) — Patient Recovery ML & Therapy Plan Comparison",
        "fields": "ML · Data Analysis · Simulation",
        "tools": "Python, SciPy, NumPy, Pandas, Matplotlib",
        "accent": "#117864",
        "bg": "#E8F8F5",
        "summary": "You build the personalized ML forecaster and compare safe therapy options for each individual patient.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Extract Recovery Numbers from Research",
                "field": "Data Analysis",
                "how_done": "Collect average walking and balance improvements from Stroke and SCI clinical studies (kept separate).",
                "how_works": "Gives the ML model realistic starting expectations from medical literature before a patient has many sessions.",
                "tools": "Python, Pandas",
            },
            {
                "wk": "Week 1",
                "title": "2. Meaningful Progress Scorer & Starting Range",
                "field": "Data Analysis + ML",
                "how_done": "Compare a patient's test scores against published clinical improvement thresholds.",
                "how_works": "Takes baseline and current walking tests -> tells the doctor if improvement is clinically meaningful + gives an initial range.",
                "tools": "Python, NumPy, Pandas",
            },
            {
                "wk": "Week 2",
                "title": "3. Personalized Recovery Forecasting Model",
                "field": "ML",
                "how_done": "Build a Bayesian ML updater that learns strictly from one patient's own sessions (never mixing patients).",
                "how_works": "Starts from published averages -> updates after each session -> predicts an 80% recovery range + a data-confidence label.",
                "tools": "Python, SciPy, NumPy",
            },
            {
                "wk": "Week 2",
                "title": "4. Therapy Plan Comparator",
                "field": "ML + Data Analysis",
                "how_done": "Score 5–6 standard guideline therapy options (like shorter sessions for fatigue or added balance work).",
                "how_works": "Filters out unsafe options -> predicts expected recovery ranges for each safe plan -> ranks them for the doctor.",
                "tools": "Python, SciPy, Pandas",
            },
            {
                "wk": "Week 3",
                "title": "5. 'Same Injury, Different Progress' Proof",
                "field": "ML + Simulation",
                "how_done": "Run the ML model on two simulated patients who start with the exact same injury but respond differently.",
                "how_works": "Shows they share the same Day-1 range, then get different forecasts and therapy suggestions based on their own progress.",
                "tools": "Python, Pandas",
            },
            {
                "wk": "Week 3",
                "title": "6. ML Forecast Calibration Test",
                "field": "ML + Data Analysis",
                "how_done": "Test the forecaster on our 30 multi-session patients (train on early sessions, check against later sessions).",
                "how_works": "Measures how accurate and honest the 80% forecast ranges are for Stroke and SCI separately.",
                "tools": "Python, SciPy, Matplotlib",
            },
        ],
    },
    {
        "name": "Omar (Member 3) — 3D Human-Exoskeleton Model, Simulation & Gait Sensors",
        "fields": "3D Modeling · Simulation · IoT / Sensors · Data Analysis",
        "tools": "Three.js, JavaScript / HTML, Python, SciPy, Pandas",
        "accent": "#7D3C98",
        "bg": "#F5EEF8",
        "summary": "You analyze 50 Hz walking sensors and animate the 3D human legs + exoskeleton replay.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Walking Sensor Signal Analyzer",
                "field": "IoT / Sensors + Data Analysis",
                "how_done": "Detect individual steps from 50 Hz hip/knee angle and foot-pressure streams.",
                "how_works": "Takes raw sensor waves -> calculates step speed (cadence), stance %, left-right symmetry, and late-session fatigue drops.",
                "tools": "Python, SciPy, Pandas",
            },
            {
                "wk": "Week 1",
                "title": "2. 3D Human Lower-Body + Exoskeleton Model",
                "field": "3D Modeling",
                "how_done": "Build a clean 3D leg skeleton surrounded by exoskeleton bars, cuffs, and hip/knee motors using simple 3D shapes.",
                "how_works": "Joint angle sliders rotate the human hips and knees together with the exoskeleton in the browser (no Blender needed).",
                "tools": "Three.js, JavaScript, HTML",
            },
            {
                "wk": "Week 2",
                "title": "3. 3D Walking Session Simulation & Replay",
                "field": "3D Modeling + Simulation",
                "how_done": "Feed recorded 50 Hz hip and knee angles into the 3D human + exoskeleton model.",
                "how_works": "Replays the patient's walking session in 3D with Play/Pause, slow-motion slider, and live angle numbers.",
                "tools": "Three.js, JavaScript",
            },
            {
                "wk": "Week 2",
                "title": "4. 3D Color Alerts for Limping & Motor Heat",
                "field": "3D Modeling + Simulation",
                "how_done": "Change 3D joint colors dynamically whenever sensor alerts happen during replay.",
                "how_works": "Joints glow amber when left-right limping/asymmetry is high and flash red when a motor overheats.",
                "tools": "Three.js, JavaScript",
            },
            {
                "wk": "Week 3",
                "title": "5. Embed 3D Simulation Inside Dashboard",
                "field": "Connections + 3D Modeling",
                "how_done": "Place the 3D browser viewer inside the main doctor screen and link it to the patient selector.",
                "how_works": "Picking a patient or session updates both the 2D charts and the 3D walking simulation together.",
                "tools": "Streamlit, Three.js",
            },
            {
                "wk": "Week 3",
                "title": "6. Exoskeleton Device Log Uploader",
                "field": "IoT / Sensors + Connections",
                "how_done": "Create an upload tool that maps columns from an external exoskeleton sensor file into our system.",
                "how_works": "If Cosmos Bionics shares a real device log, we upload it and watch it animate in 3D right away.",
                "tools": "Python, Pandas, Streamlit",
            },
        ],
    },
    {
        "name": "Hany (Member 4) — Doctor Dashboard UI, Visual Charts & Clinical Reports",
        "fields": "UI · Data Analysis · Connections · DB",
        "tools": "Streamlit, Plotly, Python, Pandas, ReportLab (PDF), OBS / Screen Recorder",
        "accent": "#B9770E",
        "bg": "#FEF9E7",
        "summary": "You check our 60-patient dataset, build the doctor's screens and charts, and export the 1-page PDF report.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Patient Dataset Check & 4 Demo Cases",
                "field": "Data Analysis + DB",
                "how_done": "Check all 60 patients in the database for complete data and pick our 4 best demo patients.",
                "how_works": "Separates multi-session patients (for ML forecasting) from real IMU visit records, and defines 4 clear demo stories.",
                "tools": "Python, Pandas, SQLite",
            },
            {
                "wk": "Week 1",
                "title": "2. Main Dashboard Layout & Live Connection Test",
                "field": "UI + Connections",
                "how_done": "Build the 4-tab dashboard screen and connect it to M, P, F's (Track 6) backend using sample patient data.",
                "how_works": "Lets the user pick a patient and clearly shows badges for Real vs. Simulated data.",
                "tools": "Streamlit, Python",
            },
            {
                "wk": "Week 2",
                "title": "3. Walking Progress & ML Forecast Charts",
                "field": "UI + Data Analysis",
                "how_done": "Plot session-by-session walking trends and shaded 80% ML forecast bands.",
                "how_works": "Shows past progress, compares Current Plan vs. Alternative Plan B ranges, and highlights plateaus or fatigue.",
                "tools": "Streamlit, Plotly",
            },
            {
                "wk": "Week 2",
                "title": "4. AI Advice Screen & Doctor Approval",
                "field": "UI + LLM + DB",
                "how_done": "Build the therapy recommendation screen with paper citations, Q&A chat box, and Approve/Modify/Reject buttons.",
                "how_works": "Doctor reviews AI suggestions and clicks Approve or Reject -> decision saves into the database.",
                "tools": "Streamlit, SQLite",
            },
            {
                "wk": "Week 3",
                "title": "5. One-Page Printable Clinical PDF Report",
                "field": "UI / Reports",
                "how_done": "Format a clean 1-page summary sheet from the patient's session metrics, forecast, and doctor's decision.",
                "how_works": "One click downloads a ready-to-print clinical PDF with paper citations and a decision-support note.",
                "tools": "Python, ReportLab",
            },
            {
                "wk": "Week 3",
                "title": "6. Record 3-Minute Backup Demo Video",
                "field": "Simulation / Demo",
                "how_done": "Screen-record the complete doctor journey across our showcase patients.",
                "how_works": "Gives the team a reliable backup video showing 3D replay, ML forecast, AI chat, hardware health, and PDF export.",
                "tools": "Screen Recorder (OBS / SimpleScreenRecorder)",
            },
        ],
    },
    {
        "name": "M, P, F (Combined — Track 5) — Hardware Fault ML, Sensor Simulation & Offline Mode",
        "fields": "ML · IoT / Sensors · Simulation · UI · Connections",
        "tools": "Python, Scikit-learn, SciPy, NumPy, Pandas, Streamlit",
        "accent": "#922B21",
        "bg": "#FDEDEC",
        "summary": "You simulate sensor scenarios, train ML to detect motor/bearing faults, and make the app work 100% offline.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Simulate Exoskeleton Sensor Scenarios",
                "field": "Simulation + IoT / Sensors",
                "how_done": "Generate 50 Hz motor and leg sensor streams for 4 cases and put safety limits (like 65 C) in a settings file.",
                "how_works": "Simulates normal walking, uneven steps, patient fatigue, and a hot motor—clearly labeled as demo simulation.",
                "tools": "Python, NumPy, Pandas",
            },
            {
                "wk": "Week 1",
                "title": "2. Bearing Vibration Fault ML Model",
                "field": "ML + IoT / Sensors",
                "how_done": "Extract vibration features (energy, spikes, frequency waves) from bearing sensor files and train a Random Forest.",
                "how_works": "Takes motor vibration readings -> predicts whether the bearing is Healthy or has an Inner, Outer, or Ball fault.",
                "tools": "Python, SciPy, Scikit-learn",
            },
            {
                "wk": "Week 2",
                "title": "3. Motor Heat & Wear Health Scorer",
                "field": "ML + Data Analysis",
                "how_done": "Track motor temperature, electrical current, and running hours over time to score joint wear.",
                "how_works": "Outputs a simple 0–100% health score for each hip and knee motor and warns before overheating.",
                "tools": "Python, Pandas, Scikit-learn",
            },
            {
                "wk": "Week 2",
                "title": "4. Exoskeleton Hardware Health Screen",
                "field": "UI + IoT / Sensors",
                "how_done": "Build the hardware tab showing motor health gauges, heat/current graphs, and bearing ML results.",
                "how_works": "Lets engineers and doctors check exoskeleton readiness before starting a patient session.",
                "tools": "Streamlit, Plotly",
            },
            {
                "wk": "Week 3",
                "title": "5. Hardware ML Test & Offline App Runner",
                "field": "ML + Connections",
                "how_done": "Record bearing ML accuracy and bundle all scripts/libraries locally into one startup command.",
                "how_works": "Lets us turn laptop Wi-Fi completely off and still run the entire digital twin smoothly on demo day.",
                "tools": "Python, Bash",
            },
            {
                "wk": "Week 3",
                "title": "6. Full System Testing Across All Demo Cases",
                "field": "Simulation + Connections",
                "how_done": "Test every tab, 3D replay, ML chart, and PDF button across all 4 demo patients.",
                "how_works": "Catches crashes or mismatched units early so the live demo feels fast and solid.",
                "tools": "Python, Streamlit",
            },
        ],
    },
    {
        "name": "M, P, F (Combined — Track 6) — Database Isolation, System Connections & Integration",
        "fields": "DB · Connections · ML / LLM Integration",
        "tools": "Python, SQLite, FastAPI, Pytest",
        "accent": "#1F618D",
        "bg": "#EAF2F8",
        "summary": "You connect the database, ML models, RAG/LLM, 3D twin, and dashboard together while keeping each patient isolated.",
        "tasks": [
            {
                "wk": "Week 1",
                "title": "1. Project Setup & Shared Data Formats",
                "field": "Connections",
                "how_done": "Set up the shared code folders and agree on the exact data fields and units every module sends and receives.",
                "how_works": "Gives all 6 members matching sample inputs and outputs by Day 3 so everyone's parts plug together cleanly.",
                "tools": "Python, FastAPI",
            },
            {
                "wk": "Week 1",
                "title": "2. Isolated Patient Database Connection",
                "field": "DB + Connections",
                "how_done": "Connect our 9-table SQLite database with a strict rule that queries can only read one patient ID at a time.",
                "how_works": "Delivers the first live data connection to the dashboard while making cross-patient data mixing impossible.",
                "tools": "Python, SQLite, FastAPI",
            },
            {
                "wk": "Week 2",
                "title": "3. Connect Sensor & Safety Modules to UI",
                "field": "Connections + DB + IoT / Sensors",
                "how_done": "Link M, P, F's (Track 1) safety alerts, Salma's progress scores, and Omar's walking sensor numbers to the backend.",
                "how_works": "When the dashboard selects a patient, the backend sends their walking metrics, 50 Hz angles, and safety warnings.",
                "tools": "Python, FastAPI, SQLite",
            },
            {
                "wk": "Week 2",
                "title": "4. Connect ML, RAG/LLM & Hardware Modules (End-to-End)",
                "field": "Connections + ML + LLM",
                "how_done": "Wire the recovery ML forecaster, therapy ranker, AI chat, hardware ML, and doctor sign-off saving together.",
                "how_works": "Completes our main Mid-Week-2 goal: 1 patient works end-to-end from database -> ML/LLM -> 3D -> doctor sign-off.",
                "tools": "Python, FastAPI, SQLite",
            },
            {
                "wk": "Week 3",
                "title": "5. Patient Data Isolation Proof Test",
                "field": "DB + ML",
                "how_done": "Write an automated test that changes Patient A's data and checks Patient B's ML forecast.",
                "how_works": "Proves with 0.000% change that one patient's sessions never affect another patient's predictions.",
                "tools": "Python, Pytest, SQLite",
            },
            {
                "wk": "Week 3",
                "title": "6. Final Presentation & Team Q&A Guide",
                "field": "Data Analysis / Demo",
                "how_done": "Combine our architecture diagram, ML test results, isolation proof, and demo flow into final slides.",
                "how_works": "Prepares all 6 teammates with clear, simple answers for Dr. Mina and Cosmos Bionics.",
                "tools": "Slides, Markdown",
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
        "Cosmos Bionics Exoskeleton Digital Twin — Simple Field & Tools Guide (ML · RAG/LLM · 3D · Simulation · IoT · DB)",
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
        title="Cosmos Bionics Digital Twin — Easy Field & Task Guide",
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
        fontSize=11.5,
        leading=14.5,
        textColor=colors.HexColor("#1B2631"),
        spaceBefore=7,
        spaceAfter=3.5,
    )
    s_body = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.8,
        leading=12.4,
        textColor=colors.HexColor("#212F3D"),
        spaceAfter=3,
    )
    s_tbl_hdr = ParagraphStyle(
        "TblHdr",
        parent=s_body,
        fontName="Helvetica-Bold",
        fontSize=8.2,
        leading=10.5,
        textColor=colors.white,
    )
    s_tbl_cell = ParagraphStyle(
        "TblCell",
        parent=s_body,
        fontSize=8.2,
        leading=11.2,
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
        fontSize=8.6,
        leading=12,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=0,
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
        fontSize=8.2,
        leading=10.5,
        alignment=2,
        spaceAfter=0,
    )
    s_card_line = ParagraphStyle(
        "CardLine",
        parent=s_body,
        fontSize=8.4,
        leading=11.8,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=0,
    )

    story = []

    # ==================== PAGE 1: BIG-PICTURE SYSTEM MAP ====================
    hero = Table(
        [
            [Paragraph("Cosmos Bionics Digital Twin — Easy Team &amp; Field Guide", s_title)],
            [
                Paragraph(
                    "Simple Breakdown of ML, RAG &amp; LLM, 3D Modeling, Simulation, IoT Sensors, DB &amp; Connections (6 Members · 3 Weeks)",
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
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("1. The 5 Technical Parts of Our Project &amp; Tools We Use", s_h2))
    p_rows = [
        [
            Paragraph("System Part", s_tbl_hdr),
            Paragraph("How It Works in Our Digital Twin", s_tbl_hdr),
            Paragraph("Tools Used", s_tbl_hdr),
        ]
    ]
    for sp in SYSTEM_PARTS:
        p_rows.append(
            [
                Paragraph(f"<b>{escape(sp['part'])}</b>", s_tbl_cell),
                Paragraph(escape(sp["what"]), s_tbl_cell),
                Paragraph(f"<b>{escape(sp['tools'])}</b>", s_tbl_cell),
            ]
        )
    p_tbl = Table(p_rows, colWidths=[42 * mm, 92 * mm, usable_w - 134 * mm], repeatRows=1)
    p_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B4F72")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F7")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D8DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(p_tbl)
    story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("2. Quick Map of the 6 Team Members (6 Tasks Each: 2 per Week)", s_h2))
    m_rows = [
        [
            Paragraph("Team Member", s_tbl_hdr),
            Paragraph("Fields", s_tbl_hdr),
            Paragraph("Main Job", s_tbl_hdr),
        ]
    ]
    for m in MEMBERS:
        m_rows.append(
            [
                Paragraph(f"<b>{escape(m['name'].split('—')[0].strip())}</b> — {escape(m['name'].split('—')[1].strip())}", s_tbl_cell),
                Paragraph(f"<b>{escape(m['fields'])}</b>", s_tbl_cell),
                Paragraph(escape(m["summary"]), s_tbl_cell),
            ]
        )
    m_tbl = Table(m_rows, colWidths=[54 * mm, 44 * mm, usable_w - 98 * mm], repeatRows=1)
    m_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#117864")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F7")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D5D8DC")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(m_tbl)
    story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("3. How Everything Connects End-to-End (Our Mid-Week-2 Goal)", s_h2))
    story.append(
        Paragraph(
            "<b>Database &amp; 50 Hz Sensors</b> (M6, M5)  ->  <b>Gait Analysis &amp; 3D Human+Exo Simulation</b> (M3)  ->  "
            "<b>Personalized ML Forecast &amp; Plan Ranking</b> (M2)  ->  <b>RAG + LLM Research Explanations</b> (M1)  ->  "
            "<b>Doctor Dashboard, Approval &amp; 1-Page PDF Report</b> (M4).",
            s_body,
        )
    )
    story.append(
        Paragraph(
            "<i>Note: Our SQLite database (60 patients, 500 sessions), 4,456 Q1/Q2 papers, 30 simulated patient timelines, "
            "real IMU walking data, and motor bearing vibration files are already downloaded and ready in the project folder.</i>",
            s_body,
        )
    )

    # ==================== PAGES 2..7: 1 PAGE PER MEMBER ====================
    for m in MEMBERS:
        story.append(PageBreak())
        accent = colors.HexColor(m["accent"])
        bg = colors.HexColor(m["bg"])

        banner = Table(
            [
                [Paragraph(escape(m["name"]), s_mem_banner)],
                [
                    Paragraph(
                        f"<b>What You Do:</b> {escape(m['summary'])}<br/>"
                        f"<b>Your Fields:</b> {escape(m['fields'])}<br/>"
                        f"<b>Tools You Use:</b> {escape(m['tools'])}",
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
                f"FieldBadge_{m['name'][:8]}_{t['title'][:4]}",
                parent=s_card_badge,
                textColor=accent,
            )
            hdr_row = Table(
                [
                    [
                        Paragraph(f"{escape(t['title'])}  ({escape(t['wk'])})", s_card_title),
                        Paragraph(f"[{escape(t['field'])}]", badge_style),
                    ]
                ],
                colWidths=[usable_w * 0.62 - 6 * mm, usable_w * 0.38 - 2 * mm],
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
                f"<b>How to do it:</b> {escape(t['how_done'])}<br/>"
                f"<b>How it works:</b> {escape(t['how_works'])}<br/>"
                f"<b>Tools:</b> {escape(t['tools'])}",
                s_card_line,
            )

            card = Table([[hdr_row], [body_para]], colWidths=[usable_w])
            card.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), bg),
                        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                        ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#AEB6BF")),
                        ("LINEBEFORE", (0, 0), (0, -1), 3.0, accent),
                        ("LINEBELOW", (0, 0), (-1, 0), 0.4, colors.HexColor("#D5D8DC")),
                        ("TOPPADDING", (0, 0), (-1, -1), 4.3),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.3),
                        ("LEFTPADDING", (0, 0), (-1, -1), 8),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                    ]
                )
            )
            story.append(KeepTogether([card, Spacer(1, 3 * mm)]))

    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)


def write_notion_csv(out_path: Path) -> None:
    """Write a clean, simple, Member-ordered CSV ready for 1-click Notion import."""
    fields = [
        "Task",
        "Member",
        "Field",
        "Week",
        "How to Do It",
        "How It Works",
        "Tools",
        "Status",
    ]
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for m_idx, m in enumerate(MEMBERS, start=1):
            for t_idx, t in enumerate(m["tasks"], start=1):
                clean_title = re.sub(r"^\d+\.\s*", "", t["title"]).strip()
                writer.writerow(
                    {
                        "Task": f"M{m_idx}-{t_idx} · {clean_title}",
                        "Member": m["name"],
                        "Field": t["field"],
                        "Week": t["wk"],
                        "How to Do It": t["how_done"],
                        "How It Works": t["how_works"],
                        "Tools": t["tools"],
                        "Status": "Not Started",
                    }
                )


def main() -> None:
    out_pdf = PROJECT_ROOT / "Cosmos_Bionics_Digital_Twin_Easy_Field_Guide.pdf"
    out_csv = PROJECT_ROOT / "TASKS_3_WEEKS.csv"
    build_pdf(out_pdf)
    write_notion_csv(out_csv)
    print(f"Wrote: {out_pdf} ({out_pdf.stat().st_size:,} bytes)")
    print(f"Wrote: {out_csv} ({out_csv.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
