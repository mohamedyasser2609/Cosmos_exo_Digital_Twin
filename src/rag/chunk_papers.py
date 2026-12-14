"""
M1-2 · Clinical Literature & JATS Full-Text XML Chunker (AI 4 RAG).

Builds data/processed/rag/chunks.jsonl from:
  1. Verified 2016–2026 Q1/Q2 full-text JATS XMLs in papers/fulltext/ (stripping
     <ref-list>, <back>, acknowledgments, funding, formulas, and bibliography noise).
  2. Verified 2016–2026 Q1/Q2 abstracts in data/processed/sci_active/sci_papers_q1_q2.csv
     and papers/metadata.csv.

Every chunk is cross-checked against data/exo_digital_twin.db (research_documents)
and tagged with explicit condition_tags ('sci', 'exo_general', 'stroke') so Phase-1
SCI queries never retrieve Stroke-only papers or unverified pre-2016 / Q3-Q4 papers.
"""

from __future__ import annotations

import csv
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from lxml import etree

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_METADATA_CSV = PROJECT_ROOT / "papers" / "metadata.csv"
DEFAULT_SCI_PAPERS_CSV = PROJECT_ROOT / "data" / "processed" / "sci_active" / "sci_papers_q1_q2.csv"
DEFAULT_FULLTEXT_DIR = PROJECT_ROOT / "papers" / "fulltext"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"
DEFAULT_RAG_DIR = PROJECT_ROOT / "data" / "processed" / "rag"
DEFAULT_CHUNKS_PATH = DEFAULT_RAG_DIR / "chunks.jsonl"
DEFAULT_MANIFEST_PATH = DEFAULT_RAG_DIR / "index_manifest.json"

# Tags stripped completely from JATS XML trees before text extraction
STRIP_XML_TAGS: tuple[str, ...] = (
    "ref-list",
    "back",
    "ack",
    "fn-group",
    "app-group",
    "supplementary-material",
    "bio",
    "notes",
    "author-notes",
    "permissions",
    "license",
    "copyright-statement",
    "table-wrap",
    "fig",
    "disp-formula",
    "inline-formula",
    "tex-math",
    "graphic",
    "media",
)

# Non-clinical boilerplate section headings skipped during body traversal
SKIP_SECTION_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*[\.\)\s]+)?(?:"
    r"acknowledg(?:e)?ment[s]?|"
    r"funding(?:\s+statement)?|"
    r"competing\s+interest[s]?|"
    r"conflict[s]?\s+of\s+interest|"
    r"declaration\s+of\s+(?:competing\s+)?interest[s]?|"
    r"author[s']?\s+contribution[s]?|"
    r"data\s+availability(?:\s+statement)?|"
    r"availability\s+of\s+data(?:\s+and\s+materials)?|"
    r"code\s+availability|"
    r"supplementary\s+(?:information|material[s]?|data)|"
    r"supporting\s+information|"
    r"abbreviation[s]?|"
    r"publisher['’]?s\s+note|"
    r"supplier[s]?|"
    r"reference[s]?|"
    r"bibliography|"
    r"ethics\s+(?:approval|declaration[s]?|statement)|"
    r"institutional\s+review\s+board(?:\s+statement)?|"
    r"informed\s+consent(?:\s+statement)?|"
    r"consent\s+for\s+publication|"
    r"disclosure[s]?|"
    r"open\s+access|"
    r"footnote[s]?"
    r")\b",
    re.IGNORECASE,
)

SCI_PATTERN = re.compile(
    r"spinal\s+cord|\bsci\b|parapleg|tetrapleg|quadripleg|\bwisci(?:-ii)?\b|"
    r"\bscim(?:-iii)?\b|autonomic\s+dysreflexia|\basia\s+impairment|\bais\s+[a-d]\b|"
    r"incomplete\s+sci|lower\s+extremity\s+motor\s+score|\blems\b|"
    r"neurogenic\s+(?:bladder|bowel)|myelopath|cauda\s+equina",
    re.IGNORECASE,
)

STROKE_PATTERN = re.compile(
    r"\bstroke\b|hemipleg|hemipares|post-stroke|poststroke|"
    r"cerebrovascular\s+accident|\bfugl-meyer\b|\bfma(?:-le)?\b",
    re.IGNORECASE,
)

SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")
WHITESPACE_RE = re.compile(r"\s+")
EMPTY_BRACKETS_RE = re.compile(r"\[\s*[,;–\-]*\s*\]|\(\s*[,;–\-]*\s*\)")


def clean_text(text: str) -> str:
    """Normalize whitespace and strip empty citation brackets left after removing xrefs."""
    text = EMPTY_BRACKETS_RE.sub("", text)
    text = WHITESPACE_RE.sub(" ", text).strip()
    return text


def classify_conditions(
    title: str,
    abstract: str,
    *,
    in_sci_active_csv: bool,
) -> list[str]:
    """Assign explicit condition tags ('sci', 'exo_general', 'stroke', 'other_neuro')."""
    combined = f"{title} {abstract}"
    tags: list[str] = []
    has_sci = bool(SCI_PATTERN.search(combined))
    has_stroke = bool(STROKE_PATTERN.search(combined))

    if has_sci:
        tags.append("sci")
    if has_stroke:
        tags.append("stroke")
    if in_sci_active_csv and not has_sci and not has_stroke:
        # General exoskeleton biomechanics, gait control, or neurorehab guidelines
        tags.append("exo_general")
    if not tags:
        tags.append("other_neuro")
    return tags


def _local_tag(el: etree._Element) -> str:
    tag = el.tag
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def strip_non_content_xml(root: etree._Element) -> None:
    """In-place removal of <ref-list>, <back>, bibliographic xrefs, tables, formulas, etc."""
    strip_set = set(STRIP_XML_TAGS)
    to_remove: list[etree._Element] = []
    for el in root.iter():
        ltag = _local_tag(el)
        if ltag in strip_set or ltag == "math":
            to_remove.append(el)
        elif ltag == "xref" and el.attrib.get("ref-type") in ("bibr", "fn", " supplementary-material"):
            to_remove.append(el)

    for el in to_remove:
        parent = el.getparent()
        if parent is not None:
            # Preserve tail text attached after an inline <xref>
            if el.tail:
                prev = el.getprevious()
                if prev is not None:
                    prev.tail = (prev.tail or "") + el.tail
                else:
                    parent.text = (parent.text or "") + el.tail
            parent.remove(el)


def split_long_paragraph(text: str, target_words: int = 210, overlap_words: int = 35) -> list[str]:
    """Split an oversized paragraph along sentence boundaries with mild word overlap."""
    words = text.split()
    if len(words) <= target_words + 40:
        return [text]

    sentences = SENTENCE_SPLIT_RE.split(text)
    if len(sentences) <= 1:
        # Fallback hard window split
        step = max(target_words - overlap_words, 50)
        return [
            " ".join(words[i : i + target_words])
            for i in range(0, len(words), step)
            if len(words[i : i + target_words]) >= 25
        ]

    chunks: list[str] = []
    cur_sents: list[str] = []
    cur_words = 0

    for sent in sentences:
        s_words = len(sent.split())
        if cur_words + s_words > target_words and cur_sents:
            chunks.append(" ".join(cur_sents))
            # Keep trailing sentence(s) up to overlap_words for context continuity
            overlap_buf: list[str] = []
            ow = 0
            for prev_s in reversed(cur_sents):
                pw = len(prev_s.split())
                if ow + pw <= overlap_words or not overlap_buf:
                    overlap_buf.insert(0, prev_s)
                    ow += pw
                if ow >= overlap_words:
                    break
            cur_sents = overlap_buf
            cur_words = sum(len(x.split()) for x in cur_sents)
        cur_sents.append(sent)
        cur_words += s_words

    if cur_sents and cur_words >= 20:
        chunks.append(" ".join(cur_sents))
    return chunks


