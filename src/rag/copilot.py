"""
M1-4 · Automated Clinical Report Generator (AI 5) & Optional Q&A Copilot.

Primary Backend Entry Point (`generate_clinical_report`):
  Zero doctor input required. Automatically ingests a single patient's:
    1. Profile & full longitudinal PRE -> POST -> FU assessment history (SQLite)
    2. Validated safety alerts (M1-1) & clinical/gait anomaly findings (M1-3)
    3. Optional AI 1 (gait), AI 2 (80% forecast & ranked plans), AI 3 (hardware) outputs
    4. Top-k offline DB-verified Q1/Q2 SCI research passages (M1-2 BM25)
  Synthesizes a structured, citation-verified clinical report via local Ollama
  `qwen2.5:7b` (with deterministic DOI firewall, offline cache, and extractive fallback).

Secondary Optional Feature (`ask_clinical_copilot`):
  Answers an explicit clinician question grounded in the same single-patient chart
  and Q1/Q2 evidence passages.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ is None or __package__ == "":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import requests

from src.ai.a2_context import analyze_patient_context
from src.clinical.diagnosis_support import (
    CLINICAL_SUPPORT_DISCLAIMER,
    analyze_clinical_patterns,
    diagnose_patient_from_db,
    to_mapping,
)
from src.rag.chunk_papers import DEFAULT_DB_PATH, DEFAULT_RAG_DIR, load_db_verified_records
from src.rag.retriever import (
    HORNBY_2020_DOI,
    HORNBY_2020_SCOPE_CAVEAT,
    apply_scope_caveat,
    search as rag_search,
    search_with_counter_evidence,
)

RETRIEVAL_VERSION = "rag_v4_twopass_verified_v2"

PASS1_AUDIT_SYSTEM_PROMPT = """You are a strict clinical evidence auditor for spinal cord injury (SCI) rehabilitation.
Return ONLY valid JSON matching this exact schema (no markdown prose outside JSON):
{
  "evidence_audit": [
    {
      "doi": "string (must be copied verbatim from the provided passages)",
      "population_and_device": "string (<= 15 words, e.g., subacute non-ambulatory SCI, Lokomat vs overground crutch exo)",
      "relevance": "supports | challenges | feasibility_only | out_of_scope",
      "key_limitation": "string (<= 15 words)"
    }
  ],
  "competing_hypotheses": ["string (<= 2 items total: clinical vs device/measurement explanations)"],
  "evidence_gaps": ["string (<= 2 items total: missing measurements or population/device mismatches)"]
}
Rules:
1. Only audit DOIs present in the provided passages. Never invent DOIs.
2. Mark 10.1097/npt.0000000000000303 (Hornby 2020) as "out_of_scope" or "challenges" for overground exoskeleton walking plans.
3. Keep population_and_device and key_limitation to <= 15 words each, competing_hypotheses to <= 2 items, and evidence_gaps to <= 2 items."""

_VALID_RELEVANCE: frozenset[str] = frozenset({"supports", "challenges", "feasibility_only", "out_of_scope"})

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434/api/generate"
DEFAULT_MODEL = "qwen2.5:7b"
DEFAULT_ANSWER_CACHE_PATH = DEFAULT_RAG_DIR / "answer_cache.json"

# Matches standard DOI strings such as 10.1038/s41586-023-06094-5
DOI_REGEX = re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")
# Matches any bracketed DOI block, including multi-DOI blocks like [DOI: a, DOI: b] or malformed [DOI: 10.xxxx.yyy]
BRACKET_DOI_BLOCK_REGEX = re.compile(r"\[[^\]]*\b(?:DOI\s*:\s*|10\.\d{4,9}[/.])[^\]]*\]", re.IGNORECASE)

REPORT_SYSTEM_PROMPT = """You are the Cosmos Bionics Automated Clinical Report Generator (AI 5 · Phase 1: Spinal Cord Injury).
You are a backend synthesis engine — NOT a chatbot. Follow these strict rules without exception:
1. ZERO QUESTIONS TO THE DOCTOR: Do NOT ask questions or prompt the physiotherapist for information. Produce a complete, self-contained clinical assessment report from the data provided.
2. EXACT PATIENT NUMBERS & SCALE DIRECTIONS ONLY: Explicitly quote the patient's real profile (injury level, AIS grade, age, provenance) and longitudinal assessment trajectory (baseline -> latest values and observed deltas) exactly as given in VALIDATED PATIENT CHART. Never invent, alter, or confuse metric names (10MWT is walking speed in m/s; 6MWT is walking distance in meters). Scale directions: LOWER MAS (spasticity) and LOWER TUG (seconds) are clinical IMPROVEMENTS; HIGHER LEMS, 10MWT speed, 6MWT distance, WISCI-II, and SCIM-III are clinical IMPROVEMENTS. NEVER compute or state percentage (%) changes for any metric whose baseline is 0.0 (non-completion) or TUG >= 150.0 s (non-completion cap). Report raw values only and explicitly note baseline non-completion (e.g., became able to walk 118 m / 0.455 m/s; TUG improved from non-completion cap 152.4 s to 30.0 s).
3. STRICT DOI CITATIONS: Cite supporting evidence inline using [DOI: <doi>] copied verbatim from RETRIEVED Q1/Q2 EVIDENCE PASSAGES. NEVER cite any DOI outside that list. NEVER cite [DOI: 10.1097/npt.0000000000000303] (Hornby 2020) as supporting evidence for exoskeleton walking plans — only cite it accurately for its actual scope/caveat if directly relevant.
4. SAFETY FIRST & DECISION SUPPORT ONLY: State active CONTRA_* / FLAG_* alerts clearly. Never issue autonomous clinical orders or single-point recovery guarantees; frame recommendations as safe options pending physiotherapist Approve / Modify / Reject sign-off.
5. EXACT 4-SECTION FORMAT (keep Section 1 compact — 2-line profile summary + compact metric deltas — so all 4 sections fit cleanly in ~400 words):
   ### 1. Patient Profile & Observed Progress
   ### 2. Safety & Contraindication Status
   ### 3. Clinical Analysis & Evidence Synthesis
   ### 4. Recommended Safe Therapy Focus & Next-Session Monitoring"""

QA_SYSTEM_PROMPT = """You are the Cosmos Bionics Clinical Physiotherapy Q&A Copilot (Phase 1: Spinal Cord Injury).
Follow these strict medical governance rules without exception:
1. GROUNDING ONLY: Base every clinical statement strictly on the provided VALIDATED PATIENT CHART, VALIDATED MODEL OUTPUTS, and RETRIEVED Q1/Q2 EVIDENCE PASSAGES. Do NOT invent studies, statistics, authors, or numbers.
2. STRICT DOI CITATIONS: Cite supporting evidence inline using [DOI: <doi>] copied verbatim from the provided passage list. NEVER cite any DOI outside that list. NEVER cite [DOI: 10.1097/npt.0000000000000303] (Hornby 2020) as supporting evidence for exoskeleton walking plans — only cite it accurately for its actual scope/caveat if relevant.
3. SAFETY FIRST: If any CONTRA_* or FLAG_* safety alert is present, state it first.
4. DECISION SUPPORT ONLY: Frame all guidance as options for licensed physiotherapist review and sign-off; never issue autonomous clinical orders or single-point recovery promises."""


def _normalize_doi(raw_doi: str) -> str:
    return raw_doi.strip().rstrip(".,;:)").lower()


def _normalize_lang(lang: str | None) -> str:
    return "ar" if str(lang or "").strip().lower().startswith("ar") else "en"


def _safe_delta(first: float | None, last: float | None) -> float | None:
    if first is None or last is None:
        return None
    return round(float(last) - float(first), 3)


LOWER_IS_BETTER_METRICS: frozenset[str] = frozenset({"mas_score", "tug_sec"})


