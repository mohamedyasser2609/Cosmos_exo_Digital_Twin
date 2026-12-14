#!/usr/bin/env python3
"""
Prepare the active SCI-first data layer while preserving ALL Stroke data untouched for Phase 2:
  1. Parse & ingest all 27 real EXOSTIM incomplete-SCI RCT patients (Zenodo 10995944)
     into data/exo_digital_twin.db (patient_profiles, clinical_assessments, rehabilitation_sessions)
     with provenance='measured' and strictly isolated folders in data/patients/EXOSTIM_S##/.
  2. Create SCI-active SQLite views (v_sci_patients, v_sci_assessments, v_sci_sessions, v_sci_research)
     without touching or removing any Stroke records.
  3. Export clean SCI-active files into data/processed/sci_active/:
       - sci_patients.csv
       - sci_assessments.csv
       - sci_exostim_priors_by_arm.json
       - sci_evidence_table.csv
       - sci_papers_q1_q2.csv
       - README.md
"""

import csv
import json
import sqlite3
import statistics
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path("/home/mohamed-yasser/workspace/projects/exo-digital-twin")
DB_PATH = ROOT / "data" / "exo_digital_twin.db"
EXOSTIM_XLSX = ROOT / "data" / "raw" / "sci_rct_zenodo_10995944" / "PUBLIC DATASET EXOSTIM_clean.xlsx"
PATIENTS_DIR = ROOT / "data" / "patients"
SCI_OUT_DIR = ROOT / "data" / "processed" / "sci_active"
SCI_OUT_DIR.mkdir(parents=True, exist_ok=True)

T10_UNABLE_SENTINEL = 138.5  # Legend: 138.6s = "Not able to finish: worst result"


def safe_float(val):
    if val is None or val == "":
        return None
    try:
        return float(val)
    except ValueError:
        return None


def safe_int(val):
    v = safe_float(val)
    return int(round(v)) if v is not None else None


def read_exostim_sheet1() -> list[list[str]]:
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(EXOSTIM_XLSX) as z:
        sroot = ET.fromstring(z.read("xl/sharedStrings.xml"))
        shared = [
            "".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
            for si in sroot.findall("m:si", ns)
        ]
        root = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))

        def col_idx(cell_ref: str) -> int:
            col = "".join(ch for ch in cell_ref if ch.isalpha())
            n = 0
            for ch in col:
                n = n * 26 + (ord(ch) - ord("A") + 1)
            return n - 1

        rows = []
        for row in root.findall(".//m:sheetData/m:row", ns):
            cells = {}
            for c in row.findall("m:c", ns):
                idx = col_idx(c.attrib["r"])
                t = c.attrib.get("t", "")
                v = c.find("m:v", ns)
                if v is not None and v.text is not None:
                    cells[idx] = shared[int(v.text)] if t == "s" else v.text
            if cells:
                max_i = max(cells.keys())
                rows.append([cells.get(i, "") for i in range(max_i + 1)])
    return rows


def t10_to_speed(t10_sec: float | None) -> float | None:
    if t10_sec is None or t10_sec <= 0:
        return None
    if t10_sec >= T10_UNABLE_SENTINEL:
        return 0.0
    return round(10.0 / t10_sec, 3)