def extract_jats_sections(
    xml_path: Path,
    *,
    target_words: int = 210,
    min_words: int = 30,
) -> list[tuple[str, str]]:
    """
    Parse a JATS XML file, strip <ref-list>/<back>/boilerplate, and return
    [(section_title, chunk_text), ...] for body content.
    """
    parser = etree.XMLParser(recover=True, remove_comments=True)
    tree = etree.parse(str(xml_path), parser)
    root = tree.getroot()
    strip_non_content_xml(root)

    body = None
    for el in root.iter():
        if _local_tag(el) == "body":
            body = el
            break
    if body is None:
        return []

    section_paragraphs: list[tuple[str, list[str]]] = []

    def collect_sec(sec_el: etree._Element, parent_title: str = "") -> None:
        title_el = None
        direct_paras: list[str] = []
        sub_secs: list[etree._Element] = []

        for child in sec_el:
            ctag = _local_tag(child)
            if ctag == "title" and title_el is None:
                title_el = child
            elif ctag == "p":
                ptxt = clean_text(" ".join(child.itertext()))
                if ptxt:
                    direct_paras.append(ptxt)
            elif ctag == "sec":
                sub_secs.append(child)
            elif ctag == "list":
                ltxt = clean_text(" ".join(child.itertext()))
                if ltxt:
                    direct_paras.append(ltxt)

        sec_title = clean_text(" ".join(title_el.itertext())) if title_el is not None else ""
        if sec_title and SKIP_SECTION_RE.search(sec_title):
            return

        full_title = (
            f"{parent_title} > {sec_title}"
            if (parent_title and sec_title)
            else (sec_title or parent_title or "Body")
        )
        if direct_paras:
            section_paragraphs.append((full_title, direct_paras))
        for sub in sub_secs:
            collect_sec(sub, full_title)

    # Top-level direct paragraphs inside <body> (if any) + top-level <sec> elements
    root_paras: list[str] = []
    for child in body:
        ctag = _local_tag(child)
        if ctag == "p":
            ptxt = clean_text(" ".join(child.itertext()))
            if ptxt:
                root_paras.append(ptxt)
        elif ctag == "sec":
            collect_sec(child, "")
    if root_paras:
        section_paragraphs.insert(0, ("Body", root_paras))

    chunks: list[tuple[str, str]] = []
    for sec_title, paras in section_paragraphs:
        buf: list[str] = []
        buf_words = 0
        for para in paras:
            for piece in split_long_paragraph(para, target_words=target_words):
                pw = len(piece.split())
                if buf_words + pw > target_words + 45 and buf:
                    combined = " ".join(buf)
                    if len(combined.split()) >= min_words:
                        chunks.append((sec_title, combined))
                    buf = [piece]
                    buf_words = pw
                else:
                    buf.append(piece)
                    buf_words += pw
        if buf:
            combined = " ".join(buf)
            if len(combined.split()) >= min_words:
                chunks.append((sec_title, combined))
    return chunks


def load_db_verified_records(db_path: Path = DEFAULT_DB_PATH) -> tuple[set[str], set[str]]:
    """Return (verified_uids, verified_dois) present in exo_digital_twin.db."""
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    rows = cur.execute("SELECT uid, doi FROM research_documents").fetchall()
    con.close()
    uids = {str(r[0]).strip() for r in rows if r[0]}
    dois = {str(r[1]).strip().lower() for r in rows if r[1] and str(r[1]).strip()}
    return uids, dois