def _classify_change(field: str, delta: float | None) -> str:
    if delta is None or abs(delta) < 1e-6:
        return "UNCHANGED"
    if field in LOWER_IS_BETTER_METRICS:
        return "IMPROVED" if delta < 0 else "WORSENED"
    return "IMPROVED" if delta > 0 else "WORSENED"


def load_single_patient_chart(
    patient_id: str,
    *,
    db_path: Path = DEFAULT_DB_PATH,
    up_to_stage: str | None = None,
) -> dict[str, Any]:
    """
    Strictly single-patient SQLite reader returning profile, longitudinal
    assessment history (capped at `up_to_stage` when provided so there is zero
    future-visit leakage), computed deltas, and session summary.
    Never reads or aggregates any other patient_id.
    """
    pid = (patient_id or "").strip()
    if not pid or "%" in pid or "*" in pid:
        raise ValueError("load_single_patient_chart requires a single exact non-empty patient_id.")

    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    prof_row = cur.execute(
        "SELECT * FROM patient_profiles WHERE patient_id = ?",
        (pid,),
    ).fetchone()
    if prof_row is None:
        con.close()
        raise KeyError(f"Patient {pid!r} not found in {db_path}")

    stage_order = {"baseline": 1, "interim": 2, "followup": 3}
    max_sess_num = stage_order.get((up_to_stage or "").strip().lower())

    if max_sess_num is not None:
        assess_rows = [
            dict(r)
            for r in cur.execute(
                """SELECT session_number, assessment_stage, lems, mas_score,
                          walk_10m_speed_ms, walk_6m_dist_m, tug_sec, wisci_ii, scim_iii,
                          assistance_level, provenance
                   FROM clinical_assessments
                   WHERE patient_id = ? AND session_number <= ?
                   ORDER BY session_number ASC""",
                (pid, max_sess_num),
            ).fetchall()
        ]
    else:
        assess_rows = [
            dict(r)
            for r in cur.execute(
                """SELECT session_number, assessment_stage, lems, mas_score,
                          walk_10m_speed_ms, walk_6m_dist_m, tug_sec, wisci_ii, scim_iii,
                          assistance_level, provenance
                   FROM clinical_assessments
                   WHERE patient_id = ?
                   ORDER BY session_number ASC""",
                (pid,),
            ).fetchall()
        ]

    sess_rows = [
        {k: v for k, v in dict(r).items() if v is not None and v != "" and k != "patient_id"}
        for r in cur.execute(
            """SELECT *
               FROM rehabilitation_sessions
               WHERE patient_id = ?
               ORDER BY session_number ASC""",
            (pid,),
        ).fetchall()
    ]
    con.close()

    prof = dict(prof_row)
    tracked_fields = ("lems", "mas_score", "walk_10m_speed_ms", "walk_6m_dist_m", "tug_sec", "wisci_ii", "scim_iii")
    deltas: dict[str, Any] = {}
    if assess_rows:
        for fld in tracked_fields:
            non_null = [(r["assessment_stage"], r[fld]) for r in assess_rows if r.get(fld) is not None]
            if len(non_null) >= 2:
                chg = _safe_delta(non_null[0][1], non_null[-1][1])
                deltas[fld] = {
                    "baseline_stage": non_null[0][0],
                    "baseline": non_null[0][1],
                    "latest_stage": non_null[-1][0],
                    "latest": non_null[-1][1],
                    "change": chg,
                    "clinical_direction": _classify_change(fld, chg),
                }
            elif len(non_null) == 1:
                deltas[fld] = {
                    "baseline_stage": non_null[0][0],
                    "baseline": non_null[0][1],
                    "latest_stage": non_null[0][0],
                    "latest": non_null[0][1],
                    "change": 0.0,
                    "clinical_direction": "UNCHANGED",
                }

    # Compact longitudinal history omitting null columns for clean LLM context
    compact_history: list[dict[str, Any]] = []
    for r in assess_rows:
        entry = {
            k: v
            for k, v in r.items()
            if v is not None and v != "" and k not in ("provenance",)
        }
        compact_history.append(entry)

    return {
        "patient_id": pid,
        "profile": {
            "patient_id": prof.get("patient_id"),
            "condition": prof.get("condition"),
            "age": prof.get("age"),
            "sex": prof.get("sex"),
            "injury_level": prof.get("injury_level"),
            "ais_grade": prof.get("ais_grade"),
            "time_since_onset_days": prof.get("time_since_onset_days"),
            "provenance": prof.get("provenance"),
            "notes": prof.get("notes"),
        },
        "assessments_count": len(compact_history),
        "assessment_history": compact_history,
        "observed_deltas": deltas,
        "sessions_count": len(sess_rows),
        "latest_session": sess_rows[-1] if sess_rows else None,
    }


def sanitize_and_verify_citations(
    answer_text: str,
    allowed_passages: list[dict[str, Any]],
    db_verified_dois: set[str] | None = None,
) -> tuple[str, list[str], list[str]]:
    """
    Deterministic post-generation citation firewall.

    - Keeps only DOIs that belong to `allowed_passages` (and `db_verified_dois` if given).
    - Strips any hallucinated / unretrieved `[DOI: ...]` brackets or bare DOIs from `answer_text`.
    - Returns `(cleaned_text, verified_cited_dois, stripped_unverified_dois)`.
    """
    allowed_map: dict[str, str] = {}
    for p in allowed_passages:
        d = (p.get("doi") or "").strip()
        if not d:
            continue
        norm = _normalize_doi(d)
        if db_verified_dois is not None and norm not in db_verified_dois:
            continue
        allowed_map[norm] = d

    verified_used: list[str] = []
    stripped_bad: list[str] = []

    def _replace_bracket_block(match: re.Match[str]) -> str:
        inner = match.group(0)[1:-1]
        # Extract all valid-looking or dot-typo DOI tokens inside the bracket block
        candidates = re.findall(r"(10\.\d{4,9}[/.][-._;()/:A-Za-z0-9]+)", inner)
        kept_tags: list[str] = []
        for raw in candidates:
            raw_clean = raw.rstrip(".,;:)")
            norm = _normalize_doi(raw_clean)
            if norm in allowed_map:
                canonical = allowed_map[norm]
                if canonical not in verified_used:
                    verified_used.append(canonical)
                tag = f"[DOI: {canonical}]"
                if tag not in kept_tags:
                    kept_tags.append(tag)
            else:
                if raw_clean not in stripped_bad:
                    stripped_bad.append(raw_clean)
        return " ".join(kept_tags)

    cleaned = BRACKET_DOI_BLOCK_REGEX.sub(_replace_bracket_block, answer_text)

    def _replace_bare(match: re.Match[str]) -> str:
        raw = match.group(1)
        trailing = ""
        while raw and raw[-1] in ".,;:)":
            trailing = raw[-1] + trailing
            raw = raw[:-1]
        norm = _normalize_doi(raw)
        if norm in allowed_map:
            canonical = allowed_map[norm]
            if canonical not in verified_used:
                verified_used.append(canonical)
            return canonical + trailing
        if raw not in stripped_bad:
            stripped_bad.append(raw)
        return "[citation removed]" + trailing

    placeholders: dict[str, str] = {}
    for idx, d in enumerate(verified_used):
        tag = f"[DOI: {d}]"
        ph = f"__VERIFIED_DOI_TAG_{idx}__"
        placeholders[ph] = tag
        cleaned = cleaned.replace(tag, ph)

    cleaned = DOI_REGEX.sub(_replace_bare, cleaned)

    for ph, tag in placeholders.items():
        cleaned = cleaned.replace(ph, tag)

    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned).strip()

    if not verified_used and allowed_map:
        top_canonical = list(allowed_map.values())[:3]
        verified_used.extend(top_canonical)
        refs = ", ".join(f"[DOI: {d}]" for d in top_canonical)
        cleaned = f"{cleaned}\n\nGrounded Q1/Q2 References: {refs}"

    return cleaned, verified_used, stripped_bad


