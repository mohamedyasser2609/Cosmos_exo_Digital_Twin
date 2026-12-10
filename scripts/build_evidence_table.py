#!/usr/bin/env python3
"""
1. Archive pre-2016 Q1/Q2 papers into papers/archive_2005_2015_q1q2.csv and
   filter active metadata.csv / q1_papers.csv / q2_papers.csv / core_papers.csv
   to 2016-onward Q1/Q2 papers.
2. Extract a structured clinical evidence table (knowledge/evidence_table.csv & .json)
   from high-evidence Q1 guidelines, systematic reviews/meta-analyses, and RCTs
   (using abstracts and full-text XMLs where available).
"""

import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path("/home/mohamed-yasser/workspace/projects/exo-digital-twin")
PAPERS_DIR = ROOT / "papers"
KNOWLEDGE_DIR = ROOT / "knowledge"
KNOWLEDGE_DIR.mkdir(parents=True, exist_ok=True)

OUTCOME_PATTERNS = {
    "10MWT": r"\b(?:10[\s-]*m(?:eter|etre)?\s*walk|10mwt)\b",
    "6MWT": r"\b(?:6[\s-]*min(?:ute)?\s*walk|6mwt)\b",
    "BBS": r"\b(?:berg\s*balance|bbs)\b",
    "FMA-LE": r"\b(?:fugl[\s-]*meyer|fma[\s-]*le|fm[\s-]*le)\b",
    "TUG": r"\b(?:timed\s*up\s*and\s*go|\btug\b)\b",
    "FAC": r"\b(?:functional\s*ambulation\s*categor|fac\b)\b",
    "WISCI-II": r"\b(?:wisci|walking\s*index\s*for\s*spinal)\b",
    "LEMS": r"\b(?:lower\s*extremity\s*motor\s*score|\blems\b)\b",
    "SCIM-III": r"\b(?:scim|spinal\s*cord\s*independence)\b",
    "MAS": r"\b(?:modified\s*ashworth|\bmas\b)\b",
    "gait_speed": r"\b(?:gait\s*speed|walking\s*speed|walking\s*velocity)\b",
    "cadence": r"\bcadence\b",
    "symmetry": r"\b(?:symmetry|asymmetry)\b",
}

INTERVENTION_PATTERNS = {
    "powered_exoskeleton": r"\b(?:powered\s*exoskeleton|wearable\s*exoskeleton|overground\s*exoskeleton|ekso|rewalk|indego|atalante|hybrid\s*assistive\s*limb)\b",
    "robot_assisted_gait": r"\b(?:robot[\s-]*assisted\s*gait|lokomat|electromechanical[\s-]*assisted|end[\s-]*effector)\b",
    "treadmill_bwstt": r"\b(?:body[\s-]*weight[\s-]*supported|bwstt|treadmill\s*training)\b",
    "high_intensity_gait": r"\b(?:high[\s-]*intensity\s*(?:gait|locomotor|stepping|walking))\b",
    "overground_gait": r"\b(?:overground\s*(?:gait|walking|locomotor)\s*training)\b",
    "fes": r"\b(?:functional\s*electrical\s*stimulation|\bfes\b)\b",
    "afo": r"\b(?:ankle[\s-]*foot\s*orthos|\bafo\b)\b",
    "balance_training": r"\b(?:balance\s*training|postural\s*(?:control|training))\b",
    "conventional_physio": r"\b(?:conventional\s*(?:physical\s*therapy|physiotherapy|rehabilitation)|task[\s-]*specific\s*training)\b",
}

DOSAGE_RE = re.compile(
    r"(\b\d+(?:\.\d+)?(?:\s*[-–to]+\s*\d+(?:\.\d+)?)?\s*"
    r"(?:min(?:utes?)?|hours?|sessions?(?:\s*(?:per|/)\s*week)?|times?\s*(?:per|/)\s*week|days?\s*(?:per|/)\s*week|weeks?|months?)\b)",
    re.I,
)

