"""Focused tests for Part A (Hornby 2020 guard & FITT plan sync) and Part B (RAG, AI 4, AI 5 upgrades)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from src.clinical.diagnosis_support import analyze_clinical_patterns
from src.rag.copilot import (
    QA_SYSTEM_PROMPT,
    REPORT_SYSTEM_PROMPT,
    _build_prompt_payload,
    _cache_key,
    _extract_sentence_excerpt,
)
from src.rag.retriever import (
    HORNBY_2020_DOI,
    HORNBY_2020_SCOPE_CAVEAT,
    apply_scope_caveat,
    get_retriever,
    search as rag_search,
)
from src.ui.data_access import WEEK1_SAMPLE_FITT_PLANS

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_hornby_2020_scope_caveat_and_fitt_plan_sync() -> None:
    # 1. Scope caveat is appended to Hornby 2020 in both retriever helper and prompt payload
    annotated = apply_scope_caveat(HORNBY_2020_DOI, "Locomotor guideline summary text.")
    assert HORNBY_2020_SCOPE_CAVEAT in annotated
    assert "recommends AGAINST robotic-assisted training" in annotated

    prompt = _build_prompt_payload(
        patient_chart=None,
        clinical_report=None,
        passages=[
            {
                "doi": HORNBY_2020_DOI,
                "journal_quartile": "Q1",
                "year": 2020,
                "section": "Conclusions",
                "evidence_level": "guideline",
                "title": "Clinical Practice Guideline to Improve Locomotor Function",
                "text": "Guideline summary text.",
            }
        ],
        forecast_map={},
        ranked_plans=None,
        hardware_map={},
    )
    assert HORNBY_2020_SCOPE_CAVEAT in prompt
    assert "Section: Conclusions" in prompt
    assert "Evidence: guideline" in prompt
    assert HORNBY_2020_DOI in REPORT_SYSTEM_PROMPT
    assert HORNBY_2020_DOI in QA_SYSTEM_PROMPT

    # 2. Hornby 2020 does NOT appear in WEEK1_SAMPLE_FITT_PLANS or knowledge/fitt_plans_sci.json Plans 01/02
    for plan in WEEK1_SAMPLE_FITT_PLANS:
        assert HORNBY_2020_DOI not in json.dumps(plan)
        assert plan["review_status"] == "Draft, not reviewed by a physiotherapist"
    mod_plans = {p["plan_id"]: p for p in WEEK1_SAMPLE_FITT_PLANS}
    for pid in ("SCI_EXO_MODERATE", "SCI_EXO_SHORT_BOUT"):
        assert "10.3389/frobt.2020.00093" in mod_plans[pid]["citations"]
        assert "10.1186/s12984-019-0585-x" in mod_plans[pid]["citations"]

    fitt_catalog = json.loads((PROJECT_ROOT / "knowledge" / "fitt_plans_sci.json").read_text(encoding="utf-8"))
    for p in fitt_catalog["plans"]:
        if p["plan_id"] in ("SCI_PLAN_01", "SCI_PLAN_02"):
            assert HORNBY_2020_DOI not in json.dumps(p)
            assert "doi:10.3389/frobt.2020.00093" in p["source_refs"]
            assert "doi:10.1186/s12984-019-0585-x" in p["source_refs"]

    # 3. Seed script no longer references Hornby 2020
    ingest_src = (PROJECT_ROOT / "scripts" / "ingest_all_to_db.py").read_text(encoding="utf-8")
    assert HORNBY_2020_DOI not in ingest_src


def test_sentence_aware_excerpt_preserves_over_420_chars_and_limitations() -> None:
    long_passage = (
        "Background: Powered exoskeleton gait training was evaluated in adults with subacute incomplete spinal cord injury across six rehabilitation centers. "
        "Methods: Participants completed thirty supervised overground walking sessions with forearm crutches and bilateral actuator assistance. "
        "Results: Walking speed on the 10-meter walk test improved by 0.14 m/s and 6-minute walk distance increased by 52 meters over the intervention period. "
        "Additional biomechanical analysis showed improved bilateral stance symmetry and consistent hip-knee kinematic tracking without skin breakdown. "
        "Further subgroup inspection confirmed that participants requiring moderate initial assistance tolerated progressive assist reduction safely across sessions. "
        "Secondary quality-of-life and independence measures also trended upward across follow-up assessments without serious device-related adverse events. "
        "Limitations: This study had a modest sample size, lacked a blinded sham control arm, and results may not generalize to non-ambulatory complete SCI cohorts."
    )
    assert len(long_passage) > 900
    excerpt = _extract_sentence_excerpt(long_passage, max_chars=1200)
    assert len(excerpt) > 420
    assert "Limitations:" in excerpt
    assert excerpt.endswith(".")  # no mid-word truncation

    # Even when passage exceeds max_chars, LIMITATIONS is preserved without mid-word cut
    very_long = long_passage + " " + ("Extra filler discussion sentence about gait kinematics. " * 15) + "Limitations: Small sample size and short follow-up window."
    excerpt_capped = _extract_sentence_excerpt(very_long, max_chars=1200)
    assert len(excerpt_capped) > 420
    assert len(excerpt_capped) <= 1200
    assert "Limitations:" in excerpt_capped
    assert excerpt_capped.endswith(".")


def test_non_completion_placeholders_labeled_cleanly_in_prompt_payload() -> None:
    chart = {
        "patient_id": "EXOSTIM_S01",
        "profile": {
            "patient_id": "EXOSTIM_S01",
            "age": 57,
            "sex": "M",
            "injury_level": "T9",
            "ais_grade": "D",
            "time_since_onset_days": 56,
            "provenance": "measured",
            "notes": "",
        },
        "assessments_count": 3,
        "observed_deltas": {
            "walk_10m_speed_ms": {
                "baseline_stage": "baseline",
                "baseline": 0.0,
                "latest_stage": "followup",
                "latest": 0.455,
                "change": 0.455,
                "clinical_direction": "IMPROVED",
            },
            "walk_6m_dist_m": {
                "baseline_stage": "baseline",
                "baseline": 0.0,
                "latest_stage": "followup",
                "latest": 118.0,
                "change": 118.0,
                "clinical_direction": "IMPROVED",
            },
            "tug_sec": {
                "baseline_stage": "baseline",
                "baseline": 152.4,
                "latest_stage": "followup",
                "latest": 30.0,
                "change": -122.4,
                "clinical_direction": "IMPROVED",
            },
        },
    }
    prompt = _build_prompt_payload(
        patient_chart=chart,
        clinical_report=None,
        passages=[],
        forecast_map={},
        ranked_plans=None,
        hardware_map={},
        a2_context={
            "insights": [
                {
                    "domain": "discordance",
                    "code": "WALKING_MEASURES_DISAGREE",
                    "values": {"window": "interim_vs_last"},
                }
            ]
        },
    )
    assert "0.0 (non-completion / unable to complete baseline walk)" in prompt
    assert "152.4 s (non-completion cap)" in prompt
    assert "STAGE 1 CLINICAL CONTEXT (READ-ONLY):" in prompt
    assert "WALKING_MEASURES_DISAGREE" in prompt


def test_expanded_bm25_synonyms_return_relevant_passages_under_200ms() -> None:
    # Warm up singleton index once before measuring per-query latency
    get_retriever()
    for term in ("bmd", "dvt", "crutch", "asymmetry"):
        t0 = time.perf_counter()
        hits = rag_search(term, k=3, condition="sci", require_doi=True, max_per_paper=1)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert hits, f"Expected BM25 hits for expanded synonym {term!r}"
        assert elapsed_ms < 200.0, f"BM25 query {term!r} took {elapsed_ms:.1f} ms (>= 200 ms)"
        dois = [h["doi"].lower() for h in hits]
        assert len(dois) == len(set(dois)), "Expected unique DOIs per search"


def test_cache_key_changes_when_safety_or_assessment_changes() -> None:
    k_base = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        ["SCREENING_INCOMPLETE"],
        [],
        False,
        False,
        is_safe_for_exoskeleton=False,
        latest_assessment={"lems": 34.0, "mas_score": 1.0},
        hardware_state={},
    )
    k_safe_changed = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        [],
        [],
        False,
        False,
        is_safe_for_exoskeleton=True,
        latest_assessment={"lems": 34.0, "mas_score": 1.0},
        hardware_state={},
    )
    k_assess_changed = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        ["SCREENING_INCOMPLETE"],
        [],
        False,
        False,
        is_safe_for_exoskeleton=False,
        latest_assessment={"lems": 38.0, "mas_score": 1.0},
        hardware_state={},
    )
    k_hw_changed = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        ["SCREENING_INCOMPLETE"],
        [],
        False,
        True,
        is_safe_for_exoskeleton=False,
        latest_assessment={"lems": 34.0, "mas_score": 1.0},
        hardware_state={"peak_temp_c": 71.0},
    )
    assert k_base != k_safe_changed
    assert k_base != k_assess_changed
    assert k_base != k_hw_changed


def test_diagnosis_support_adds_screening_and_thermal_findings() -> None:
    report = analyze_clinical_patterns(
        profile={
            "patient_id": "DEMO_TEST_DIAG",
            "condition": "sci",
            "injury_level": "T8",
            "screening": {"bone_density_fracture": "blocked"},
        },
        assessment={"mas_score": 1.5},
        gait_metrics={"symmetry_index": 5.0},
        telemetry_summary=[{"motor_temp_c": 72.0, "motor_current_a": 13.5, "error_code": "WARN_THERMAL_DRIFT"}],
        k_papers=2,
    )
    pattern_ids = {f["pattern_id"] for f in report["findings"]}
    assert "PATTERN_CRUTCH_EXO_SCREENING_PRECAUTIONS" in pattern_ids
    assert "PATTERN_ACTUATOR_THERMAL_OVERCURRENT_HOLD" in pattern_ids
    for f in report["findings"]:
        assert f["supporting_evidence"], f"Expected RAG evidence for {f['pattern_id']}"
