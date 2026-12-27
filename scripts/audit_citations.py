"""Audit SCI retrieval and optionally citations in saved copilot answers."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.rag.retriever import ClinicalBM25Retriever

DOI_RE = re.compile(r"10[.][0-9]{4,9}/[-._;()/:A-Z0-9]+", re.I)


def normalize(doi: str) -> str:
    return doi.strip().lower().rstrip(".,;:)")


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, default=ROOT / "data/processed/rag/chunks.jsonl")
    parser.add_argument("--db", type=Path, default=ROOT / "data/exo_digital_twin.db")
    parser.add_argument("--cases", type=Path, default=ROOT / "scripts/citation_audit_cases.json")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--answers-json", type=Path, help="Object mapping case IDs to generated answer text")
    mode.add_argument("--generate", action="store_true", help="Run the local copilot for each question")
    parser.add_argument("--timeout", type=float, default=2.0, help="Local model timeout per question in seconds")
    parser.add_argument("--report", type=Path, default=ROOT / "docs/citation_audit.md")
    args = parser.parse_args()
    for path in (args.chunks, args.db, args.cases):
        if not path.is_file():
            parser.error(f"Missing input: {path}. Build the RAG chunks first if needed.")
    cases = json.loads(args.cases.read_text(encoding="utf-8"))
    if len(cases) != 20 or len({c["id"] for c in cases}) != 20:
        parser.error("Expected 20 cases with unique IDs.")
    answers = json.loads(args.answers_json.read_text(encoding="utf-8")) if args.answers_json else None
    con = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db_dois = {normalize(r[0]) for r in con.execute(
            "SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''"
        )}
    finally:
        con.close()
    retriever = ClinicalBM25Retriever(chunks_path=args.chunks, cache_path=None)
    generation_modes: dict[str, int] = {}
    if args.generate:
        import src.rag.copilot as copilot

        # Reuse the selected index even when --chunks is outside the project.
        copilot.rag_search = retriever.search
        answers = {}
        for case in cases:
            result = copilot.ask_clinical_copilot(
                case["query"], condition="sci", k=5, db_path=args.db,
                use_cache=False, timeout_sec=args.timeout, allow_extractive_fallback=True,
            )
            answers[case["id"]] = result
            mode_name = result.get("generation_mode", "unknown")
            generation_modes[mode_name] = generation_modes.get(mode_name, 0) + 1
    rows = []
    retrieval_citations = valid_retrieval = answer_citations = valid_answers = answered = 0
    for case in cases:
        gold = {normalize(d) for d in case["relevant_dois"]}
        if not gold:
            parser.error(f"No reference DOI for {case['id']}")
        hits = retriever.search(case["query"], k=5, condition="sci", require_doi=True, max_per_paper=1)
        returned = {normalize(h["doi"]) for h in hits if h.get("doi")}
        recall = len(gold & returned) / len(gold)
        retrieval_citations += len(returned)
        valid_retrieval += len(returned & db_dois)
        answer_note = "Not evaluated"
        if answers is not None:
            text = answers.get(case["id"])
            if isinstance(text, dict):
                text = text.get("report_markdown") or text.get("answer_markdown")
            if isinstance(text, str) and text.strip():
                answered += 1
                cited = {normalize(d) for d in DOI_RE.findall(text)}
                answer_citations += len(cited)
                valid_answers += len(cited & db_dois)
                answer_note = f"{len(cited & db_dois)}/{len(cited)}" if cited else "No DOI"
            else:
                answer_note = "Missing"
        rows.append((case["id"], case["query"], recall, sorted(gold & returned),
                     [h["doi"] for h in hits], sorted(gold - db_dois), answer_note))
    mean_recall = sum(r[2] for r in rows) / len(rows)
    retrieval_validity = valid_retrieval / retrieval_citations if retrieval_citations else 0.0
    passed = mean_recall >= 0.85 and retrieval_citations > 0 and retrieval_validity == 1 and not any(r[5] for r in rows)
    answer_summary = "Not evaluated. Supply --answers-json to audit generated answers."
    if answers is not None:
        answer_summary = f"{answered}/20 answers; {valid_answers}/{answer_citations} distinct per-answer DOIs exist in the database."
        if generation_modes:
            answer_summary += " Generation modes " + ", ".join(f"{name}: {count}" for name, count in sorted(generation_modes.items())) + "."
        passed = passed and answered == 20 and answer_citations > 0 and valid_answers == answer_citations and all(r[6] != "No DOI" for r in rows)
    lines = [
        "# SCI citation and retrieval audit", "",
        f"Result for evaluated checks: {'PASS' if passed else 'FAIL'}", "",
        f"- Mean Recall@5: {mean_recall:.1%} (target at least 85%).",
        f"- Retrieved DOI validity: {valid_retrieval}/{retrieval_citations} ({retrieval_validity:.1%}); target 100%.",
        f"- Generated answers: {answer_summary}",
        f"- Chunk file SHA-256: {fingerprint(args.chunks)}",
        f"- Database SHA-256: {fingerprint(args.db)}",
        "",
        "Reference labels are preliminary title-based selections from the local SCI catalog. Each case currently has one reference DOI, so recall equals a hit rate. Other relevant papers may exist. Clinical review and broader reference sets are needed.",
        "",
        "DOI existence does not establish that a paper supports a claim. Retrieval validity and generated-answer validity are separate checks.",
        "",
        "| Case | Query | Recall@5 | Reference hits | Retrieved DOIs | Missing reference DOIs in DB | Answer DOI validity |",
        "|---|---|---:|---|---|---|---|",
    ]
    for ident, query, recall, matched, hits, missing, answer_note in rows:
        lines.append(f"| {ident} | {query.replace('|', '/')} | {recall:.0%} | {', '.join(matched) or 'None'} | {', '.join(hits) or 'None'} | {', '.join(missing) or 'None'} | {answer_note} |")
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Recall@5 {mean_recall:.1%}; retrieved DOI validity {valid_retrieval}/{retrieval_citations}; {'PASS' if passed else 'FAIL'}")
    print(f"Report: {args.report}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