EFFECT_RE = re.compile(
    r"(?:SMD|MD|WMD|OR|RR|HR|mean\s*difference|effect\s*size|p\s*[<≤=]\s*0\.\d+|"
    r"improv\w*\s+(?:by\s+)?\d+(?:\.\d+)?\s*(?:%|m/s|m\b|points?|seconds?)|"
    r"\+\s*\d+(?:\.\d+)?\s*(?:m/s|m\b|%)|"
    r"0\.\d+\s*m/s|\d+(?:\.\d+)?\s*m\s*\(95%\s*CI)",
    re.I,
)

ADVERSE_RE = re.compile(
    r"\b(adverse\s*events?|contraindications?|falls?|skin\s*(?:abrasion|lesion|irritation)|"
    r"fracture|orthostatic\s*hypotension|autonomic\s*dysreflexia|pain|fatigue|no\s*serious\s*adverse)\b",
    re.I,
)


def extract_condition(text: str) -> str:
    has_stroke = bool(re.search(r"\b(?:stroke|hemipleg\w*|hemipares\w*|post[\s-]*stroke)\b", text, re.I))
    has_sci = bool(re.search(r"\b(?:spinal\s*cord\s*injur\w*|parapleg\w*|tetrapleg\w*|\bsci\b)\b", text, re.I))
    if has_stroke and has_sci:
        return "stroke_and_sci"
    if has_stroke:
        return "stroke"
    if has_sci:
        return "sci"
    return "neurological_other"


def extract_stage(text: str) -> str:
    found = []
    if re.search(r"\bacute\b", text, re.I):
        found.append("acute")
    if re.search(r"\bsubacute\b", text, re.I):
        found.append("subacute")
    if re.search(r"\bchronic\b", text, re.I):
        found.append("chronic")
    return ";".join(found) if found else "unspecified"


def extract_xml_results_snippet(xml_path: Path) -> str:
    if not xml_path.exists():
        return ""
    try:
        root = ET.parse(xml_path).getroot()
        for sec in root.iter("sec"):
            title_el = sec.find("title")
            if title_el is not None and title_el.text and any(
                k in title_el.text.lower() for k in ("result", "conclusion", "finding")
            ):
                txt = re.sub(r"\s+", " ", " ".join(sec.itertext())).strip()
                if len(txt) > 100:
                    return txt[:2500]
    except Exception:
        return ""
    return ""