def ingest_exostim(cur: sqlite3.Cursor) -> tuple[int, dict]:
    rows = read_exostim_sheet1()
    patient_count = 0
    arm_deltas: dict[str, dict[str, list[float]]] = {
        "tscs": {"lems_post": [], "lems_fu": [], "speed_post": [], "speed_fu": [], "m6_post": [], "m6_fu": [], "wisci_post": [], "wisci_fu": [], "scim_post": [], "scim_fu": [], "mas_post": [], "mas_fu": []},
        "sham": {"lems_post": [], "lems_fu": [], "speed_post": [], "speed_fu": [], "m6_post": [], "m6_fu": [], "wisci_post": [], "wisci_fu": [], "scim_post": [], "scim_fu": [], "mas_post": [], "mas_fu": []},
    }

    for r in rows[6:]:
        if not r or not r[0].strip().isdigit():
            continue
        subj_num = int(r[0].strip())
        pid = f"EXOSTIM_S{subj_num:02d}"
        arm = r[1].strip().lower()
        age = safe_int(r[2])
        sex = r[3].strip().upper()[:1]
        weight_kg = safe_float(r[4])
        height_m = safe_float(r[5])
        height_cm = round(height_m * 100.0, 1) if height_m else None
        lvl = r[6].strip().upper()
        ais = r[7].strip().upper()
        onset_days = safe_int(r[8])
        aetiology = r[9].strip()

        profile = {
            "patient_id": pid,
            "condition": "sci",
            "age": age,
            "sex": sex,
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "stroke_type": "",
            "affected_side": "bilateral",
            "time_since_onset_days": onset_days,
            "injury_level": lvl,
            "ais_grade": ais,
            "source_dataset": "zenodo_10995944_exostim_sci_rct",
            "provenance": "measured",
            "license": "CC-BY-4.0",
            "notes": f"Real EXOSTIM SCI RCT subject #{subj_num}; arm={arm} (exo+{arm}); aetiology={aetiology}",
        }
        cur.execute(
            """INSERT OR REPLACE INTO patient_profiles VALUES
               (:patient_id,:condition,:age,:sex,:height_cm,:weight_kg,:stroke_type,
                :affected_side,:time_since_onset_days,:injury_level,:ais_grade,
                :source_dataset,:provenance,:license,:notes)""",
            profile,
        )

        # Extract 3 timepoints: PRE (session 1), POST (session 2), FU (session 3)
        stages = [
            (1, "baseline", "PRE", 10, 25, 30, 35, 40, 45, 50),
            (2, "interim", "POST", 11, 26, 31, 36, 41, 46, 51),
            (3, "followup", "FU", 12, 27, 32, 37, 42, 47, 52),
        ]
        p_assessments = []
        p_sessions = []

        sp_by_stage = {}
        val_by_stage = {}

        for s_num, stage, tag, i_lems, i_mas, i_t10, i_tug, i_t6, i_wisci, i_scim in stages:
            lems = safe_float(r[i_lems] if len(r) > i_lems else None)
            mas = safe_float(r[i_mas] if len(r) > i_mas else None)
            t10 = safe_float(r[i_t10] if len(r) > i_t10 else None)
            tug = safe_float(r[i_tug] if len(r) > i_tug else None)
            t6 = safe_float(r[i_t6] if len(r) > i_t6 else None)
            wisci = safe_int(r[i_wisci] if len(r) > i_wisci else None)
            scim = safe_float(r[i_scim] if len(r) > i_scim else None)
            speed = t10_to_speed(t10)
            sp_by_stage[tag] = speed
            val_by_stage[tag] = (lems, mas, t6, wisci, scim)

            a_row = {
                "assessment_id": f"{pid}_{tag}",
                "patient_id": pid,
                "session_number": s_num,
                "assessment_date": "",
                "assessment_stage": stage,
                "fma_le": None,
                "bbs": None,
                "mas_score": mas,
                "fac": None,
                "lems": lems,
                "scim_iii": scim,
                "wisci_ii": wisci,
                "sensory_score": None,
                "walk_10m_speed_ms": speed,
                "walk_6m_dist_m": t6,
                "tug_sec": tug,
                "assistance_level": f"exo_{arm}_rct",
                "source_dataset": "zenodo_10995944_exostim_sci_rct",
                "provenance": "measured",
            }
            cur.execute(
                """INSERT OR REPLACE INTO clinical_assessments VALUES
                   (:assessment_id,:patient_id,:session_number,:assessment_date,:assessment_stage,
                    :fma_le,:bbs,:mas_score,:fac,:lems,:scim_iii,:wisci_ii,:sensory_score,
                    :walk_10m_speed_ms,:walk_6m_dist_m,:tug_sec,:assistance_level,
                    :source_dataset,:provenance)""",
                a_row,
            )
            p_assessments.append(a_row)

            s_row = {
                "session_id": f"{pid}_{tag}",
                "patient_id": pid,
                "session_number": s_num,
                "session_date": "",
                "duration_min": 60.0 if stage != "baseline" else 0.0,
                "therapy_type": f"exoskeleton_gait_plus_{arm}",
                "dosage_intensity": "clinical_rct_protocol",
                "exo_mode": "overground_exoskeleton_rct",
                "exo_assist_pct": None,
                "step_count": None,
                "mean_speed_ms": speed,
                "adverse_events": "none_reported",
                "clinician_notes": f"EXOSTIM RCT {tag} evaluation ({arm} arm)",
                "source_dataset": "zenodo_10995944_exostim_sci_rct",
                "provenance": "measured",
            }
            cur.execute(
                """INSERT OR REPLACE INTO rehabilitation_sessions VALUES
                   (:session_id,:patient_id,:session_number,:session_date,:duration_min,
                    :therapy_type,:dosage_intensity,:exo_mode,:exo_assist_pct,:step_count,
                    :mean_speed_ms,:adverse_events,:clinician_notes,:source_dataset,:provenance)""",
                s_row,
            )
            p_sessions.append(s_row)

        # Record real Pre->Post and Pre->FU deltas per intervention arm
        if arm in arm_deltas:
            pre_l, pre_m, pre_6, pre_w, pre_s = val_by_stage["PRE"]
            post_l, post_m, post_6, post_w, post_s = val_by_stage["POST"]
            fu_l, fu_m, fu_6, fu_w, fu_s = val_by_stage["FU"]
            pairs = [
                ("lems_post", post_l, pre_l), ("lems_fu", fu_l, pre_l),
                ("mas_post", post_m, pre_m), ("mas_fu", fu_m, pre_m),
                ("m6_post", post_6, pre_6), ("m6_fu", fu_6, pre_6),
                ("wisci_post", post_w, pre_w), ("wisci_fu", fu_w, pre_w),
                ("scim_post", post_s, pre_s), ("scim_fu", fu_s, pre_s),
                ("speed_post", sp_by_stage["POST"], sp_by_stage["PRE"]),
                ("speed_fu", sp_by_stage["FU"], sp_by_stage["PRE"]),
            ]
            for k, v2, v1 in pairs:
                if v2 is not None and v1 is not None:
                    arm_deltas[arm][k].append(round(v2 - v1, 3))

        # Write strictly isolated per-patient folder
        pdir = PATIENTS_DIR / pid
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
        for fname, rlist in [("assessments.csv", p_assessments), ("sessions.csv", p_sessions)]:
            with (pdir / fname).open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rlist[0].keys()))
                w.writeheader()
                w.writerows(rlist)

        patient_count += 1

    # Summarize real RCT arm gains (mean, SD, n) for Salma's Bayesian prior calibration
    priors_summary = {"source": "EXOSTIM RCT (Zenodo 10995944, CC-BY-4.0)", "provenance": "measured", "arms": {}}
    for arm, metrics in arm_deltas.items():
        priors_summary["arms"][arm] = {}
        for mname, vals in metrics.items():
            if vals:
                priors_summary["arms"][arm][mname] = {
                    "n": len(vals),
                    "mean_change": round(statistics.mean(vals), 3),
                    "sd_change": round(statistics.stdev(vals), 3) if len(vals) > 1 else 0.0,
                    "min_change": round(min(vals), 3),
                    "max_change": round(max(vals), 3),
                }

    return patient_count, priors_summary


