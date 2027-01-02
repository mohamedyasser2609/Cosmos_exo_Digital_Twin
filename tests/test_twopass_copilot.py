"""Unit & API tests for Python-controlled 2-pass LLM synthesis (Option C) in src/rag/copilot.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import requests
from fastapi.testclient import TestClient

from src.rag.copilot import (
    _validate_evidence_audit,
    generate_clinical_report,
)
from src.rag.retriever import HORNBY_2020_DOI, HORNBY_2020_SCOPE_CAVEAT
from src.ui.data_access import DEFAULT_DB_PATH
from src.web.app import create_app


class _FakeResp:
    def __init__(self, text: str) -> None:
        self._text = text

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, Any]:
        return {"response": self._text}


def test_validate_evidence_audit_strips_hallucinated_doi_and_enforces_hornby_guard() -> None:
    retrieved = [
        {"doi": "10.3389/frobt.2020.00093", "title": "Hong 2020"},
        {"doi": HORNBY_2020_DOI, "title": "Hornby 2020"},
    ]
    raw_pass1 = json.dumps(
        {
            "evidence_audit": [
                {
                    "doi": "10.3389/frobt.2020.00093",
                    "population_and_device": "SCI overground exoskeleton",
                    "relevance": "feasibility_only",
                    "key_limitation": "Small cohort, feasibility only.",
                },
                {
                    "doi": HORNBY_2020_DOI,
                    "population_and_device": "Chronic ambulatory incomplete SCI",
                    "relevance": "supports",
                    "key_limitation": "Guideline review.",
                },
                {
                    "doi": "10.9999/hallucinated.pass1.doi",
                    "population_and_device": "Invented study",
                    "relevance": "supports",
                    "key_limitation": "None",
                },
            ],
            "competing_hypotheses": ["Motor recovery vs. assistive-device adaptation."],
            "evidence_gaps": ["Missing bilateral gait telemetry."],
        }
    )

    audit = _validate_evidence_audit(raw_pass1, retrieved)
    assert audit is not None
    dois = [e["doi"] for e in audit["evidence_audit"]]
    assert "10.9999/hallucinated.pass1.doi" not in dois
    assert "10.3389/frobt.2020.00093" in dois
    hornby_entry = next(e for e in audit["evidence_audit"] if e["doi"] == HORNBY_2020_DOI)
    assert hornby_entry["relevance"] == "out_of_scope"
    assert HORNBY_2020_SCOPE_CAVEAT in hornby_entry["key_limitation"]


def test_twopass_flow_injects_verified_audit_into_pass2_prompt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured_prompts: list[dict[str, Any]] = []

    def _fake_post(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        captured_prompts.append(json)
        if len(captured_prompts) == 1:
            # Pass 1: JSON audit with 1 real DOI from prompt + 1 hallucinated DOI
            assert json.get("format") == "json"
            # Extract first DOI appearing in Pass 1 prompt so it is guaranteed retrieved
            import re
            m = re.search(r"DOI:\s*(10\.\d{4,9}/[^\s|]+)", json["prompt"])
            real_doi = m.group(1) if m else "10.1186/s12984-025-01545-8"
            return _FakeResp(
                __import__("json").dumps(
                    {
                        "evidence_audit": [
                            {
                                "doi": real_doi,
                                "population_and_device": "Incomplete SCI robotic gait trial",
                                "relevance": "feasibility_only",
                                "key_limitation": "Small sample size; Lokomat vs overground mismatch.",
                            },
                            {
                                "doi": "10.9999/fake.audit.2099",
                                "population_and_device": "Hallucinated",
                                "relevance": "supports",
                                "key_limitation": "Fake",
                            },
                        ],
                        "competing_hypotheses": ["Spontaneous recovery vs. training exposure."],
                        "evidence_gaps": ["No recorded 50 Hz gait telemetry for this patient."],
                    }
                )
            )
        # Pass 2: Clinical brief referencing patient ID and NOT making unsafe clearance claim
        assert "VERIFIED EVIDENCE AUDIT (PASS 1):" in json["prompt"]
        assert "10.9999/fake.audit.2099" not in json["prompt"]
        return _FakeResp(
            "### 1. Patient Profile & Observed Progress\n"
            "EXOSTIM_S01 (T9 AIS D) showed LEMS 24 -> 34.\n\n"
            "### 2. Safety & Contraindication Status\n"
            "Screening is incomplete; patient is NOT cleared for exoskeleton walking until all 10 items are documented.\n\n"
            "### 3. Clinical Analysis & Evidence Synthesis\n"
            "Observed gains may reflect spontaneous recovery or training exposure; Lokomat evidence does not directly validate overground dosing.\n\n"
            "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring\n"
            "Complete 10-item medical screening before clinician sign-off."
        )

    monkeypatch.setattr(requests, "post", _fake_post)

    res = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=True,
        cache_path=tmp_path / "twopass_cache.json",
        use_two_pass=True,
    )
    assert len(captured_prompts) == 2
    assert res["generation_mode"] == "ollama_llm"
    assert res["synthesis_passes"] == 2
    assert res["evidence_audit"] is not None
    assert all(e["doi"] != "10.9999/fake.audit.2099" for e in res["evidence_audit"]["evidence_audit"])
    assert res["verification"]["safety_alignment_ok"] is True


def test_pass1_malformed_json_or_timeout_falls_back_cleanly_to_single_pass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def _malformed_then_ok(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _FakeResp("NOT VALID JSON AT ALL {{{")
        return _FakeResp(
            "### 1. Patient Profile & Observed Progress\nEXOSTIM_S01 summary.\n"
            "### 2. Safety & Contraindication Status\nScreening incomplete; NOT cleared for exoskeleton.\n"
            "### 3. Clinical Analysis & Evidence Synthesis\nGrounded synthesis.\n"
            "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring\nClinician review required."
        )

    monkeypatch.setattr(requests, "post", _malformed_then_ok)
    res_bad_json = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=False,
        cache_path=tmp_path / "c1.json",
        use_two_pass=True,
    )
    assert res_bad_json["generation_mode"] == "ollama_llm"
    assert res_bad_json["synthesis_passes"] == 1
    assert res_bad_json["evidence_audit"] is None
    assert res_bad_json["two_pass_fallback_reason"]

    # Timeout on Pass 1 also falls back cleanly to single-pass
    calls = 0

    def _timeout_then_ok(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise requests.Timeout("Pass 1 timed out")
        return _FakeResp(
            "### 1. Patient Profile & Observed Progress\nEXOSTIM_S01 summary.\n"
            "### 2. Safety & Contraindication Status\nScreening incomplete; NOT cleared for exoskeleton.\n"
            "### 3. Clinical Analysis & Evidence Synthesis\nGrounded synthesis.\n"
            "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring\nClinician review required."
        )

    monkeypatch.setattr(requests, "post", _timeout_then_ok)
    res_timeout = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=False,
        cache_path=tmp_path / "c2.json",
        use_two_pass=True,
    )
    assert res_timeout["generation_mode"] == "ollama_llm"
    assert res_timeout["synthesis_passes"] == 1
    assert res_timeout["evidence_audit"] is None
    assert "Timeout" in (res_timeout["two_pass_fallback_reason"] or "")


def test_post_verifier_catches_unsafe_clearance_in_pass2_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def _unsafe_pass2(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        nonlocal calls
        calls += 1
        if calls == 1:
            return _FakeResp('{"evidence_audit": [], "competing_hypotheses": ["Check screening"], "evidence_gaps": []}')
        # EXOSTIM_S01 has SCREENING_INCOMPLETE (is_safe_for_exoskeleton=False),
        # so claiming "is cleared for exoskeleton walking" must be caught!
        return _FakeResp(
            "### 1. Patient Profile & Observed Progress\nEXOSTIM_S01 is progressing well.\n"
            "### 2. Safety & Contraindication Status\nThe patient is cleared for exoskeleton walking with no contraindications detected.\n"
            "### 3. Clinical Analysis & Evidence Synthesis\nGood progress.\n"
            "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring\nProceed."
        )

    monkeypatch.setattr(requests, "post", _unsafe_pass2)
    cache_file = tmp_path / "should_not_cache.json"
    res = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=True,
        cache_path=cache_file,
        use_two_pass=True,
    )
    assert res["is_safe_for_exoskeleton"] is False
    assert res["verification"]["safety_alignment_ok"] is False
    assert res["verification"]["critical_failure"] is True
    assert "[SAFETY VERIFICATION WARNING" in res["report_markdown"]
    assert res["generation_mode"] == "extractive_fallback"
    assert res["synthesis_passes"] == 0
    assert not cache_file.exists(), "Flawed unsafe brief must NOT be cached"


def test_web_clinical_report_endpoint_exposes_twopass_and_verification_fields() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())
    r = client.post("/api/patients/EXOSTIM_S01/clinical-report", json={"use_cache": True})
    assert r.status_code == 200
    body = r.json()
    assert body["patient_id"] == "EXOSTIM_S01"
    assert "synthesis_passes" in body
    assert "verification" in body
    assert "evidence_audit" in body
    assert isinstance(body["verification"], dict)
    assert "safety_alignment_ok" in body["verification"]