def best_effect_sentence(text: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    for s in sentences:
        if EFFECT_RE.search(s) and len(s) <= 380:
            return s.strip()
    for s in sentences:
        if re.search(r"\b(?:significant\w*\s+improv\w*|effective|recommend\w*)\b", s, re.I) and len(s) <= 380:
            return s.strip()
    return ""


def main() -> None:
    meta_path = PAPERS_DIR / "metadata.csv"
    with meta_path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        all_rows = list(reader)

    pre_2016 = [r for r in all_rows if int(r.get("year") or 0) < 2016]
    post_2016 = [r for r in all_rows if int(r.get("year") or 0) >= 2016]

    # Archive pre-2016 papers so nothing is lost
    with (PAPERS_DIR / "archive_2005_2015_q1q2.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(pre_2016)

    # Update active CSVs/JSONL to strictly 2016-onward Q1/Q2
    def write_subset(path: Path, subset: list[dict]) -> None:
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fieldnames)
            w.writeheader()
            w.writerows(subset)

    write_subset(PAPERS_DIR / "metadata.csv", post_2016)
    with (PAPERS_DIR / "metadata.jsonl").open("w", encoding="utf-8") as f:
        for r in post_2016:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    q1_2016 = [r for r in post_2016 if r["journal_quartile"] == "Q1"]
    q2_2016 = [r for r in post_2016 if r["journal_quartile"] == "Q2"]
    core_2016 = [
        r
        for r in post_2016
        if r["evidence_level"] in ("guideline", "meta-analysis/systematic review", "RCT")
        or "commercial_brands" in r["query_tags"]
        or "neurorehab_journals_core" in r["query_tags"]
    ]
    write_subset(PAPERS_DIR / "q1_papers.csv", q1_2016)
    write_subset(PAPERS_DIR / "q2_papers.csv", q2_2016)
    write_subset(PAPERS_DIR / "core_papers.csv", core_2016)

    print(
        f"2016+ filter applied: kept {len(post_2016)} (Q1={len(q1_2016)}, Q2={len(q2_2016)}, core={len(core_2016)}), "
        f"archived {len(pre_2016)} pre-2016 papers."
    )

    # Build structured clinical evidence table from high-evidence Q1/Q2 papers
    # (all guidelines, systematic reviews/meta-analyses, and RCTs in Q1 & Q2)
    candidates = [
        r
        for r in post_2016
        if r["evidence_level"] in ("guideline", "meta-analysis/systematic review", "RCT")
    ]
    candidates.sort(key=lambda r: (0 if r["journal_quartile"] == "Q1" else 1, -int(r["citations"] or 0)))

    evidence_rows = []
    cond_counts = Counter()
    int_counts = Counter()
    out_counts = Counter()

    for r in candidates:
        text = (r.get("title") or "") + ". " + (r.get("abstract") or "")
        ft_rel = r.get("fulltext_path", "").strip()
        if ft_rel and len(text) < 800:
            xml_snippet = extract_xml_results_snippet(PAPERS_DIR / ft_rel)
            if xml_snippet:
                text = text + " " + xml_snippet

        condition = extract_condition(text)
        if condition == "neurological_other" and r["evidence_level"] != "guideline":
            continue

        interventions = [k for k, pat in INTERVENTION_PATTERNS.items() if re.search(pat, text, re.I)]
        outcomes = [k for k, pat in OUTCOME_PATTERNS.items() if re.search(pat, text, re.I)]
        if not interventions and not outcomes and r["evidence_level"] != "guideline":
            continue

        dosage_hits = sorted(set(m.group(1).strip() for m in DOSAGE_RE.finditer(text)))[:6]
        effect_sent = best_effect_sentence(text)
        adv_matches = sorted(set(m.group(1).lower() for m in ADVERSE_RE.finditer(text)))[:5]

        row = {
            "uid": r["uid"],
            "doi": r["doi"],
            "year": int(r["year"] or 0),
            "journal": r["journal"],
            "journal_quartile": r["journal_quartile"],
            "sjr_score": r["sjr_score"],
            "evidence_level": r["evidence_level"],
            "citations": int(r["citations"] or 0),
            "title": r["title"],
            "condition": condition,
            "recovery_stage": extract_stage(text),
            "interventions": ";".join(interventions) if interventions else "general_rehab",
            "dosage_mentions": "; ".join(dosage_hits),
            "outcomes_measured": ";".join(outcomes),
            "reported_effect_snippet": effect_sent,
            "adverse_events_mentioned": "; ".join(adv_matches),
            "fulltext_available": "yes" if ft_rel else "no",
            "provenance": "published_aggregate",
        }
        evidence_rows.append(row)
        cond_counts[condition] += 1
        for iv in interventions:
            int_counts[iv] += 1
        for oc in outcomes:
            out_counts[oc] += 1

    ev_fields = list(evidence_rows[0].keys()) if evidence_rows else []
    with (KNOWLEDGE_DIR / "evidence_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=ev_fields)
        w.writeheader()
        w.writerows(evidence_rows)

    (KNOWLEDGE_DIR / "evidence_table.json").write_text(
        json.dumps(evidence_rows, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(f"Evidence table built: {len(evidence_rows)} structured clinical rows.")
    print("  By condition:", dict(cond_counts))
    print("  Top interventions:", int_counts.most_common(6))
    print("  Top outcomes:", out_counts.most_common(8))


if __name__ == "__main__":
    main()
