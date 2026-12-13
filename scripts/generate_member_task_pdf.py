#!/usr/bin/env python3
"""
Generate a Member-Based PDF edition of the finalized v2 36-Task Plan:
  Cosmos_Bionics_Digital_Twin_Member_Task_Plan.pdf

Keeps Cosmos_Bionics_Digital_Twin_3_Week_Task_Plan.pdf untouched and reuses the
exact same MEMBERS and TASKS definitions from generate_task_plan_docs.py,
reorganized by Member (Member 1 through Member 6, ordered Week 1 -> Week 3).
"""

import sys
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

SCRIPTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

from generate_task_plan_docs import MEMBERS, TASKS  # noqa: E402

MEMBER_COLORS = {
    "M1": {"accent": "#1B4F72", "bg": "#EBF5FB"},
    "M2": {"accent": "#117864", "bg": "#E8F8F5"},
    "M3": {"accent": "#7D3C98", "bg": "#F5EEF8"},
    "M4": {"accent": "#B9770E", "bg": "#FEF9E7"},
    "M5": {"accent": "#922B21", "bg": "#FDEDEC"},
    "M6": {"accent": "#1F618D", "bg": "#EAF2F8"},
}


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
        "Cosmos Bionics Exoskeleton Digital Twin & AI Copilot — Member-Based Task Plan (v2: 6 Tasks per Member)",
    )
    canvas.drawRightString(A4[0] - 15 * mm, 7.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def write_member_pdf(out_path: Path) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=14 * mm,
        bottomMargin=16 * mm,
        title="Cosmos Bionics Digital Twin — Member-Based 3-Week Task Plan (v2)",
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
    s_mem_banner = ParagraphStyle(
        "MemBanner",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=12.2,
        leading=15.5,
        textColor=colors.white,
        spaceAfter=0,
    )
    s_mem_meta = ParagraphStyle(
        "MemMeta",
        parent=s_body,
        fontSize=8.4,
        leading=11.6,
        textColor=colors.HexColor("#1C2833"),
        spaceAfter=0,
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

    # Cover / Page 1 Overview (matches v2 week-based PDF)
    hero = Table(
        [
            [
                Paragraph(
                    "Cosmos Bionics Exoskeleton Digital Twin &amp; AI Copilot (Member Edition)",
                    s_title,
                )
            ],
            [
                Paragraph(
                    "3-Week Prototype Execution Plan — Organized by Team Member (6 Module Owners × 6 Tasks Each = 36 Tasks)",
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

    story.append(Paragraph("1. Verified On-Disk Repository Baseline (Audited Before Sprint Start)", s_h2))
    bullets_done = [
        "<b>SQLite Database (data/exo_digital_twin.db — 9 Tables):</b> Verified 60 patients, 500 sessions, 90 assessments, 40 real Zenodo foot-IMU &amp; PhysioNet gait records, 2,400 50 Hz telemetry rows, 461 maintenance records, and 4,456 Q1/Q2 papers with strict provenance columns.",
        "<b>Knowledge Base &amp; Raw Files Verified on Disk:</b> 614 OA full-text XMLs, <i>evidence_table.csv</i> (624 rows), <i>clinical_assessments_manual.json</i> (10 scales + MCIDs), <i>safety_contraindications.json</i>, 30 isolated patient folders, 150 Zenodo files, 43 PhysioNet files, and 161 CWRU bearing <i>.mat</i> files.",
    ]
    for b in bullets_done:
        story.append(Paragraph(f"&bull; {b}", s_bullet))

    story.append(Paragraph("2. Member Directory, Task Roster &amp; Mandatory Week-1 Gates", s_h2))
    story.append(
        Paragraph(
            "Each member owns <b>one module (6 tasks: 2 in Week 1, 2 in Week 2, 2 in Week 3)</b>. Members pull cross-module tasks <b>only after</b> passing their Week-1 Minimum Deliverable gate. <b>Mid-Week-2 North-Star Milestone:</b> run <b>one complete patient journey end-to-end</b> across all 6 modules before polishing secondary views.",
            s_body,
        )
    )

    m_rows = [
        [
            Paragraph("Module Owner", s_tbl_hdr),
            Paragraph("6 Assigned Tasks (2/wk)", s_tbl_hdr),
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

    story.append(Paragraph("3. Core Scientific, Clinical &amp; Engineering Guardrails", s_h2))
    guardrails = [
        "<b>Data Suitability &amp; Provenance:</b> Audit completeness first (W1-11)—use multi-session cohorts for trajectory calibration and 1–2 visit Zenodo/PhysioNet records for real-sensor gait validation. Display provenance &amp; data-sufficiency badges on every forecast.",
        "<b>Stratified Priors &amp; Fixed FITT Catalog:</b> Never pool Stroke with SCI or mix outcome scales; preserve primary-RCT sample sizes/SDs (W1-03); rank only pre-validated guideline FITT templates filtered by safety rules—never LLM-invented regimens (W2-02).",
        "<b>Honest Hardware Framing &amp; Technical Defense:</b> Frame CWRU as a transferable bearing benchmark and keep 65 C / current in <i>config/device_limits.yaml</i> as simulated demo thresholds until Cosmos OEM specs are supplied. Store calibration, stratified MAE, citation audit, isolation proof, CWRU metrics, and limitations in <i>docs/evaluation_metrics.md</i>.",
    ]
    for g in guardrails:
        story.append(Paragraph(f"&bull; {g}", s_bullet))

    # Member-by-member sections (M1 .. M6)
    for m in MEMBERS:
        story.append(PageBreak())
        mid = m["id"]
        pal = MEMBER_COLORS[mid]
        accent = colors.HexColor(pal["accent"])
        bg = colors.HexColor(pal["bg"])

        mem_tasks = [
            t for t in TASKS if t["owner"].startswith(f"{mid} ")
        ]
        mem_tasks.sort(key=lambda t: (t["week"], t["id"]))
        total_days = sum(float(t["effort"].split()[0]) for t in mem_tasks)

        banner = Table(
            [
                [
                    Paragraph(
                        f"{escape(m['name'])}  ({len(mem_tasks)} Tasks · ~{total_days:g} Effort-Days Across 3 Weeks)",
                        s_mem_banner,
                    )
                ],
                [
                    Paragraph(
                        f"<b>Mandatory Week-1 Minimum Deliverable:</b> {escape(m['w1_min'])}<br/>"
                        f"<b>Scope &amp; Scientific Guardrail:</b> {escape(m['guardrail'])}",
                        s_mem_meta,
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

        # Member's 6-task chronological summary table
        tbl_rows = [
            [
                Paragraph("Week", s_tbl_hdr),
                Paragraph("ID", s_tbl_hdr),
                Paragraph("Effort", s_tbl_hdr),
                Paragraph("Task Title", s_tbl_hdr),
                Paragraph("Depends On", s_tbl_hdr),
                Paragraph("Key Deliverable", s_tbl_hdr),
            ]
        ]
        for t in mem_tasks:
            tbl_rows.append(
                [
                    Paragraph(f"<b>Week {t['week']}</b>", s_tbl_cell),
                    Paragraph(f"<b>{escape(t['id'])}</b>", s_tbl_cell),
                    Paragraph(escape(t["effort"]), s_tbl_cell),
                    Paragraph(escape(t["title"]), s_tbl_cell),
                    Paragraph(escape(t["depends_on"]), s_tbl_cell),
                    Paragraph(escape(t["deliverable"]), s_tbl_cell),
                ]
            )

        summary_tbl = Table(
            tbl_rows,
            colWidths=[15 * mm, 13 * mm, 14 * mm, 53 * mm, 26 * mm, usable_w - 121 * mm],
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
        story.append(
            Paragraph(
                f"{escape(m['name'].split('—')[0].strip())} — Detailed Task Cards (Week 1 -> Week 3)",
                s_h2,
            )
        )
        story.append(Spacer(1, 1 * mm))

        for t in mem_tasks:
            badge_style = ParagraphStyle(
                f"MemBadge_{t['id']}",
                parent=s_card_badge,
                textColor=accent,
            )
            hdr_row = Table(
                [
                    [
                        Paragraph(f"{escape(t['id'])} — {escape(t['title'])}", s_card_title),
                        Paragraph(
                            f"Week {t['week']}  |  Effort: {escape(t['effort'])}  |  Dep: {escape(t['depends_on'])}",
                            badge_style,
                        ),
                    ]
                ],
                colWidths=[usable_w * 0.58 - 6 * mm, usable_w * 0.42 - 2 * mm],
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
    out_pdf = PROJECT_ROOT / "Cosmos_Bionics_Digital_Twin_Member_Task_Plan.pdf"
    write_member_pdf(out_pdf)
    print(f"Wrote: {out_pdf} ({out_pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