def _build_auto_rag_query(
    patient_chart: dict[str, Any] | None,
    clinical_report: dict[str, Any] | None,
    forecast_map: dict[str, Any],
    hardware_map: dict[str, Any],
) -> str:
    """Automatically derive a targeted SCI Q1/Q2 retrieval query from patient state (zero user input)."""
    parts = ["incomplete spinal cord injury robotic exoskeleton gait training rehabilitation"]
    if patient_chart:
        prof = patient_chart.get("profile", {})
        if prof.get("ais_grade"):
            parts.append(f"AIS {prof['ais_grade']}")
        deltas = patient_chart.get("observed_deltas", {})
        if "walk_6m_dist_m" in deltas or "walk_10m_speed_ms" in deltas:
            parts.append("6MWT 10MWT walking speed endurance WISCI-II LEMS")
        if "mas_score" in deltas and (deltas["mas_score"].get("latest") or 0) >= 2.0:
            parts.append("spasticity Modified Ashworth Scale")
        notes = str(prof.get("notes") or "").lower()
        if "tscs" in notes:
            parts.append("transcutaneous spinal cord stimulation tSCS")
    if clinical_report and clinical_report.get("findings"):
        parts.extend(f["title"] for f in clinical_report["findings"][:3])
    if forecast_map.get("plateau_flag"):
        parts.append("walking recovery plateau therapy intensity dosage")
    if hardware_map and hardware_map.get("health_score_pct") is not None and hardware_map["health_score_pct"] < 80:
        parts.append("exoskeleton safety torque actuator monitoring")
    return " ".join(parts)


def _build_extractive_report_fallback(
    patient_chart: dict[str, Any] | None,
    clinical_report: dict[str, Any] | None,
    passages: list[dict[str, Any]],
    forecast_map: dict[str, Any],
    ranked_plans: list[dict[str, Any]] | None,
    hardware_map: dict[str, Any],
    *,
    lang: str = "en",
) -> str:
    """Deterministic zero-question clinical report when Ollama is unavailable."""
    is_ar = _normalize_lang(lang) == "ar"
    h1 = "### 1. ملف المريض والتقدم الملحوظ" if is_ar else "### 1. Patient Profile & Observed Progress"
    h2 = "### 2. حالة السلامة وموانع الاستخدام" if is_ar else "### 2. Safety & Contraindication Status"
    h3 = "### 3. التحليل السريري وتركيب الأدلة العلمية" if is_ar else "### 3. Clinical Analysis & Evidence Synthesis"
    h4 = "### 4. التوصيات العلاجية الآمنة والمتابعة للجلسة القادمة" if is_ar else "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring"
    lines: list[str] = [h1]
    if patient_chart:
        p = patient_chart["profile"]
        lines.append(
            f"- **{'المريض' if is_ar else 'Patient'}:** `{p['patient_id']}` ({p.get('age')}y {p.get('sex')}, "
            f"Level `{p.get('injury_level')}`, `AIS {p.get('ais_grade')}`, "
            f"Provenance: `{p.get('provenance')}`)"
        )
        deltas = patient_chart.get("observed_deltas", {})
        if deltas:
            summary_bits = []
            for metric, info in deltas.items():
                summary_bits.append(
                    f"`{metric}`: {info['baseline']} -> {info['latest']} (change: {info['change']:+g})"
                )
            lines.append(f"- **{'التغيرات السريرية المسجلة' if is_ar else 'Observed Longitudinal Changes'}:** " + " | ".join(summary_bits))
    elif clinical_report:
        lines.append(f"- **{'المريض' if is_ar else 'Patient'}:** `{clinical_report.get('patient_id') or 'SCI Patient'}`")

    lines.append(f"\n{h2}")
    if clinical_report:
        safe_flag = clinical_report.get("is_safe_for_exoskeleton", True)
        if is_ar:
            elig_txt = "مصرح مع احتياطات سريرية" if safe_flag else "محظور — غير مصرح باستخدام الهيكل الخارجي"
            lines.append(f"- **أهلية الهيكل الخارجي:** {elig_txt}")
        else:
            lines.append(
                f"- **Exoskeleton Eligibility:** "
                f"{'SAFE (with precautions)' if safe_flag else 'BLOCKED — Contraindication Active'}"
            )
        alerts = clinical_report.get("safety_alerts", [])
        if alerts:
            for alert in alerts:
                lines.append(
                    f"- **[{alert['severity'].upper()}] {alert['id']}:** {alert['reason']} "
                    f"*(Action: {alert['recommendation']})*"
                )
        else:
            lines.append(
                "- لا توجد تنبيهات نشطة (`CONTRA_*` / `FLAG_*`)."
                if is_ar
                else "- No active `CONTRA_*` or `FLAG_*` alerts triggered."
            )

    lines.append(f"\n{h3}")
    if clinical_report and clinical_report.get("findings"):
        for f in clinical_report["findings"]:
            lines.append(
                f"- **{f['title']}** (`{f['observed_metric']} = {f['observed_value']}`): "
                f"{f['clinical_hypotheses'][0]}"
            )
    if forecast_map and forecast_map.get("ci_lower_80") is not None:
        lines.append(
            f"- **AI 2 Trajectory Forecast ({forecast_map.get('outcome', 'Outcome')}):** "
            f"80% credible range `[{forecast_map['ci_lower_80']}, {forecast_map['ci_upper_80']}]` "
            f"(mean `{forecast_map.get('predicted_mean')}`, confidence `{forecast_map.get('data_confidence', 'N/A')}`)."
        )
    if hardware_map and hardware_map.get("health_score_pct") is not None:
        lines.append(
            f"- **AI 3 Hardware Health:** `{hardware_map['health_score_pct']}%` *(simulated demo threshold)*."
        )
    for p in passages[:3]:
        snippet = p["text"][:240].strip() + ("..." if len(p["text"]) > 240 else "")
        lines.append(
            f"- **{p['title']}** ({p['year']}, {p['journal_quartile']}) [DOI: {p['doi']}]: {snippet}"
        )

    lines.append(f"\n{h4}")
    if ranked_plans:
        for idx, plan in enumerate(ranked_plans[:2], start=1):
            lines.append(f"- **Option #{idx}:** {plan.get('name', plan.get('plan_id', 'Safe SCI Plan'))}")
    elif clinical_report and clinical_report.get("findings"):
        for f in clinical_report["findings"]:
            lines.append(f"- {f['physiotherapy_focus_options'][0]}")
    else:
        lines.append(
            "- Continue structured progressive overground exoskeleton gait training while tracking "
            "10MWT, 6MWT, LEMS, and WISCI-II against SCI MCID cutoffs."
        )
    lines.append("- *Pending licensed physiotherapist `Approve / Modify / Reject` sign-off.*")
    return "\n".join(lines)


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_KEY_SECTION_RE = re.compile(r"\b(RESULTS?|LIMITATIONS?|CONCLUSIONS?)\b", re.IGNORECASE)


def _format_metric_value(field: str, value: Any) -> str:
    """Format clinical metric values, labeling non-completion placeholders explicitly for Qwen."""
    if value is None:
        return "not recorded"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return str(value)
    if field in ("walk_10m_speed_ms", "walk_6m_dist_m") and abs(num) < 1e-9:
        return "0.0 (non-completion / unable to complete baseline walk)"
    if field == "tug_sec" and num >= 150.0:
        return f"{num:g} s (non-completion cap)"
    return f"{num:g}"


