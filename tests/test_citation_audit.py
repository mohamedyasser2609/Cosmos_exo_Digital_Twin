"""
M1-5 & M1-6 · Verification Tests for 20-Question SCI Citation Audit & Governance Brief.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

from scripts import audit_citations

ROOT = Path(__file__).resolve().parents[1]


def test_citation_audit_cases_and_report_pass(tmp_path: Path, monkeypatch) -> None:
    """Verify all 20 audit cases map to DB-verified DOIs and pass >= 85% Recall@5."""
    cases_path = ROOT / "scripts" / "citation_audit_cases.json"
    db_path = ROOT / "data" / "exo_digital_twin.db"
    chunks_path = ROOT / "data" / "processed" / "rag" / "chunks.jsonl"
    report_out = tmp_path / "citation_audit_test.md"

    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    assert len(cases) == 20
    assert len({c["id"] for c in cases}) == 20

    con = sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
    db_dois = {
        audit_citations.normalize(r[0])
        for r in con.execute("SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''")
    }
    con.close()

    for case in cases:
        assert case["relevant_dois"], f"Case {case['id']} missing relevant_dois"
        for d in case["relevant_dois"]:
            assert audit_citations.normalize(d) in db_dois

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "audit_citations.py",
            "--chunks",
            str(chunks_path),
            "--db",
            str(db_path),
            "--cases",
            str(cases_path),
            "--generate",
            "--timeout",
            "0.2",
            "--report",
            str(report_out),
        ],
    )
    rc = audit_citations.main()
    assert rc == 0
    text = report_out.read_text(encoding="utf-8")
    assert "Result for evaluated checks: PASS" in text
    assert "100/100 (100.0%)" in text


def test_safety_and_privacy_governance_brief_complete() -> None:
    """Verify M1-6 governance brief covers all mandatory clinical safety & provenance disclosures."""
    doc = (ROOT / "docs" / "safety_and_privacy.md").read_text(encoding="utf-8")
    low = doc.lower()
    assert "sign-off" in low
    assert "one selected patient" in low or "single" in low
    for term in ("measured", "calculated", "simulated", "published aggregate"):
        assert term in low
    assert "65" in doc and "12 a" in low
