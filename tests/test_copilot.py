"""
M1-4 · Unit & Integration Tests for Local Qwen2.5-7B Clinical Copilot & DOI Firewall.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
import requests

from src.rag.chunk_papers import DEFAULT_DB_PATH
from src.rag.copilot import (
    ask_clinical_copilot,
    generate_clinical_report,
    load_single_patient_chart,
    sanitize_and_verify_citations,
)


def _db_verified_dois() -> set[str]:
    con = sqlite3.connect(DEFAULT_DB_PATH)
    dois = {
        str(r[0]).strip().lower()
        for r in con.execute("SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''")
    }
    con.close()
    return dois


def test_citation_firewall_strips_hallucinated_dois_and_keeps_verified() -> None:
    """Any bracketed or bare DOI not in retrieved passages must be stripped 100%."""
    allowed = [
        {"doi": "10.3390/jpm12030380"},
        {"doi": "10.1136/bmjopen-2022-070544"},
    ]
    raw_llm = (
        "Spasticity affects 66-78% of SCI patients [DOI: 10.3390/jpm12030380] and "
        "requires blood pressure checks [DOI: 10.9999/fake.hallucinated.2099]. "
        "See also 10.8888/unretrieved.bare.doi for details."
    )
    cleaned, verified, stripped = sanitize_and_verify_citations(raw_llm, allowed)

    assert "[DOI: 10.3390/jpm12030380]" in cleaned
    assert "10.9999/fake.hallucinated.2099" not in cleaned
    assert "10.8888/unretrieved.bare.doi" not in cleaned
    assert verified == ["10.3390/jpm12030380"]
    assert "10.9999/fake.hallucinated.2099" in stripped
    assert "10.8888/unretrieved.bare.doi" in stripped


def test_copilot_mocked_ollama_strips_fake_doi_and_populates_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full LLM flow, DOI stripping, DB grounding, and instant second-call cache hit."""
    db_dois = _db_verified_dois()
    cache_file = tmp_path / "answer_cache.json"

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            # Inject 1 real retrieved spasticity DOI + 1 hallucinated DOI
            return {
                "response": (
                    "### Safety & Clinical Status\n"
                    "- FLAG_SPASTICITY active (MAS = 3.0) on cervical C4 SCI patient.\n\n"
                    "### Evidence-Backed Physiotherapy Considerations\n"
                    "- Slow exoskeleton stepping cadence and perform pre-gait stretching "
                    "[DOI: 10.3390/jpm12030380] [DOI: 10.9999/invented.study.2028].\n\n"
                    "### Questions / Checks for Clinician Sign-Off\n"
                    "- Verify seated vs upright blood pressure before approving session."
                )
            }

    monkeypatch.setattr(requests, "post", lambda *args, **kwargs: FakeResponse())

    res1 = ask_clinical_copilot(
        "How should we adjust exoskeleton cadence for high spasticity?",
        patient_id="EXOSTIM_S15",
        assessment_stage="interim",
        cache_path=cache_file,
        use_cache=True,
    )
    assert res1["generation_mode"] == "ollama_llm"
    assert "10.9999/invented.study.2028" not in res1["answer_markdown"]
    assert "10.9999/invented.study.2028" in res1["stripped_unverified_dois"]
    assert len(res1["cited_dois"]) >= 1
    for d in res1["cited_dois"]:
        assert d.lower() in db_dois
    assert res1["decision_support_only"] is True
    assert res1["requires_clinician_signoff"] is True

    # Second identical call must be served immediately from offline cache without hitting Ollama
    def _fail_if_called(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("Ollama HTTP endpoint should not be called on cache hit")

    monkeypatch.setattr(requests, "post", _fail_if_called)
    res2 = ask_clinical_copilot(
        "How should we adjust exoskeleton cadence for high spasticity?",
        patient_id="EXOSTIM_S15",
        assessment_stage="interim",
        cache_path=cache_file,
        use_cache=True,
    )
    assert res2["generation_mode"] == "cache_hit"
    assert res2["answer_markdown"] == res1["answer_markdown"]


def test_copilot_offline_extractive_fallback_when_ollama_stopped(tmp_path: Path) -> None:
    """If Ollama daemon is unreachable, extractive fallback still returns cited Q1/Q2 answer."""
    db_dois = _db_verified_dois()
    res = ask_clinical_copilot(
        "What precautions apply to autonomic dysreflexia and spasticity during exoskeleton standing?",
        patient_id="EXOSTIM_S15",
        assessment_stage="interim",
        ollama_url="http://127.0.0.1:19999/api/generate",
        timeout_sec=0.5,
        use_cache=False,
        cache_path=tmp_path / "unused_cache.json",
    )
    assert res["generation_mode"] == "extractive_fallback"
    assert "FLAG_SPASTICITY" in res["answer_markdown"]
    assert len(res["cited_dois"]) >= 2
    for d in res["cited_dois"]:
        assert d.lower() in db_dois
    assert res["decision_support_only"] is True
    assert res["requires_clinician_signoff"] is True


def test_auto_clinical_report_zero_doctor_input_and_distinct_patient_charts(tmp_path: Path) -> None:
    """Primary AI 5 backend report needs zero doctor question and pulls distinct real longitudinal scores."""
    db_dois = _db_verified_dois()
    rep_s01 = generate_clinical_report(
        "EXOSTIM_S01",
        ollama_url="http://127.0.0.1:19999/api/generate",
        timeout_sec=0.5,
        use_cache=False,
        cache_path=tmp_path / "c1.json",
    )
    rep_s03 = generate_clinical_report(
        "EXOSTIM_S03",
        ollama_url="http://127.0.0.1:19999/api/generate",
        timeout_sec=0.5,
        use_cache=False,
        cache_path=tmp_path / "c2.json",
    )

    assert rep_s01["report_mode"] == "auto_report"
    assert rep_s01["question"] is None
    assert rep_s01["patient_chart"]["assessments_count"] == 3
    assert rep_s01["patient_chart"]["observed_deltas"]["lems"]["change"] == 10.0
    assert rep_s03["patient_chart"]["observed_deltas"]["lems"]["change"] == 5.0
    assert rep_s01["report_markdown"] != rep_s03["report_markdown"]
    assert "### 1. Patient Profile & Observed Progress" in rep_s01["report_markdown"]
    assert "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring" in rep_s01["report_markdown"]
    for d in rep_s01["cited_dois"] + rep_s03["cited_dois"]:
        assert d.lower() in db_dois

    with pytest.raises(ValueError):
        load_single_patient_chart("")
    with pytest.raises(ValueError):
        load_single_patient_chart("EXOSTIM_*")