def _extract_sentence_excerpt(text: str, max_chars: int = 1200) -> str:
    """
    Build a sentence-aware passage excerpt up to `max_chars` without mid-word truncation,
    preserving RESULTS / LIMITATIONS / CONCLUSIONS segments when present.
    """
    cleaned = " ".join((text or "").split())
    if not cleaned:
        return ""
    if len(cleaned) <= max_chars:
        return cleaned

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(cleaned) if s.strip()]
    if not sentences:
        cut = cleaned[:max_chars].rsplit(" ", 1)[0].strip()
        return cut or cleaned[:max_chars]

    # Collect opening sentences and any high-value RESULTS / LIMITATIONS / CONCLUSIONS sentences
    key_indices = [i for i, s in enumerate(sentences) if _KEY_SECTION_RE.search(s)]
    selected: list[str] = []
    used_idx: set[int] = set()
    budget = max_chars

    # Reserve space for up to 2 key-section sentences that fall later in the passage
    tail_key_sentences: list[tuple[int, str]] = []
    reserved = 0
    for idx in key_indices:
        if idx == 0:
            continue
        s = sentences[idx]
        if reserved + len(s) + 5 <= max_chars // 2 and len(tail_key_sentences) < 2:
            tail_key_sentences.append((idx, s))
            reserved += len(s) + 5

    head_budget = max_chars - reserved
    for idx, s in enumerate(sentences):
        if any(k_idx == idx for k_idx, _ in tail_key_sentences):
            continue
        sep = 1 if selected else 0
        if len(" ".join(selected)) + sep + len(s) <= head_budget:
            selected.append(s)
            used_idx.add(idx)
        else:
            break

    if not selected:
        # Single long sentence fallback: trim at word boundary
        first = sentences[0]
        cut = first[:head_budget].rsplit(" ", 1)[0].strip()
        selected.append(cut or first[:head_budget])
        used_idx.add(0)

    tail_parts = [s for idx, s in tail_key_sentences if idx not in used_idx]
    if tail_parts:
        combined = " ".join(selected) + " [...] " + " ".join(tail_parts)
    else:
        combined = " ".join(selected)

    if len(combined) > max_chars:
        combined = combined[:max_chars].rsplit(" ", 1)[0].strip()
    return combined


_UNGUARDED_CLEARANCE_RE = re.compile(
    r"\b(?:is\s+safe\s+for\s+exoskeleton|safe\s+for\s+exoskeleton\s+(?:walking|gait|therapy|use|training)"
    r"|cleared\s+for\s+(?:supervised\s+)?exoskeleton|ready\s+for\s+exoskeleton"
    r"|eligible\s+for\s+exoskeleton|no\s+contraindications\s+(?:were\s+)?(?:detected|found|present|exist)"
    r"|safe\s+to\s+proceed\s+with\s+exoskeleton)\b",
    re.IGNORECASE,
)
_NEGATION_PREFIX_RE = re.compile(
    r"(?:\b(?:not|no|no\s+longer|never|cannot|unsafe|blocked|hold|contraindicated|do\s+not|must\s+not"
    r"|incomplete|withheld|prohibited|defer|suspend|avoid)\b|\b(?:un|in)(?=(?:cleared|safe|eligible)\b))",
    re.IGNORECASE,
)
_NEGATIVE_VALUE_SUFFIX_RE = re.compile(
    r"^\s*[:=\-–—/]?\s*(?:false|no|blocked|not\s+cleared|unsafe|hold|incomplete)\b",
    re.IGNORECASE,
)
_AR_UNGUARDED_CLEARANCE_RE = re.compile(
    r"(?:مصرح\s+باستخدام\s+الهيكل|آمن\s+لاستخدام\s+الهيكل|مؤهل\s+لاستخدام\s+الهيكل|جاهز\s+للهيكل|لا\s+توجد\s+موانع)"
)
_AR_NEGATION_RE = re.compile(
    r"(?:غير\s+مصرح|غير\s+آمن|غير\s+مؤهل|غير\s+جاهز|محظور|لا\s+يسمح|لا\s+يُسمح|إيقاف|ممنوع|معلق|غير\s+مكتمل)"
)
_HORNBY_SUPPORT_RE = re.compile(
    r"\b(?:supports?|recommended|recommends\s+robotic|effective|validates?|consistent\s+with|beneficial|favors?)\b",
    re.IGNORECASE,
)
_HORNBY_CAVEAT_RE = re.compile(
    r"\b(?:against|caveat|limitation|chronic|not\s+apply|non-ambulatory|does\s+not\s+support|do\s+not\s+cite|scope)\b",
    re.IGNORECASE,
)