def _slug(val: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", val).strip("_")[:64]


def build_rag_chunks(
    *,
    metadata_csv: Path = DEFAULT_METADATA_CSV,
    sci_papers_csv: Path = DEFAULT_SCI_PAPERS_CSV,
    fulltext_dir: Path = DEFAULT_FULLTEXT_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    chunks_out: Path = DEFAULT_CHUNKS_PATH,
    manifest_out: Path = DEFAULT_MANIFEST_PATH,
) -> dict[str, Any]:
    """
    Build chunks.jsonl from all verified 2016–2026 Q1/Q2 SCI abstracts and JATS XMLs.
    Returns summary statistics written to index_manifest.json.
    """
    chunks_out.parent.mkdir(parents=True, exist_ok=True)
    db_uids, db_dois = load_db_verified_records(db_path)

    with sci_papers_csv.open(encoding="utf-8") as f:
        sci_active_uids = {r["uid"].strip() for r in csv.DictReader(f) if r.get("uid")}

    with metadata_csv.open(encoding="utf-8") as f:
        all_papers = list(csv.DictReader(f))

    total_chunks = 0
    abstract_chunks = 0
    xml_chunks = 0
    xml_papers_parsed = 0
    sci_eligible_chunks = 0
    doi_verified_chunks = 0

    with chunks_out.open("w", encoding="utf-8") as out_f:
        for row in all_papers:
            uid = (row.get("uid") or "").strip()
            if not uid or uid not in db_uids:
                continue

            year = int(float(row.get("year") or 0))
            quartile = (row.get("journal_quartile") or "").strip().upper()
            if year < 2016 or quartile not in ("Q1", "Q2"):
                continue

            in_sci_csv = uid in sci_active_uids
            ft_rel = (row.get("fulltext_path") or "").strip()
            xml_path = (PROJECT_ROOT / "papers" / ft_rel) if ft_rel else None
            has_xml = bool(xml_path and xml_path.is_file() and xml_path.parent == fulltext_dir)

            # Index all 1,769 SCI-active Q1/Q2 papers AND all verified Q1/Q2 full-text XMLs
            if not in_sci_csv and not has_xml:
                continue

            doi = (row.get("doi") or "").strip()
            pmid = (row.get("pmid") or "").strip()
            pmcid = (row.get("pmcid") or "").strip()
            title = clean_text(row.get("title") or "")
            abstract = clean_text(row.get("abstract") or "")
            journal = clean_text(row.get("journal") or "")
            evidence_level = (row.get("evidence_level") or "observational").strip()
            domain_focus = (row.get("domain_focus") or "").strip()

            cond_tags = classify_conditions(title, abstract, in_sci_active_csv=in_sci_csv)
            doi_in_db = bool(doi and doi.lower() in db_dois)
            base_id = _slug(pmcid or doi or uid)

            base_meta = {
                "uid": uid,
                "doi": doi,
                "pmid": pmid,
                "pmcid": pmcid,
                "title": title,
                "journal": journal,
                "year": year,
                "journal_quartile": quartile,
                "evidence_level": evidence_level,
                "domain_focus": domain_focus,
                "condition_tags": cond_tags,
                "in_db": True,
                "doi_in_db": doi_in_db,
                "provenance": "published_aggregate",
            }

            # 1. Abstract chunk
            if abstract and len(abstract.split()) >= 20:
                rec = {
                    "chunk_id": f"{base_id}__abs",
                    **base_meta,
                    "section": "Abstract",
                    "source_type": "abstract",
                    "word_count": len(abstract.split()),
                    "text": abstract,
                }
                out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                total_chunks += 1
                abstract_chunks += 1
                if "sci" in cond_tags or "exo_general" in cond_tags:
                    sci_eligible_chunks += 1
                if doi_in_db:
                    doi_verified_chunks += 1

            # 2. Full-text JATS XML body chunks (with <ref-list> & boilerplate stripped)
            if has_xml and xml_path is not None:
                sec_chunks = extract_jats_sections(xml_path)
                if sec_chunks:
                    xml_papers_parsed += 1
                for idx, (sec_title, ctext) in enumerate(sec_chunks, start=1):
                    rec = {
                        "chunk_id": f"{base_id}__ft{idx:03d}",
                        **base_meta,
                        "section": sec_title,
                        "source_type": "fulltext_xml",
                        "word_count": len(ctext.split()),
                        "text": ctext,
                    }
                    out_f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    total_chunks += 1
                    xml_chunks += 1
                    if "sci" in cond_tags or "exo_general" in cond_tags:
                        sci_eligible_chunks += 1
                    if doi_in_db:
                        doi_verified_chunks += 1

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "chunks_path": str(chunks_out.relative_to(PROJECT_ROOT)),
        "total_chunks": total_chunks,
        "abstract_chunks": abstract_chunks,
        "fulltext_xml_chunks": xml_chunks,
        "xml_papers_parsed": xml_papers_parsed,
        "sci_active_papers_input": len(sci_active_uids),
        "sci_eligible_chunks": sci_eligible_chunks,
        "doi_verified_chunks": doi_verified_chunks,
        "filters_enforced": [
            "pub_year >= 2016",
            "journal_quartile in ('Q1', 'Q2')",
            "uid verified in exo_digital_twin.db (research_documents)",
            "JATS <ref-list>, <back>, acknowledgments, funding, formulas stripped",
            "Stroke-only papers isolated from condition='sci' pool",
        ],
    }
    manifest_out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    stats = build_rag_chunks()
    print(json.dumps(stats, indent=2))
