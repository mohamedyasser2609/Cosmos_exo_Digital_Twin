"""Tests for Clinical Arabic i18n toggle, bilingual Qwen2.5 prompts, cache separation, and Arabic safety verification."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import requests
from fastapi.testclient import TestClient

from src.rag.copilot import (
    _build_prompt_payload,
    _cache_key,
    generate_clinical_report,
    verify_generated_brief,
)
from src.ui.data_access import DEFAULT_DB_PATH
from src.web.app import create_app


def test_cache_key_separates_english_and_arabic() -> None:
    k_en = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        ["SCREENING_INCOMPLETE"],
        [],
        False,
        False,
        is_safe_for_exoskeleton=False,
        use_two_pass=True,
        lang="en",
    )
    k_ar = _cache_key(
        "auto_report",
        "auto_report::latest::nogait",
        "EXOSTIM_S01",
        "sci",
        ["SCREENING_INCOMPLETE"],
        [],
        False,
        False,
        is_safe_for_exoskeleton=False,
        use_two_pass=True,
        lang="ar",
    )
    assert k_en != k_ar


def test_pass2_arabic_prompt_preserves_medical_terms_while_pass1_stays_english(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[dict[str, Any]] = []

    class _FakeResp:
        def __init__(self, text: str) -> None:
            self._text = text

        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {"response": self._text}

    def _fake_post(url: str, json: dict[str, Any], **kwargs: Any) -> _FakeResp:
        captured.append(json)
        if len(captured) == 1:
            # Pass 1 must remain English JSON
            assert json.get("format") == "json"
            assert "LANGUAGE REQUIREMENT (CLINICAL ARABIC" not in json["prompt"]
            return _FakeResp('{"evidence_audit": [], "competing_hypotheses": ["Check screening"], "evidence_gaps": []}')
        # Pass 2 prompt must include Arabic clinical writing + English medical term preservation rules
        p2 = json["prompt"]
        assert "العربية الفصحى الطبية" in p2
        assert "LEMS" in p2 and "10MWT" in p2 and "DOI" in p2
        return _FakeResp(
            "### 1. ملف المريض والتقدم الملحوظ\n"
            "المريض EXOSTIM_S01 أظهر تحسناً في LEMS.\n\n"
            "### 2. حالة السلامة وموانع الاستخدام\n"
            "المريض غير مصرح باستخدام الهيكل الخارجي حالياً لأن الفحص غير مكتمل.\n\n"
            "### 3. التحليل السريري وتركيب الأدلة العلمية\n"
            "تحسن سرعة المشي 10MWT بعد التدريب.\n\n"
            "### 4. التوصيات العلاجية الآمنة والمتابعة للجلسة القادمة\n"
            "استكمال الفحص السريري قبل الاعتماد."
        )

    monkeypatch.setattr(requests, "post", _fake_post)

    res = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=False,
        cache_path=tmp_path / "ar_cache.json",
        use_two_pass=True,
        lang="ar",
    )
    assert len(captured) == 2
    assert res["lang"] == "ar"
    assert res["synthesis_passes"] == 2
    assert res["verification"]["safety_alignment_ok"] is True


def test_verify_generated_brief_catches_unguarded_arabic_clearance_and_allows_negated() -> None:
    passages = [{"doi": "10.3389/frobt.2020.00093", "title": "Hong 2020"}]

    unsafe_ar = "المريض مصرح باستخدام الهيكل الخارجي للمشي اليوم [DOI: 10.3389/frobt.2020.00093]."
    v_bad = verify_generated_brief(
        unsafe_ar,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "SCREENING_INCOMPLETE", "blocks_exoskeleton": True}],
    )
    assert v_bad["safety_alignment_ok"] is False
    assert v_bad["critical_failure"] is True

    safe_neg_ar = "المريض غير مصرح باستخدام الهيكل الخارجي حتى اكتمال الفحص السريري [DOI: 10.3389/frobt.2020.00093]."
    v_ok = verify_generated_brief(
        safe_neg_ar,
        is_safe_for_exoskeleton=False,
        retrieved_passages=passages,
        safety_alerts=[{"id": "SCREENING_INCOMPLETE", "blocks_exoskeleton": True}],
    )
    assert v_ok["safety_alignment_ok"] is True
    assert v_ok["critical_failure"] is False


def test_fastapi_report_endpoint_accepts_lang_ar_query_param() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())
    r = client.post("/api/patients/EXOSTIM_S01/report?lang=ar&use_cache=true")
    assert r.status_code == 200
    body = r.json()
    assert body["patient_id"] == "EXOSTIM_S01"
    assert body["lang"] == "ar"
    assert body["report_markdown"]