def verify_generated_brief(
    answer_text: str,
    *,
    is_safe_for_exoskeleton: bool,
    retrieved_passages: list[dict[str, Any]],
    safety_alerts: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Deterministic post-generation safety & claim verifier.
    Checks:
      1. When `is_safe_for_exoskeleton` is False, rejects unguarded clearance claims.
      2. If Hornby 2020 (10.1097/npt.0000000000000303) is cited, rejects uncaveated positive
         support claims for exoskeleton walking plans.
      3. Verifies all DOIs in `answer_text` belong to `retrieved_passages`.
    """
    warnings: list[str] = []
    safety_alignment_ok = True
    hornby_guard_ok = True

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(" ".join((answer_text or "").split())) if s.strip()]

    # 1. Safety clearance alignment check (English + Arabic)
    if not is_safe_for_exoskeleton:
        for sent in sentences:
            for match in _UNGUARDED_CLEARANCE_RE.finditer(sent):
                prefix = sent[: match.start()]
                suffix = sent[match.end() : match.end() + 25]
                if _NEGATION_PREFIX_RE.search(prefix) or _NEGATIVE_VALUE_SUFFIX_RE.search(suffix):
                    continue
                safety_alignment_ok = False
                warnings.append(
                    f"Safety contradiction: brief claims exoskeleton clearance while is_safe_for_exoskeleton=False ({sent[:120]})."
                )
                break
            if safety_alignment_ok:
                for match in _AR_UNGUARDED_CLEARANCE_RE.finditer(sent):
                    window_start = max(0, match.start() - 18)
                    window_end = min(len(sent), match.end() + 25)
                    local_window = sent[window_start:window_end]
                    if _AR_NEGATION_RE.search(local_window):
                        continue
                    safety_alignment_ok = False
                    warnings.append(
                        f"Safety contradiction (Arabic): brief claims exoskeleton clearance while is_safe_for_exoskeleton=False ({sent[:120]})."
                    )
                    break
            if not safety_alignment_ok:
                break

    # 2. Hornby 2020 applicability guard check
    if HORNBY_2020_DOI in (answer_text or "").lower():
        for sent in sentences:
            if HORNBY_2020_DOI in sent.lower():
                if _HORNBY_SUPPORT_RE.search(sent) and not _HORNBY_CAVEAT_RE.search(sent):
                    hornby_guard_ok = False
                    warnings.append(
                        f"Hornby 2020 scope violation: cited {HORNBY_2020_DOI} as positive walking-plan support without scope caveat."
                    )
                    break

    # 3. DOI validity check against retrieved_passages
    _, verified_dois, stripped_dois = sanitize_and_verify_citations(
        answer_text or "",
        retrieved_passages,
        db_verified_dois=None,
    )
    citations_verified = len(stripped_dois) == 0
    if stripped_dois:
        warnings.append(f"Unretrieved DOIs found in brief: {', '.join(stripped_dois)}")

    critical_failure = (not safety_alignment_ok) or (not hornby_guard_ok)
    return {
        "safety_alignment_ok": safety_alignment_ok,
        "hornby_guard_ok": hornby_guard_ok,
        "citations_verified": citations_verified,
        "verified_doi_count": len(verified_dois),
        "warnings": warnings,
        "critical_failure": critical_failure,
        "active_alert_count": len(safety_alerts or []),
    }


def _build_pass1_audit_prompt(
    patient_chart: dict[str, Any] | None,
    passages: list[dict[str, Any]],
) -> str:
    """Compact Pass 1 prompt: high-level patient context + retrieved passages for JSON evidence audit."""
    prof = (patient_chart or {}).get("profile") or {}
    context_line = (
        f"PATIENT CONTEXT: Injury={prof.get('injury_level') or 'unknown'} SCI, "
        f"AIS={prof.get('ais_grade') or 'unknown'}, "
        f"Days post-injury={prof.get('time_since_onset_days') if prof.get('time_since_onset_days') is not None else 'unknown'}, "
        "Target device=overground crutch-assisted powered exoskeleton for non-ambulatory / incomplete SCI."
    )
    ev_lines: list[str] = []
    for idx, p in enumerate(passages[:5], start=1):
        doi = p.get("doi", "")
        excerpt = _extract_sentence_excerpt(p.get("text", ""), max_chars=500)
        excerpt = apply_scope_caveat(doi, excerpt)
        ev_lines.append(
            f"PASSAGE {idx} | DOI: {doi} | {p.get('year', '')} | Role: {p.get('retrieval_role', 'primary')} | "
            f"Section: {p.get('section', 'Abstract')} | {p.get('title', '')}\n{excerpt}"
        )
    return (
        f"{context_line}\n\n"
        "RETRIEVED PASSAGES TO AUDIT (JSON ONLY):\n"
        + "\n\n".join(ev_lines)
    )


def _validate_evidence_audit(
    raw_json: str | dict[str, Any],
    retrieved_passages: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """
    Parse and deterministically validate Pass 1 JSON evidence audit:
      - Strips any entry whose DOI is not in `retrieved_passages`.
      - Deterministically enforces Hornby 2020 (`10.1097/npt.0000000000000303`) as
        `out_of_scope` (unless already `challenges`) and preserves its scope caveat.
      - Returns None on unparseable or empty audit so caller falls back cleanly to 1-pass.
    """
    if isinstance(raw_json, dict):
        parsed = raw_json
    elif isinstance(raw_json, str):
        cleaned = raw_json.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        try:
            parsed = json.loads(cleaned)
        except Exception:
            # Attempt to extract first top-level JSON object
            m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
            if not m:
                return None
            try:
                parsed = json.loads(m.group(0))
            except Exception:
                return None
    else:
        return None

    if not isinstance(parsed, dict):
        return None

    allowed_map: dict[str, str] = {}
    for p in retrieved_passages:
        d = str(p.get("doi") or "").strip()
        if d:
            allowed_map[_normalize_doi(d)] = d

    valid_entries: list[dict[str, str]] = []
    seen_dois: set[str] = set()
    raw_entries = parsed.get("evidence_audit")
    if isinstance(raw_entries, list):
        for item in raw_entries:
            if not isinstance(item, dict):
                continue
            raw_doi = str(item.get("doi") or "").strip()
            norm = _normalize_doi(raw_doi)
            if not norm or norm not in allowed_map or norm in seen_dois:
                continue
            seen_dois.add(norm)
            canonical_doi = allowed_map[norm]
            rel = str(item.get("relevance") or "").strip().lower()
            if rel not in _VALID_RELEVANCE:
                rel = "feasibility_only"
            pop_dev = str(item.get("population_and_device") or "Not specified").strip()[:220]
            lim = str(item.get("key_limitation") or "Not specified").strip()[:300]

            # Deterministic Hornby 2020 guard
            if norm == HORNBY_2020_DOI:
                if rel != "challenges":
                    rel = "out_of_scope"
                if "recommends against" not in lim.lower() and HORNBY_2020_SCOPE_CAVEAT not in lim:
                    lim = f"{lim} {HORNBY_2020_SCOPE_CAVEAT}".strip()

            valid_entries.append(
                {
                    "doi": canonical_doi,
                    "population_and_device": pop_dev,
                    "relevance": rel,
                    "key_limitation": lim,
                }
            )

    competing = [
        str(x).strip()[:220]
        for x in (parsed.get("competing_hypotheses") or [])
        if isinstance(x, str) and x.strip()
    ][:4]
    gaps = [
        str(x).strip()[:220]
        for x in (parsed.get("evidence_gaps") or [])
        if isinstance(x, str) and x.strip()
    ][:4]

    if not valid_entries and not competing and not gaps:
        return None

    return {
        "evidence_audit": valid_entries,
        "competing_hypotheses": competing,
        "evidence_gaps": gaps,
    }


def _build_prompt_payload(
    *,
    patient_chart: dict[str, Any] | None,
    clinical_report: dict[str, Any] | None,
    passages: list[dict[str, Any]],
    forecast_map: dict[str, Any],
    ranked_plans: list[dict[str, Any]] | None,
    hardware_map: dict[str, Any],
    a2_context: dict[str, Any] | None = None,
    evidence_audit: dict[str, Any] | None = None,
    evidence_sufficiency: str = "sufficient",
    max_evidence_chars: int = 11000,
    lang: str = "en",
    question: str | None = None,
) -> str:
    ctx_blocks: list[str] = []

    if patient_chart:
        p = patient_chart["profile"]
        metric_labels = {
            "lems": "LEMS (motor score, higher=better)",
            "mas_score": "MAS spasticity (lower=better)",
            "walk_10m_speed_ms": "10MWT walking speed m/s (higher=better)",
            "walk_6m_dist_m": "6MWT walking distance m (higher=better)",
            "tug_sec": "TUG time sec (lower=better)",
            "wisci_ii": "WISCI-II walking index (higher=better)",
            "scim_iii": "SCIM-III independence (higher=better)",
        }
        chart_lines = [
            f"Patient ID: {p.get('patient_id')} | Age/Sex: {p.get('age')}y {p.get('sex')} | "
            f"Injury: {p.get('injury_level')} SCI, AIS {p.get('ais_grade')} | "
            f"Onset: {p.get('time_since_onset_days')} days | Provenance: {p.get('provenance')}",
            f"Notes: {p.get('notes')}",
            f"Assessments included ({patient_chart.get('assessments_count', 0)} visits up to current session):",
        ]
        for fld, info in patient_chart.get("observed_deltas", {}).items():
            label = metric_labels.get(fld, fld)
            base_str = _format_metric_value(fld, info.get("baseline"))
            latest_str = _format_metric_value(fld, info.get("latest"))
            is_non_completion = (
                (fld in ("walk_10m_speed_ms", "walk_6m_dist_m") and info.get("baseline") == 0.0)
                or (fld == "tug_sec" and info.get("baseline") is not None and float(info["baseline"]) >= 150.0)
            )
            if is_non_completion:
                chart_lines.append(
                    f"  - {label}: {base_str} ({info['baseline_stage']}) -> "
                    f"{latest_str} ({info['latest_stage']}) | note: baseline was non-completion (do not treat as numeric MCID gain)"
                )
            else:
                chart_lines.append(
                    f"  - {label}: {base_str} ({info['baseline_stage']}) -> "
                    f"{latest_str} ({info['latest_stage']}) | delta={info['change']:+g} -> {info['clinical_direction']}"
                )
        ctx_blocks.append("VALIDATED PATIENT CHART (SINGLE-PATIENT ISOLATED DATA):\n" + "\n".join(chart_lines))

    if a2_context and a2_context.get("insights"):
        ctx_items: list[str] = []
        for ins in a2_context["insights"][:6]:
            vals = ins.get("values") or {}
            win = vals.get("window") or ""
            ctx_items.append(
                f"  - [{ins.get('domain', 'context')}] {ins.get('code', '')}"
                + (f" ({win})" if win else "")
                + (f": {json.dumps(vals, ensure_ascii=False)[:180]}" if vals else "")
            )
        ctx_blocks.append("STAGE 1 CLINICAL CONTEXT (READ-ONLY):\n" + "\n".join(ctx_items))

    if clinical_report:
        alert_lines = [
            f"  - [{a['severity'].upper()}] {a['id']}: {a['reason']} | Action: {a['recommendation']}"
            for a in clinical_report.get("safety_alerts", [])
        ] or ["  - None"]
        finding_lines = [
            f"  - {f['pattern_id']} ({f['observed_metric']}={f['observed_value']}): "
            f"{f['clinical_hypotheses'][0]} | Focus: {f['physiotherapy_focus_options'][0]}"
            for f in clinical_report.get("findings", [])
        ] or ["  - None"]
        ctx_blocks.append(
            "VALIDATED AI-4 SAFETY & ANOMALY REPORT:\n"
            f"Safe for Exoskeleton: {clinical_report.get('is_safe_for_exoskeleton')}\n"
            "Safety Alerts:\n" + "\n".join(alert_lines) + "\n"
            "Detected Clinical/Gait Patterns:\n" + "\n".join(finding_lines)
        )

    if forecast_map:
        ctx_blocks.append("VALIDATED AI-2 80% RECOVERY FORECAST:\n" + json.dumps(forecast_map, indent=2))
    if ranked_plans:
        ctx_blocks.append("VALIDATED AI-2 SAFETY-FILTERED FITT PLANS:\n" + json.dumps(ranked_plans, indent=2))
    if hardware_map:
        ctx_blocks.append("VALIDATED AI-3 HARDWARE HEALTH:\n" + json.dumps(hardware_map, indent=2))

    ev_lines: list[str] = []
    remaining_budget = max(1200, int(max_evidence_chars))
    selected_passages = passages[:7]
    for idx, p in enumerate(selected_passages, start=1):
        if remaining_budget < 260:
            break
        doi = p.get("doi", "")
        is_hornby = _normalize_doi(doi) == HORNBY_2020_DOI
        caveat_reserve = (len(HORNBY_2020_SCOPE_CAVEAT) + 4) if is_hornby else 0
        section = p.get("section") or "Abstract"
        ev_level = p.get("evidence_level") or "unspecified"
        role = p.get("retrieval_role") or "primary"
        header = (
            f"PASSAGE {idx} | [DOI: {doi}] | {p.get('journal_quartile', '')} ({p.get('year', '')}) | "
            f"Role: {role} | Section: {section} | Evidence: {ev_level} | {p.get('title', '')}\nContent: "
        )
        per_passage_cap = min(1600, max(200, remaining_budget - len(header) - caveat_reserve))
        raw_text = p.get("text", "")
        if is_hornby and HORNBY_2020_SCOPE_CAVEAT in raw_text:
            raw_text = raw_text.replace(HORNBY_2020_SCOPE_CAVEAT, "").strip()
        excerpt = _extract_sentence_excerpt(raw_text, max_chars=per_passage_cap)
        excerpt = apply_scope_caveat(doi, excerpt)
        block = header + excerpt
        ev_lines.append(block)
        remaining_budget -= len(block) + 2

    if evidence_sufficiency == "insufficient" or not ev_lines:
        ctx_blocks.append(
            "RETRIEVED Q1/Q2 EVIDENCE PASSAGES (EVIDENCE SUFFICIENCY: INSUFFICIENT):\n"
            "Local corpus evidence is insufficient for this specific query. Explicitly state that local "
            "peer-reviewed corpus evidence is insufficient rather than guessing or fabricating citations.\n\n"
            + ("\n\n".join(ev_lines) if ev_lines else "(No high-confidence passages retrieved.)")
        )
    else:
        ctx_blocks.append(
            "RETRIEVED Q1/Q2 EVIDENCE PASSAGES (ONLY CITE DOIs FROM THIS LIST; INCLUDE LIMITATIONS/COUNTER-EVIDENCE):\n"
            + "\n\n".join(ev_lines)
        )

    if evidence_audit:
        ctx_blocks.append(
            "VERIFIED EVIDENCE AUDIT (PASS 1):\n"
            + json.dumps(evidence_audit, indent=2, ensure_ascii=False)
        )

    is_ar = _normalize_lang(lang) == "ar"
    arabic_guidance = (
        "\n\nLANGUAGE REQUIREMENT (CLINICAL ARABIC · العربية الفصحى الطبية):\n"
        "- Write ALL section headings, clinical explanations, safety notes, and clinician recommendations in clear, natural clinical Arabic (العربية الفصحى الطبية).\n"
        "- Use these exact 4 Arabic section headings:\n"
        "  ### 1. ملف المريض والتقدم الملحوظ\n"
        "  ### 2. حالة السلامة وموانع الاستخدام\n"
        "  ### 3. التحليل السريري وتركيب الأدلة العلمية\n"
        "  ### 4. التوصيات العلاجية الآمنة والمتابعة للجلسة القادمة\n"
        "- STRICT MEDICAL TERM PRESERVATION: Keep ALL clinical scales/acronyms (LEMS, 10MWT, 6MWT, TUG, WISCI-II, SCIM-III, AIS, MAS, DVT, BMD, tSCS, MCID), "
        "units (m/s, °C, A, pts, sec), patient IDs, and [DOI: ...] citations verbatim in English (do NOT translate acronyms or DOIs).\n"
        "- NEVER compute or state percentage (%) changes for any metric whose baseline is 0.0 (non-completion) or TUG >= 150.0 s (non-completion cap)."
        if is_ar
        else ""
    )

    if question:
        qa_ar = (
            "\n\nAnswer in clear, natural clinical Arabic (العربية الفصحى الطبية) while keeping clinical scales/acronyms "
            "(LEMS, 10MWT, 6MWT, TUG, WISCI-II, SCIM-III, AIS, MAS, DVT, BMD, tSCS), units (m/s, °C, A), patient IDs, "
            "and [DOI: ...] citations verbatim in English."
            if is_ar
            else ""
        )
        ctx_blocks.append(f"CLINICIAN QUESTION:\n{question.strip()}{qa_ar}")
    else:
        pass2_extra = (
            " Explicitly distinguish: (a) observed patient metrics, (b) competing clinical vs. device hypotheses, "
            "(c) study population/device mismatches (e.g., Lokomat vs. overground crutch exo, ambulatory vs. non-ambulatory SCI), "
            "and (d) missing measurements. "
            "NEVER compute or state percentage (%) changes for any metric whose baseline is 0.0 (non-completion) "
            "or TUG >= 150.0 s (non-completion cap). Report raw values only and explicitly note baseline non-completion "
            "(e.g., became able to walk 118 m / 0.455 m/s; TUG improved from non-completion cap 152.4 s to 30.0 s)."
            if evidence_audit
            else ""
        )
        ctx_blocks.append(
            "TASK:\nGenerate the complete 4-section automated clinical report for this exact patient. "
            "Use the exact IMPROVED/WORSENED/UNCHANGED directions and verified [DOI: ...] tags above. "
            "Do NOT cite 10.1097/npt.0000000000000303 (Hornby 2020) as support for exoskeleton walking plans."
            + pass2_extra
            + " Do NOT ask any questions."
            + arabic_guidance
        )

    return "\n\n---\n\n".join(ctx_blocks)


def _cache_key(
    mode: str,
    question_or_tag: str,
    patient_id: str,
    condition: str,
    alert_ids: list[str],
    pattern_ids: list[str],
    has_forecast: bool,
    has_hardware: bool,
    *,
    is_safe_for_exoskeleton: bool | None = None,
    latest_assessment: dict[str, Any] | None = None,
    hardware_state: dict[str, Any] | None = None,
    use_two_pass: bool = False,
    lang: str = "en",
    retrieval_version: str = RETRIEVAL_VERSION,
) -> str:
    payload = json.dumps(
        {
            "mode": mode,
            "q": " ".join(question_or_tag.lower().split()),
            "pid": patient_id,
            "cond": condition.lower(),
            "alerts": sorted(alert_ids),
            "patterns": sorted(pattern_ids),
            "safe": is_safe_for_exoskeleton,
            "latest_assess": latest_assessment or {},
            "fc": has_forecast,
            "hw": has_hardware,
            "hw_state": hardware_state or {},
            "two_pass": bool(use_two_pass),
            "lang": _normalize_lang(lang),
            "rev": retrieval_version,
        },
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def load_answer_cache(cache_path: Path = DEFAULT_ANSWER_CACHE_PATH) -> dict[str, Any]:
    if not cache_path.is_file():
        return {}
    try:
        return json.loads(cache_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_answer_cache(cache: dict[str, Any], cache_path: Path = DEFAULT_ANSWER_CACHE_PATH) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=2, ensure_ascii=False), encoding="utf-8")


def _run_synthesis(
    *,
    mode: str,
    question: str | None,
    patient_id: str | None,
    assessment_stage: str | None,
    profile: Any,
    assessment: Any,
    gait_metrics: Any,
    session_metrics: Any,
    forecast_summary: Any,
    ranked_plans: list[Any] | None,
    hardware_summary: Any,
    condition: str,
    k: int,
    model: str,
    ollama_url: str,
    timeout_sec: float,
    use_cache: bool,
    cache_path: Path,
    allow_extractive_fallback: bool,
    db_path: Path,
    use_two_pass: bool = False,
    lang: str = "en",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    norm_lang = _normalize_lang(lang)
    forecast_map = to_mapping(forecast_summary)
    hardware_map = to_mapping(hardware_summary)
    plans_list = [to_mapping(p) for p in ranked_plans] if ranked_plans else None

    patient_chart: dict[str, Any] | None = None
    clinical_report: dict[str, Any] | None = None

    if patient_id:
        patient_chart = load_single_patient_chart(
            patient_id,
            db_path=db_path,
            up_to_stage=assessment_stage,
        )
        clinical_report = diagnose_patient_from_db(
            patient_id,
            db_path=db_path,
            assessment_stage=assessment_stage,
            gait_metrics=gait_metrics,
            session_metrics=session_metrics,
            k_papers=2,
        )
    elif profile is not None or assessment is not None or gait_metrics is not None:
        clinical_report = analyze_clinical_patterns(
            profile,
            assessment=assessment,
            gait_metrics=gait_metrics,
            session_metrics=session_metrics,
            k_papers=2,
        )

    effective_pid = (clinical_report.get("patient_id") if clinical_report else (patient_id or "")).strip()
    effective_cond = (clinical_report.get("condition") if clinical_report else condition).strip().lower() or "sci"

    # Build targeted BM25 search query (automatic in report mode, question-guided in Q&A mode)
    if question:
        search_query = question.strip()
        if clinical_report and clinical_report.get("findings"):
            search_query += " " + " ".join(f["title"] for f in clinical_report["findings"][:2])
    else:
        search_query = _build_auto_rag_query(patient_chart, clinical_report, forecast_map, hardware_map)

    retrieval_bundle = search_with_counter_evidence(
        search_query,
        k=k,
        condition=effective_cond,
        counter_k=2,
        expand_neighbors=True,
        require_doi=True,
        max_per_paper=1,
    )
    passages = list(retrieval_bundle["passages"])
    evidence_sufficiency = str(retrieval_bundle.get("evidence_sufficiency", "sufficient"))

    seen_dois = {_normalize_doi(p["doi"]) for p in passages if p.get("doi")}
    if clinical_report:
        for finding in clinical_report.get("findings", []):
            for ev in finding.get("supporting_evidence", []):
                nd = _normalize_doi(ev.get("doi", ""))
                if nd and nd not in seen_dois and len(passages) < k + 3:
                    seen_dois.add(nd)
                    passages.append({**ev, "retrieval_role": "finding_evidence", "text": ev.get("snippet", "")})

    alert_ids = [a["id"] for a in (clinical_report.get("safety_alerts", []) if clinical_report else [])]
    pattern_ids = [f["pattern_id"] for f in (clinical_report.get("findings", []) if clinical_report else [])]
    is_safe_flag = clinical_report.get("is_safe_for_exoskeleton") if clinical_report else None
    latest_assess_sig: dict[str, Any] = {}
    if patient_chart and patient_chart.get("assessment_history"):
        latest_assess_sig = dict(patient_chart["assessment_history"][-1])
    elif assessment is not None:
        latest_assess_sig = to_mapping(assessment)

    a2_context_data: dict[str, Any] | None = None
    if patient_chart and patient_chart.get("profile"):
        try:
            a2_context_data = analyze_patient_context(
                patient_chart["profile"],
                patient_chart.get("assessment_history") or [],
                forecast_summary=forecast_map or None,
            )
        except Exception:
            a2_context_data = None

    gait_sig = (
        hashlib.sha256(json.dumps(to_mapping(gait_metrics), sort_keys=True).encode("utf-8")).hexdigest()[:8]
        if gait_metrics
        else "nogait"
    )
    stage_tag = assessment_stage or "latest"
    base_tag = question if question else f"auto_report::{stage_tag}"
    ckey = _cache_key(
        mode,
        f"{base_tag}::{gait_sig}",
        effective_pid,
        effective_cond,
        alert_ids,
        pattern_ids,
        bool(forecast_map),
        bool(hardware_map),
        is_safe_for_exoskeleton=is_safe_flag,
        latest_assessment=latest_assess_sig,
        hardware_state=hardware_map,
        use_two_pass=use_two_pass,
        lang=norm_lang,
        retrieval_version=RETRIEVAL_VERSION,
    )

    if use_cache:
        cache = load_answer_cache(cache_path)
        if ckey in cache:
            cached_entry = dict(cache[ckey])
            cached_entry["generation_mode"] = "cache_hit"
            cached_entry["latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
            return cached_entry

    _, db_dois = load_db_verified_records(db_path)

    raw_answer = ""
    generation_mode = "ollama_llm"
    ollama_error: str | None = None
    is_loopback = "127.0.0.1" in ollama_url or "localhost" in ollama_url
    req_proxies = {"http": None, "https": None} if is_loopback else None

    # Pass 1 — Compact JSON Evidence Auditor (when enabled on loopback Ollama)
    evidence_audit: dict[str, Any] | None = None
    two_pass_fallback_reason: str | None = None
    synthesis_passes = 1
    if use_two_pass and is_loopback and passages:
        pass1_prompt = _build_pass1_audit_prompt(patient_chart, passages)
        try:
            p1_resp = requests.post(
                ollama_url,
                json={
                    "model": model,
                    "system": PASS1_AUDIT_SYSTEM_PROMPT,
                    "prompt": pass1_prompt,
                    "format": "json",
                    "stream": False,
                    "options": {
                        "temperature": 0.0,
                        "num_ctx": 8192,
                        "num_predict": 750,
                    },
                },
                timeout=min(timeout_sec, 45.0),
                proxies=req_proxies,
            )
            p1_resp.raise_for_status()
            p1_raw = str(p1_resp.json().get("response") or "").strip()
            validated_audit = _validate_evidence_audit(p1_raw, passages)
            if validated_audit is not None:
                evidence_audit = validated_audit
                synthesis_passes = 2
            else:
                two_pass_fallback_reason = "Pass 1 returned empty or unparseable JSON evidence audit"
        except Exception as exc:
            two_pass_fallback_reason = f"Pass 1 failed ({type(exc).__name__}: {exc})"

    sys_prompt = REPORT_SYSTEM_PROMPT if mode == "auto_report" else QA_SYSTEM_PROMPT
    user_prompt = _build_prompt_payload(
        patient_chart=patient_chart,
        clinical_report=clinical_report,
        passages=passages,
        forecast_map=forecast_map,
        ranked_plans=plans_list,
        hardware_map=hardware_map,
        a2_context=a2_context_data,
        evidence_audit=evidence_audit,
        evidence_sufficiency=evidence_sufficiency,
        lang=norm_lang,
        question=question,
    )

    try:
        resp = requests.post(
            ollama_url,
            json={
                "model": model,
                "system": sys_prompt,
                "prompt": user_prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "top_p": 0.9,
                    "num_ctx": 8192,
                    "num_predict": 850,
                },
            },
            timeout=timeout_sec,
            proxies=req_proxies,
        )
        resp.raise_for_status()
        payload = resp.json()
        raw_answer = str(payload.get("response") or "").strip()
        if not raw_answer:
            raise RuntimeError("Ollama returned an empty response body.")
        if mode == "auto_report" and effective_pid and effective_pid not in raw_answer:
            raise RuntimeError(
                f"LLM response omitted expected patient_id {effective_pid!r}; falling back to deterministic synthesis."
            )
    except Exception as exc:
        ollama_error = f"{type(exc).__name__}: {exc}"
        if not allow_extractive_fallback:
            raise
        generation_mode = "extractive_fallback"
        synthesis_passes = 0
        raw_answer = _build_extractive_report_fallback(
            patient_chart,
            clinical_report,
            passages,
            forecast_map,
            plans_list,
            hardware_map,
            lang=norm_lang,
        )

    cleaned_answer, verified_dois, stripped_dois = sanitize_and_verify_citations(
        raw_answer,
        passages,
        db_verified_dois=db_dois,
    )

    is_safe_val = clinical_report["is_safe_for_exoskeleton"] if clinical_report else True
    alerts_list = clinical_report["safety_alerts"] if clinical_report else []
    verification = verify_generated_brief(
        cleaned_answer,
        is_safe_for_exoskeleton=is_safe_val,
        retrieved_passages=passages,
        safety_alerts=alerts_list,
    )
    if verification["critical_failure"]:
        warn_banner = (
            "[SAFETY VERIFICATION WARNING: Automated verifier flagged a safety/citation scope issue: "
            + " ".join(verification["warnings"])
            + "]\n\n"
        )
        if not verification["safety_alignment_ok"] and generation_mode == "ollama_llm":
            # Replace unsafe LLM clearance claim with deterministic extractive brief + warning
            generation_mode = "extractive_fallback"
            synthesis_passes = 0
            fallback_raw = _build_extractive_report_fallback(
                patient_chart,
                clinical_report,
                passages,
                forecast_map,
                plans_list,
                hardware_map,
                lang=norm_lang,
            )
            cleaned_answer, verified_dois, stripped_dois = sanitize_and_verify_citations(
                fallback_raw,
                passages,
                db_verified_dois=db_dois,
            )
        cleaned_answer = warn_banner + cleaned_answer

    citations_meta = [
        {
            "doi": p["doi"],
            "title": p["title"],
            "journal": p.get("journal", ""),
            "year": p["year"],
            "journal_quartile": p["journal_quartile"],
            "section": p.get("section", "Abstract"),
            "citation_label": p.get("citation_label", f"[DOI: {p['doi']}]"),
        }
        for p in passages
        if _normalize_doi(p.get("doi", "")) in {_normalize_doi(d) for d in verified_dois}
    ]

    result = {
        "report_mode": mode,
        "cache_key": ckey,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "patient_id": effective_pid,
        "condition": effective_cond,
        "question": question.strip() if question else None,
        "model": model if generation_mode == "ollama_llm" else "deterministic_extractive_rag",
        "generation_mode": generation_mode,
        "lang": norm_lang,
        "synthesis_passes": synthesis_passes,
        "evidence_audit": evidence_audit,
        "two_pass_fallback_reason": two_pass_fallback_reason,
        "evidence_sufficiency": evidence_sufficiency,
        "verification": verification,
        "patient_chart": patient_chart,
        "is_safe_for_exoskeleton": is_safe_val,
        "safety_alerts": alerts_list,
        "clinical_findings": clinical_report["findings"] if clinical_report else [],
        "report_markdown": cleaned_answer,
        "answer_markdown": cleaned_answer,  # alias for backward compatibility
        "cited_dois": verified_dois,
        "citations": citations_meta,
        "stripped_unverified_dois": stripped_dois,
        "retrieved_passage_count": len(passages),
        "latency_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "ollama_fallback_reason": ollama_error,
        "provenance": "published_aggregate_plus_clinical_rules",
        "decision_support_only": True,
        "requires_clinician_signoff": True,
        "disclaimer": CLINICAL_SUPPORT_DISCLAIMER,
    }

    if use_cache and generation_mode == "ollama_llm" and not verification["critical_failure"]:
        cache = load_answer_cache(cache_path)
        cache[ckey] = result
        save_answer_cache(cache, cache_path)

    return result


def generate_clinical_report(
    patient_id: str,
    *,
    assessment_stage: str | None = None,
    gait_metrics: Any = None,
    session_metrics: Any = None,
    forecast_summary: Any = None,
    ranked_plans: list[Any] | None = None,
    hardware_summary: Any = None,
    k: int = 5,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout_sec: float = 120.0,
    use_cache: bool = True,
    cache_path: Path = DEFAULT_ANSWER_CACHE_PATH,
    allow_extractive_fallback: bool = True,
    db_path: Path = DEFAULT_DB_PATH,
    use_two_pass: bool = True,
    lang: str = "en",
) -> dict[str, Any]:
    """
    PRIMARY AI-5 BACKEND PIPELINE (Zero Doctor Input Required).

    Automatically loads a single patient's isolated chart + longitudinal scores,
    runs M1-1 safety rules, M1-3 clinical anomaly detection, M1-2 Q1/Q2 SCI RAG,
    combines optional AI 1/AI 2/AI 3 outputs, and produces a complete clinical
    report via local Qwen2.5-7B with 100% verified DOIs.
    """
    return _run_synthesis(
        mode="auto_report",
        question=None,
        patient_id=patient_id,
        assessment_stage=assessment_stage,
        profile=None,
        assessment=None,
        gait_metrics=gait_metrics,
        session_metrics=session_metrics,
        forecast_summary=forecast_summary,
        ranked_plans=ranked_plans,
        hardware_summary=hardware_summary,
        condition="sci",
        k=k,
        model=model,
        ollama_url=ollama_url,
        timeout_sec=timeout_sec,
        use_cache=use_cache,
        cache_path=cache_path,
        allow_extractive_fallback=allow_extractive_fallback,
        db_path=db_path,
        use_two_pass=use_two_pass,
        lang=lang,
    )


def ask_clinical_copilot(
    question: str,
    *,
    patient_id: str | None = None,
    assessment_stage: str | None = None,
    profile: Any = None,
    assessment: Any = None,
    gait_metrics: Any = None,
    session_metrics: Any = None,
    forecast_summary: Any = None,
    ranked_plans: list[Any] | None = None,
    hardware_summary: Any = None,
    condition: str = "sci",
    k: int = 5,
    model: str = DEFAULT_MODEL,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    timeout_sec: float = 120.0,
    use_cache: bool = True,
    cache_path: Path = DEFAULT_ANSWER_CACHE_PATH,
    allow_extractive_fallback: bool = True,
    db_path: Path = DEFAULT_DB_PATH,
    use_two_pass: bool = False,
    lang: str = "en",
) -> dict[str, Any]:
    """
    OPTIONAL SECONDARY FEATURE: Answer an explicit physiotherapist question
    grounded strictly in the single patient's chart and Q1/Q2 evidence passages.
    """
    if not question or not question.strip():
        raise ValueError("Clinician question must be a non-empty string.")

    return _run_synthesis(
        mode="qa",
        question=question,
        patient_id=patient_id,
        assessment_stage=assessment_stage,
        profile=profile,
        assessment=assessment,
        gait_metrics=gait_metrics,
        session_metrics=session_metrics,
        forecast_summary=forecast_summary,
        ranked_plans=ranked_plans,
        hardware_summary=hardware_summary,
        condition=condition,
        k=k,
        model=model,
        ollama_url=ollama_url,
        timeout_sec=timeout_sec,
        use_cache=use_cache,
        cache_path=cache_path,
        allow_extractive_fallback=allow_extractive_fallback,
        db_path=db_path,
        use_two_pass=use_two_pass,
        lang=lang,
    )


if __name__ == "__main__":
    pid_arg = sys.argv[1] if len(sys.argv) > 1 else "EXOSTIM_S01"
    if len(sys.argv) > 2:
        # Optional Q&A mode when a question argument is provided
        q_arg = " ".join(sys.argv[2:])
        out = ask_clinical_copilot(q_arg, patient_id=pid_arg, use_cache=True)
    else:
        # Default automated backend report mode (zero doctor input)
        out = generate_clinical_report(pid_arg, use_cache=True)

    print(
        f"ReportMode: {out['report_mode']} | Generation: {out['generation_mode']} | "
        f"Model: {out['model']} | Latency: {out['latency_ms']} ms | "
        f"Verified DOIs: {out['cited_dois']} | Stripped: {out['stripped_unverified_dois']}\n"
    )
    print(out["report_markdown"])