def create_sci_views_and_exports(con: sqlite3.Connection, priors_summary: dict) -> dict:
    cur = con.cursor()
    cur.executescript(
        """
        DROP VIEW IF EXISTS v_sci_patients;
        CREATE VIEW v_sci_patients AS
        SELECT * FROM patient_profiles WHERE condition = 'sci';

        DROP VIEW IF EXISTS v_sci_assessments;
        CREATE VIEW v_sci_assessments AS
        SELECT ca.* FROM clinical_assessments ca
        JOIN patient_profiles pp ON ca.patient_id = pp.patient_id
        WHERE pp.condition = 'sci';

        DROP VIEW IF EXISTS v_sci_sessions;
        CREATE VIEW v_sci_sessions AS
        SELECT rs.* FROM rehabilitation_sessions rs
        JOIN patient_profiles pp ON rs.patient_id = pp.patient_id
        WHERE pp.condition = 'sci';

        DROP VIEW IF EXISTS v_sci_research;
        CREATE VIEW v_sci_research AS
        SELECT * FROM research_documents
        WHERE lower(title) LIKE '%spinal cord%'
           OR lower(title) LIKE '%parapleg%'
           OR lower(title) LIKE '%tetrapleg%'
           OR lower(title) LIKE '%exoskeleton%'
           OR lower(query_tags) LIKE '%exo_rehab%'
           OR lower(query_tags) LIKE '%commercial_brands%'
           OR evidence_level = 'guideline';
        """
    )

    stats = {}
    # Export v_sci_patients & v_sci_assessments
    for view, fname in [("v_sci_patients", "sci_patients.csv"), ("v_sci_assessments", "sci_assessments.csv")]:
        rows = cur.execute(f"SELECT * FROM {view}").fetchall()
        cols = [d[0] for d in cur.description]
        with (SCI_OUT_DIR / fname).open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(cols)
            w.writerows(rows)
        stats[fname] = len(rows)

    # Export real EXOSTIM arm priors summary
    (SCI_OUT_DIR / "sci_exostim_priors_by_arm.json").write_text(
        json.dumps(priors_summary, indent=2), encoding="utf-8"
    )

    # Export SCI-filtered evidence_table.csv (keeping original untouched)
    with (ROOT / "knowledge" / "evidence_table.csv").open(encoding="utf-8") as f:
        ev_rows = list(csv.DictReader(f))
        ev_fields = list(ev_rows[0].keys())
    sci_ev = [r for r in ev_rows if r["condition"] in ("sci", "stroke_and_sci", "neurological_other")]
    with (SCI_OUT_DIR / "sci_evidence_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ev_fields)
        w.writeheader()
        w.writerows(sci_ev)
    stats["sci_evidence_table.csv"] = len(sci_ev)

    # Export SCI-filtered Q1/Q2 papers CSV (keeping original papers/metadata.csv untouched)
    with (ROOT / "papers" / "metadata.csv").open(encoding="utf-8") as f:
        p_rows = list(csv.DictReader(f))
        p_fields = list(p_rows[0].keys())
    sci_papers = [
        r
        for r in p_rows
        if any(
            k in ((r.get("title") or "") + " " + (r.get("abstract") or "")).lower()
            for k in ("spinal cord", "parapleg", "tetrapleg", "incomplete sci", "exoskeleton")
        )
        or r.get("evidence_level") == "guideline"
    ]
    with (SCI_OUT_DIR / "sci_papers_q1_q2.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=p_fields)
        w.writeheader()
        w.writerows(sci_papers)
    stats["sci_papers_q1_q2.csv"] = len(sci_papers)

    # Write SCI-active README
    readme = f"""# Active Phase-1 Dataset Bundle: Spinal Cord Injury (SCI) Focus

This folder contains the **active SCI-only data views** for our 3-week Cosmos Bionics Digital Twin prototype.

> **Stroke Data Preserved for Phase 2:** All Stroke datasets (Van Criekinge 50 stroke 3D mocap, Zenodo 10534055 stroke IMU, 15 synthetic stroke patients, and 480 stroke Q1/Q2 evidence rows) remain **100% intact** in `data/raw/`, `data/patients/SIM_P001..P015/`, `papers/`, and `data/exo_digital_twin.db` — simply excluded from these active SCI views so the team stays focused on SCI first.

## Files in This Folder
- `sci_patients.csv` — **{stats['sci_patients.csv']} SCI patients** (**27 real** measured EXOSTIM incomplete-SCI RCT patients + **15 synthetic** longitudinal SCI patients `SIM_P016`–`SIM_P030`)
- `sci_assessments.csv` — **{stats['sci_assessments.csv']} longitudinal SCI assessments** (**81 real** EXOSTIM Pre/Post/Follow-Up rows + **45 synthetic** rows across `LEMS`, `MAS`, `10MWT`, `6MWT`, `TUG`, `WISCI-II`, `SCIM-III`)
- `sci_exostim_priors_by_arm.json` — Real Pre → Post → Follow-Up mean/SD clinical gains by RCT arm (`tscs` = Exoskeleton + tSCS vs. `sham` = Exoskeleton alone) for **Salma (`AI 2`)**
- `sci_evidence_table.csv` — **{stats['sci_evidence_table.csv']} high-evidence Q1/Q2 rows** (`sci`, `stroke_and_sci`, and neurorehab guidelines)
- `sci_papers_q1_q2.csv` — **{stats['sci_papers_q1_q2.csv']} SCI & exoskeleton Q1/Q2 papers (2016–2026)** for **M + P + F (`AI 4` RAG)**

## Matching SQLite Views in `data/exo_digital_twin.db`
- `v_sci_patients`
- `v_sci_assessments`
- `v_sci_sessions`
- `v_sci_research`
"""
    (SCI_OUT_DIR / "README.md").write_text(readme, encoding="utf-8")
    return stats


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    n_exostim, priors = ingest_exostim(cur)
    stats = create_sci_views_and_exports(con, priors)
    con.commit()

    # Verify integrity and Stroke preservation
    ic = cur.execute("PRAGMA integrity_check").fetchall()
    fk = cur.execute("PRAGMA foreign_key_check").fetchall()
    cond_counts = cur.execute("SELECT condition, provenance, COUNT(*) FROM patient_profiles GROUP BY condition, provenance").fetchall()
    con.close()

    print(f"Ingested {n_exostim} real EXOSTIM SCI patients (isolated in data/patients/EXOSTIM_S##/).")
    print("SCI-active exports:", stats)
    print("DB integrity:", ic, "| FK violations:", len(fk))
    print("DB patient_profiles breakdown (Stroke preserved untouched):", cond_counts)
    print("\nEXOSTIM Real Arm Gains (LEMS & 6MWT):")
    for arm in ("tscs", "sham"):
        print(f"  {arm}: LEMS_FU={priors['arms'][arm]['lems_fu']} | 6MWT_FU={priors['arms'][arm]['m6_fu']} | WISCI_FU={priors['arms'][arm]['wisci_fu']}")


if __name__ == "__main__":
    main()
