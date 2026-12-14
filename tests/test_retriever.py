"""
M1-2 · Unit & Integration Tests for JATS XML Chunking and Offline BM25 Retriever.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import pytest

from src.rag.chunk_papers import (
    DEFAULT_CHUNKS_PATH,
    DEFAULT_DB_PATH,
    DEFAULT_MANIFEST_PATH,
    extract_jats_sections,
)
from src.rag.retriever import get_retriever, search


def test_jats_xml_strips_ref_list_and_boilerplate(tmp_path: Path) -> None:
    """Verify <ref-list>, <back>, acknowledgments, funding, and bibr xrefs are stripped."""
    sample_xml = tmp_path / "sample.xml"
    sample_xml.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <article>
          <body>
            <sec>
              <title>1. Methods</title>
              <p>Twenty-seven participants with incomplete spinal cord injury completed
              overground powered exoskeleton gait training [<xref ref-type="bibr" rid="B1">1</xref>]
              across twelve supervised physiotherapy sessions targeting walking speed,
              step symmetry, lower extremity motor scores, and safe weight shifting.</p>
            </sec>
            <sec>
              <title>Acknowledgments</title>
              <p>We thank SECRET_ACK_TOKEN_XYZ for proofreading this manuscript across thirty words of filler text to exceed minimum word thresholds easily during unit testing today.</p>
            </sec>
            <sec>
              <title>Funding</title>
              <p>Supported by SECRET_FUNDING_GRANT_999 across thirty words of filler text to ensure it would otherwise be chunked if boilerplate filtering failed during parsing.</p>
            </sec>
          </body>
          <back>
            <ref-list>
              <ref id="B1"><mixed-citation>SECRET_BIBLIOGRAPHY_AUTHOR_2012 Old Unverified Paper Title across thirty words of bibliography citation text that must never appear in chunks.</mixed-citation></ref>
            </ref-list>
          </back>
        </article>
        """,
        encoding="utf-8",
    )

    sections = extract_jats_sections(sample_xml, min_words=15)
    assert len(sections) == 1
    sec_title, sec_text = sections[0]
    assert "Methods" in sec_title
    assert "incomplete spinal cord injury" in sec_text
    assert "[]" not in sec_text
    assert "SECRET_BIBLIOGRAPHY_AUTHOR_2012" not in sec_text
    assert "SECRET_ACK_TOKEN_XYZ" not in sec_text
    assert "SECRET_FUNDING_GRANT_999" not in sec_text


def test_built_corpus_integrity_and_filters() -> None:
    """Verify chunks.jsonl satisfies 2016+ Q1/Q2, DB verification, and no bibliography sections."""
    assert DEFAULT_CHUNKS_PATH.is_file(), "chunks.jsonl should exist"
    assert DEFAULT_MANIFEST_PATH.is_file(), "index_manifest.json should exist"

    manifest = json.loads(DEFAULT_MANIFEST_PATH.read_text(encoding="utf-8"))
    assert manifest["total_chunks"] > 3000
    assert manifest["fulltext_xml_chunks"] > 1500
    assert manifest["sci_eligible_chunks"] > 2000

    retriever = get_retriever()
    for chunk in retriever.chunks:
        assert int(chunk["year"]) >= 2016
        assert chunk["journal_quartile"] in ("Q1", "Q2")
        assert chunk["in_db"] is True
        sec_low = chunk["section"].lower()
        assert not sec_low.startswith("references")
        assert not sec_low.startswith("bibliography")


def test_sci_search_returns_db_verified_distinct_dois() -> None:
    """Every returned hit must have a real DOI verified in exo_digital_twin.db and unique papers."""
    con = sqlite3.connect(DEFAULT_DB_PATH)
    db_dois = {
        str(r[0]).strip().lower()
        for r in con.execute("SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''")
    }
    con.close()

    hits = search(
        "overground robotic exoskeleton gait training walking speed WISCI 10MWT incomplete SCI",
        k=5,
        condition="sci",
    )
    assert len(hits) == 5

    seen_uids: set[str] = set()
    seen_dois: set[str] = set()
    for h in hits:
        assert h["doi"], "Returned chunk must have a non-empty DOI"
        assert h["doi"].lower() in db_dois, f"DOI {h['doi']} missing from exo_digital_twin.db"
        assert h["journal_quartile"] in ("Q1", "Q2")
        assert int(h["year"]) >= 2016
        assert h["uid"] not in seen_uids, "max_per_paper=1 must return distinct papers"
        seen_uids.add(h["uid"])
        seen_dois.add(h["doi"].lower())


def test_sci_condition_blocks_stroke_only_papers() -> None:
    """Even when queried with stroke terms, condition='sci' must never return Stroke-only papers."""
    hits = search(
        "post-stroke hemiparetic gait rehabilitation Fugl-Meyer exoskeleton",
        k=10,
        condition="sci",
    )
    assert len(hits) > 0
    for h in hits:
        tags = h["condition_tags"]
        assert ("sci" in tags) or ("exo_general" in tags)
        assert tags != ["stroke"], f"Stroke-only paper leaked into SCI search: {h['title']}"


@pytest.mark.parametrize(
    ("query", "expected_terms"),
    [
        (
            "spasticity Modified Ashworth Scale exoskeleton spinal cord injury",
            ("spastic", "ashworth", "spinal", "exoskeleton"),
        ),
        (
            "autonomic dysreflexia orthostatic hypotension blood pressure spinal cord injury",
            ("autonomic", "dysreflexia", "blood", "pressure", "orthostatic", "spinal"),
        ),
        (
            "10MWT 6MWT WISCI walking endurance incomplete SCI exoskeleton",
            ("walk", "spinal", "exoskeleton", "wisci", "10", "speed"),
        ),
    ],
)
def test_clinical_sci_queries_relevance_and_sub_200ms_latency(
    query: str,
    expected_terms: tuple[str, ...],
) -> None:
    """Warm offline BM25 search must complete in <200 ms and return domain-relevant passages."""
    _ = get_retriever()  # ensure warm singleton
    t0 = time.perf_counter()
    hits = search(query, k=5, condition="sci")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert elapsed_ms < 200.0, f"Offline BM25 query took {elapsed_ms:.1f} ms (> 200 ms target)"
    assert len(hits) == 5

    combined_top3 = " ".join(f"{h['title']} {h['text']}" for h in hits[:3]).lower()
    matched = sum(1 for term in expected_terms if term in combined_top3)
    assert matched >= 2, f"Expected >=2 of {expected_terms} in top-3 hits for {query!r}"
