"""Unit tests for RAG v3: counter-evidence, bounded retry, neighbor expansion budget, and post-generation verifier."""

from __future__ import annotations

import time

from src.rag.copilot import (
    _build_prompt_payload,
    verify_generated_brief,
)
from src.rag.retriever import (
    HORNBY_2020_DOI,
    HORNBY_2020_SCOPE_CAVEAT,
    get_retriever,
    search_with_counter_evidence,
)


def test_counter_evidence_retrieval_returns_caveats_under_200ms() -> None:
    get_retriever()  # warm singleton index
    t0 = time.perf_counter()
    res = search_with_counter_evidence(
        "overground exoskeleton gait training incomplete spinal cord injury walking speed",
        k=4,
        condition="sci",
        counter_k=2,
        expand_neighbors=True,
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 200.0, f"Counter-evidence retrieval took {elapsed_ms:.1f} ms (>= 200 ms)"
    assert res["evidence_sufficiency"] == "sufficient"
    assert res["primary_count"] >= 1
    assert res["counter_evidence_count"] >= 1
    roles = {p.get("retrieval_role") for p in res["passages"]}
    assert "primary" in roles
    assert "counter_evidence" in roles
    # Verify non-duplicate DOIs across primary + counter-evidence
    dois = [p["doi"].lower() for p in res["passages"] if p.get("doi")]
    assert len(dois) == len(set(dois))


def test_bounded_corrective_retry_flags_insufficient_evidence_on_nonsense_query() -> None:
    res = search_with_counter_evidence(
        "zxqvwplm quantum hyperdrive flux capacitor 99999",
        k=4,
        condition="sci",
        counter_k=2,
        expand_neighbors=True,
    )
    assert res["retry_attempted"] is True
    assert res["evidence_sufficiency"] == "insufficient"

    prompt = _build_prompt_payload(
        patient_chart=None,
        clinical_report=None,
        passages=res["passages"],
        forecast_map={},
        ranked_plans=None,
        hardware_map={},
        evidence_sufficiency=res["evidence_sufficiency"],
    )
    assert "EVIDENCE SUFFICIENCY: INSUFFICIENT" in prompt


def test_neighbor_expansion_respects_total_evidence_budget_and_preserves_hornby_caveat() -> None:
    huge_text = "Powered exoskeleton walking improved gait speed in subacute incomplete SCI. " * 60
    passages = [
        {
            "doi": HORNBY_2020_DOI,
            "journal_quartile": "Q1",
            "year": 2020,
            "section": "Conclusions",
            "evidence_level": "guideline",
            "retrieval_role": "counter_evidence",
            "title": "Hornby 2020 Locomotor CPG",
            "text": huge_text,
        }
    ] + [
        {
            "doi": f"10.1000/test.{i}",
            "journal_quartile": "Q1",
            "year": 2024,
            "section": "Results",
            "evidence_level": "rct",
            "retrieval_role": "primary",
            "title": f"Synthetic Study {i}",
            "text": huge_text,
        }
        for i in range(1, 8)
    ]

    budget = 10500
    prompt = _build_prompt_payload(
        patient_chart=None,
        clinical_report=None,
        passages=passages,
        forecast_map={},
        ranked_plans=None,
        hardware_map={},
        max_evidence_chars=budget,
    )
    ev_section = prompt.split("RETRIEVED Q1/Q2 EVIDENCE PASSAGES", 1)[1].split("\n\n---\n\nTASK:", 1)[0]
    assert len(ev_section) <= budget + 500
    assert HORNBY_2020_SCOPE_CAVEAT in ev_section


def test_verify_generated_brief_catches_unsafe_clearance_and_uncaveated_hornby() -> None:
    passages = [
        {"doi": HORNBY_2020_DOI, "title": "Hornby 2020"},
        {"doi": "10.3389/frobt.2020.00093", "title": "Hong 2020"},
    ]

    # 1. Unsafe clearance claim when is_safe_for_exoskeleton=False must be caught
    bad_safety = (
        "The patient is cleared for exoskeleton walking today with no contraindications detected. "
        "Evidence from [DOI: 10.3389/frobt.2020.00093] supports feasibility."
    )
    v_unsafe = verify_generated_brief(
        bad_safety,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "CONTRA_02", "blocks_exoskeleton": True}],
    )
    assert v_unsafe["safety_alignment_ok"] is False
    assert v_unsafe["critical_failure"] is True
    assert v_unsafe["warnings"]

    # Properly negated hold text passes safety alignment
    good_hold = (
        "The patient is NOT cleared for exoskeleton walking because CONTRA_02 blocks exoskeleton use. "
        "Defer stepping until cleared [DOI: 10.3389/frobt.2020.00093]."
    )
    v_hold = verify_generated_brief(
        good_hold,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "CONTRA_02", "blocks_exoskeleton": True}],
    )
    assert v_hold["safety_alignment_ok"] is True
    assert v_hold["critical_failure"] is False

    # 2. Uncaveated Hornby 2020 positive walking-plan support must be caught
    bad_hornby = (
        f"The guideline [DOI: {HORNBY_2020_DOI}] supports overground exoskeleton walking plans "
        "as an effective therapy for improving walking speed."
    )
    v_hornby_bad = verify_generated_brief(
        bad_hornby,
        is_safe_for_exoskeleton=True,
        retrieved_passages=passages,
        safety_alerts=[],
    )
    assert v_hornby_bad["hornby_guard_ok"] is False
    assert v_hornby_bad["critical_failure"] is True

    # Caveated Hornby 2020 mention passes
    good_hornby = (
        f"Note the scope caveat that [DOI: {HORNBY_2020_DOI}] recommends against robotic-assisted "
        "training in chronic ambulatory incomplete SCI and may not apply to non-ambulatory patients."
    )
    v_hornby_ok = verify_generated_brief(
        good_hornby,
        is_safe_for_exoskeleton=True,
        retrieved_passages=passages,
        safety_alerts=[],
    )
    assert v_hornby_ok["hornby_guard_ok"] is True
    assert v_hornby_ok["critical_failure"] is False


def test_verify_generated_brief_handles_negative_clearance_labels() -> None:
    passages = [{"doi": "10.3389/frobt.2020.00093", "title": "Hong 2020"}]

    neg_label = "Safety & Contraindication Status: Safe for exoskeleton use: False."
    v_ok = verify_generated_brief(
        neg_label,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "SCREENING_INCOMPLETE", "blocks_exoskeleton": True}],
    )
    assert v_ok["safety_alignment_ok"] is True
    assert v_ok["critical_failure"] is False

    pos_claim = "Patient is cleared and safe for exoskeleton use."
    v_bad = verify_generated_brief(
        pos_claim,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "SCREENING_INCOMPLETE", "blocks_exoskeleton": True}],
    )
    assert v_bad["safety_alignment_ok"] is False
    assert v_bad["critical_failure"] is True
