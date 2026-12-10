#!/usr/bin/env python3
"""
Collect research papers on commercial exoskeletons and physiotherapy/gait rehabilitation
(SCI + stroke) using official open scholarly APIs: Europe PMC and OpenAlex.

Uses Python standard library only. Collects metadata + abstracts for all hits,
and open-access full-text XML from Europe PMC where available.
"""

import argparse
import concurrent.futures
import csv
import http.client
import json
import logging
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

MAILTO = "student@example.com"
USER_AGENT = f"exo-digital-twin-research/0.1 (student project; mailto:{MAILTO})"
REQUEST_DELAY = 0.25
MAX_RETRIES = 3

EPMC_SEARCH_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
EPMC_FULLTEXT_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML"
OPENALEX_WORKS_URL = "https://api.openalex.org/works"

RELEVANCE_TERMS = [
    "exoskeleton",
    "gait",
    "walking",
    "locomotor",
    "rehabilitation",
    "physiotherapy",
    "physical therapy",
]

EPMC_QUERIES = {
    "exo_rehab": (
        '("powered exoskeleton" OR "wearable exoskeleton" OR "robotic exoskeleton" '
        'OR "exoskeleton-assisted" OR "lower limb exoskeleton") AND '
        '("spinal cord injury" OR stroke OR hemiplegia OR paraplegia) AND '
        '(rehabilitation OR "gait training" OR physiotherapy OR "physical therapy")'
    ),
    "commercial_brands": (
        '(Ekso OR EksoGT OR ReWalk OR Indego OR "hybrid assistive limb" '
        'OR Atalante OR Lokomat OR "Cosmos Bionics") AND '
        "(rehabilitation OR gait OR walking)"
    ),
    "physio_guidelines": (
        '("locomotor training" OR "gait rehabilitation" OR "gait training") AND '
        '("clinical practice guideline" OR "systematic review" OR "meta-analysis") AND '
        '(stroke OR "spinal cord injury")'
    ),
    "recovery_prognosis": (
        '(prognosis OR "recovery trajectory" OR "recovery curve" OR prediction) AND '
        '(walking OR gait) AND (stroke OR "spinal cord injury") AND rehabilitation'
    ),
    "ai_digital_twin": (
        '("digital twin" OR "machine learning" OR "deep learning") AND '
        '(exoskeleton OR "gait rehabilitation")'
    ),
}

OPENALEX_QUERIES = {
    "exo_rehab": [
        "powered exoskeleton spinal cord injury stroke gait rehabilitation",
        "robotic lower limb exoskeleton physiotherapy walking rehabilitation",
    ],
    "commercial_brands": [
        "Ekso ReWalk Indego Lokomat exoskeleton gait rehabilitation",
        "hybrid assistive limb Atalante exoskeleton walking rehabilitation",
    ],
    "physio_guidelines": [
        "gait rehabilitation clinical practice guideline stroke spinal cord injury",
        "locomotor training systematic review meta-analysis stroke spinal cord injury",
    ],
    "recovery_prognosis": [
        "walking recovery prognosis trajectory stroke spinal cord injury rehabilitation",
    ],
    "ai_digital_twin": [
        "machine learning digital twin exoskeleton gait rehabilitation",
    ],
}

CSV_FIELDS = [
    "uid",
    "doi",
    "pmid",
    "pmcid",
    "title",
    "authors",
    "year",
    "journal",
    "abstract",
    "is_oa",
    "oa_url",
    "evidence_level",
    "citations",
    "query_tags",
    "sources",
    "fulltext_path",
]


def setup_logging(log_path: Path) -> logging.Logger:
    logger = logging.getLogger("collect_papers")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()

    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    return logger


_rate_lock = threading.Lock()
_last_req_time = 0.0


def http_get(url: str, logger: logging.Logger, allow_not_found: bool = False) -> bytes | None:
    """Polite HTTP GET with retry and exponential backoff."""
    global _last_req_time
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(MAX_RETRIES):
        with _rate_lock:
            now = time.monotonic()
            wait_gap = REQUEST_DELAY - (now - _last_req_time)
            if wait_gap > 0:
                time.sleep(wait_gap)
            _last_req_time = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            if allow_not_found and e.code in (400, 404):
                return None
            if e.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES - 1:
                wait = (2 ** attempt) * 2
                logger.warning("HTTP %s for %s; retrying in %ss...", e.code, url[:120], wait)
                time.sleep(wait)
                continue
            logger.warning("HTTP %s failed for %s", e.code, url[:120])
            return None
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as e:
            if attempt < MAX_RETRIES - 1:
                wait = (2 ** attempt) * 2
                logger.warning("Network error (%s) for %s; retrying in %ss...", e, url[:120], wait)
                time.sleep(wait)
                continue
            logger.warning("Network error failed for %s: %s", url[:120], e)
            return None
    return None


def clean_doi(raw: str | None) -> str:
    if not raw:
        return ""
    s = raw.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if s.startswith(prefix):
            s = s[len(prefix):]
    return s.strip()


def clean_pmid(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip()
    m = re.search(r"(\d+)$", s)
    return m.group(1) if m else ""


def clean_pmcid(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip().rstrip("/")
    m = re.search(r"(PMC\d+)", s, re.IGNORECASE)
    return m.group(1).upper() if m else ""


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    return re.sub(r"[^a-z0-9]", "", title.lower())


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    # Strip basic HTML/XML tags that sometimes appear in titles/abstracts
    s = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", s).strip()


def reconstruct_abstract(inverted_index: dict | None) -> str:
    if not inverted_index or not isinstance(inverted_index, dict):
        return ""
    positions = []
    for word, idxs in inverted_index.items():
        if isinstance(idxs, list):
            for idx in idxs:
                positions.append((idx, word))
    if not positions:
        return ""
    positions.sort(key=lambda x: x[0])
    return clean_text(" ".join(w for _, w in positions))


def classify_evidence(pub_types: list[str], title: str) -> str:
    blob = (" ".join(pub_types) + " " + title).lower()
    if (
        "practice guideline" in blob
        or "clinical practice guideline" in blob
        or "guideline" in blob
    ):
        return "guideline"
    if (
        "meta-analysis" in blob
        or "meta analysis" in blob
        or "systematic review" in blob
        or "cochrane" in blob
    ):
        return "meta-analysis/systematic review"
    if (
        "randomized controlled trial" in blob
        or "randomised controlled trial" in blob
        or "randomized trial" in blob
        or "randomised trial" in blob
        or re.search(r"\brct\b", blob)
    ):
        return "RCT"
    return "other"


def is_relevant(title: str, abstract: str) -> bool:
    blob = (title + " " + abstract).lower()
    return any(term in blob for term in RELEVANCE_TERMS)


def fetch_epmc_query(query_tag: str, query_str: str, limit: int, logger: logging.Logger) -> list[dict]:
    records = []
    cursor = "*"
    full_query = f"({query_str}) AND PUB_YEAR:[2005 TO 2026]"
    encoded_q = urllib.parse.quote(full_query, safe="")

    while len(records) < limit:
        page_size = min(250, limit - len(records))
        encoded_cursor = urllib.parse.quote(cursor, safe="")
        url = (
            f"{EPMC_SEARCH_URL}?query={encoded_q}&format=json&resultType=core"
            f"&pageSize={page_size}&cursorMark={encoded_cursor}"
        )
        raw = http_get(url, logger)
        if not raw:
            break
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as e:
            logger.warning("Europe PMC JSON decode error for %s: %s", query_tag, e)
            break

        results = data.get("resultList", {}).get("result", [])
        if not results:
            break

        for r in results:
            pmcid = clean_pmcid(r.get("pmcid"))
            is_oa = str(r.get("isOpenAccess", "")).upper() == "Y"
            oa_url = f"https://europepmc.org/articles/{pmcid}" if (is_oa and pmcid) else ""
            pub_types = []
            ptl = r.get("pubTypeList", {})
            if isinstance(ptl, dict):
                pts = ptl.get("pubType", [])
                if isinstance(pts, list):
                    pub_types = [str(p) for p in pts]
            journal = ""
            jinfo = r.get("journalInfo", {})
            if isinstance(jinfo, dict):
                j = jinfo.get("journal", {})
                if isinstance(j, dict):
                    journal = clean_text(j.get("title", ""))

            year_str = str(r.get("pubYear", "")).strip()
            year = int(year_str) if year_str.isdigit() else 0

            records.append(
                {
                    "doi": clean_doi(r.get("doi")),
                    "pmid": clean_pmid(r.get("pmid")),
                    "pmcid": pmcid,
                    "title": clean_text(r.get("title")),
                    "authors": clean_text(r.get("authorString")),
                    "year": year,
                    "journal": journal,
                    "abstract": clean_text(r.get("abstractText")),
                    "is_oa": is_oa,
                    "oa_url": oa_url,
                    "pub_types": pub_types,
                    "citations": int(r.get("citedByCount") or 0),
                    "query_tag": query_tag,
                    "source": "europepmc",
                }
            )
            if len(records) >= limit:
                break

        next_cursor = data.get("nextCursorMark")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor

    logger.info("Europe PMC [%s]: fetched %d records", query_tag, len(records))
    return records


def fetch_openalex_query(query_tag: str, queries: list[str], limit: int, logger: logging.Logger) -> list[dict]:
    records = []
    per_subquery_limit = max(1, limit // len(queries))

    for subq in queries:
        fetched_sub = 0
        cursor = "*"
        encoded_q = urllib.parse.quote(subq, safe="")
        while fetched_sub < per_subquery_limit and len(records) < limit:
            per_page = min(200, per_subquery_limit - fetched_sub)
            encoded_cursor = urllib.parse.quote(cursor, safe="")
            url = (
                f"{OPENALEX_WORKS_URL}?search={encoded_q}"
                f"&filter=publication_year:2005-2026"
                f"&per-page={per_page}&cursor={encoded_cursor}"
                f"&mailto={urllib.parse.quote(MAILTO, safe='')}"
            )
            raw = http_get(url, logger)
            if not raw:
                break
            try:
                data = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as e:
                logger.warning("OpenAlex JSON decode error for %s: %s", query_tag, e)
                break

            results = data.get("results", [])
            if not results:
                break

            for r in results:
                ids = r.get("ids") or {}
                doi = clean_doi(r.get("doi") or ids.get("doi"))
                pmid = clean_pmid(ids.get("pmid"))
                pmcid = clean_pmcid(ids.get("pmcid"))
                title = clean_text(r.get("title") or r.get("display_name"))

                authors_list = []
                for auth in r.get("authorships") or []:
                    a = auth.get("author") or {}
                    name = a.get("display_name")
                    if name:
                        authors_list.append(name)
                authors = ", ".join(authors_list)

                year = int(r.get("publication_year") or 0)

                journal = ""
                ploc = r.get("primary_location") or {}
                if isinstance(ploc, dict):
                    src = ploc.get("source") or {}
                    if isinstance(src, dict):
                        journal = clean_text(src.get("display_name"))

                abstract = reconstruct_abstract(r.get("abstract_inverted_index"))
                oa_info = r.get("open_access") or {}
                is_oa = bool(oa_info.get("is_oa"))
                oa_url = oa_info.get("oa_url") or ""
                wtype = str(r.get("type") or "")
                pub_types = [wtype] if wtype else []
                citations = int(r.get("cited_by_count") or 0)

                records.append(
                    {
                        "doi": doi,
                        "pmid": pmid,
                        "pmcid": pmcid,
                        "title": title,
                        "authors": authors,
                        "year": year,
                        "journal": journal,
                        "abstract": abstract,
                        "is_oa": is_oa,
                        "oa_url": oa_url,
                        "pub_types": pub_types,
                        "citations": citations,
                        "query_tag": query_tag,
                        "source": "openalex",
                    }
                )
                fetched_sub += 1
                if fetched_sub >= per_subquery_limit or len(records) >= limit:
                    break

            next_cursor = (data.get("meta") or {}).get("next_cursor")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor

    logger.info("OpenAlex   [%s]: fetched %d records", query_tag, len(records))
    return records


def merge_and_dedupe(raw_records: list[dict], logger: logging.Logger) -> list[dict]:
    merged: dict[str, dict] = {}
    doi_index: dict[str, str] = {}
    pmid_index: dict[str, str] = {}
    title_index: dict[str, str] = {}

    for r in raw_records:
        doi = r["doi"]
        pmid = r["pmid"]
        ntitle = normalize_title(r["title"])

        if not doi and not pmid and not ntitle:
            continue

        uid = None
        if doi and doi in doi_index:
            uid = doi_index[doi]
        elif pmid and pmid in pmid_index:
            uid = pmid_index[pmid]
        elif ntitle and ntitle in title_index:
            uid = title_index[ntitle]

        if uid is None:
            if doi:
                uid = f"doi:{doi}"
            elif pmid:
                uid = f"pmid:{pmid}"
            else:
                uid = f"title:{ntitle[:80]}"

            merged[uid] = {
                "uid": uid,
                "doi": doi,
                "pmid": pmid,
                "pmcid": r["pmcid"],
                "title": r["title"],
                "authors": r["authors"],
                "year": r["year"],
                "journal": r["journal"],
                "abstract": r["abstract"],
                "is_oa": bool(r["is_oa"]),
                "oa_url": r["oa_url"],
                "pub_types": set(r["pub_types"]),
                "citations": r["citations"],
                "query_tags": {r["query_tag"]},
                "sources": {r["source"]},
                "fulltext_path": "",
            }
        else:
            m = merged[uid]
            if doi and not m["doi"]:
                m["doi"] = doi
            if pmid and not m["pmid"]:
                m["pmid"] = pmid
            if r["pmcid"] and not m["pmcid"]:
                m["pmcid"] = r["pmcid"]
            if r["title"] and len(r["title"]) > len(m["title"]):
                m["title"] = r["title"]
            if r["authors"] and len(r["authors"]) > len(m["authors"]):
                m["authors"] = r["authors"]
            if r["year"] and not m["year"]:
                m["year"] = r["year"]
            if r["journal"] and not m["journal"]:
                m["journal"] = r["journal"]
            if r["abstract"] and len(r["abstract"]) > len(m["abstract"]):
                m["abstract"] = r["abstract"]
            m["is_oa"] = m["is_oa"] or bool(r["is_oa"])
            if r["oa_url"] and not m["oa_url"]:
                m["oa_url"] = r["oa_url"]
            m["pub_types"].update(r["pub_types"])
            m["citations"] = max(m["citations"], r["citations"])
            m["query_tags"].add(r["query_tag"])
            m["sources"].add(r["source"])

        if doi:
            doi_index[doi] = uid
        if pmid:
            pmid_index[pmid] = uid
        if ntitle:
            title_index[ntitle] = uid

    total_deduped = len(merged)
    filtered = []
    dropped = 0
    for rec in merged.values():
        if not is_relevant(rec["title"], rec["abstract"]):
            dropped += 1
            continue
        rec["evidence_level"] = classify_evidence(list(rec["pub_types"]), rec["title"])
        rec["query_tags_set"] = rec["query_tags"]
        rec["sources_set"] = rec["sources"]
        rec["query_tags"] = ";".join(sorted(rec["query_tags"]))
        rec["sources"] = ";".join(sorted(rec["sources"]))
        filtered.append(rec)

    filtered.sort(key=lambda x: (-x["citations"], -x["year"], x["title"]))
    logger.info(
        "Raw=%d -> Deduped=%d -> Relevant=%d (dropped %d off-topic)",
        len(raw_records),
        total_deduped,
        len(filtered),
        dropped,
    )
    return filtered


def is_core_paper(rec: dict) -> bool:
    return (
        rec["evidence_level"] in ("meta-analysis/systematic review", "RCT", "guideline")
        or "commercial_brands" in rec["query_tags_set"]
    )


def download_fulltexts(
    records: list[dict], fulltext_dir: Path, max_downloads: int, logger: logging.Logger
) -> int:
    fulltext_dir.mkdir(parents=True, exist_ok=True)
    candidates = [r for r in records if r["is_oa"] and r["pmcid"]]
    # Prioritize core papers first, then citations descending
    candidates.sort(key=lambda r: (0 if is_core_paper(r) else 1, -r["citations"], -r["year"]))

    downloaded = 0
    reused = 0
    failed = 0
    to_fetch = []

    for rec in candidates:
        pmcid = rec["pmcid"]
        out_file = fulltext_dir / f"{pmcid}.xml"
        rel_path = f"fulltext/{pmcid}.xml"
        if out_file.exists() and out_file.stat().st_size > 100:
            rec["fulltext_path"] = rel_path
            reused += 1
            if reused >= max_downloads:
                break
        else:
            to_fetch.append(rec)

    remaining = max(0, max_downloads - reused)
    # Fetch in small batches so we stop cleanly at the cap
    idx = 0
    batch_size = 20
    while downloaded < remaining and idx < len(to_fetch):
        needed = remaining - downloaded
        batch = to_fetch[idx : idx + min(batch_size, needed)]
        idx += len(batch)

        def _fetch_one(rec: dict) -> tuple[dict, bool]:
            pmcid = rec["pmcid"]
            out_file = fulltext_dir / f"{pmcid}.xml"
            url = EPMC_FULLTEXT_URL.format(pmcid=pmcid)
            content = http_get(url, logger, allow_not_found=True)
            if content and len(content) > 100 and b"<" in content[:200]:
                out_file.write_bytes(content)
                return rec, True
            return rec, False

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            for rec, ok in pool.map(_fetch_one, batch):
                if ok:
                    rec["fulltext_path"] = f"fulltext/{rec['pmcid']}.xml"
                    downloaded += 1
                else:
                    failed += 1

        logger.info(
            "Full-text progress: %d downloaded, %d reused, %d unavailable (cap=%d)",
            downloaded,
            reused,
            failed,
            max_downloads,
        )

    logger.info(
        "Full-text complete: %d downloaded, %d reused, %d unavailable (cap=%d)",
        downloaded,
        reused,
        failed,
        max_downloads,
    )
    return downloaded + reused


def write_outputs(records: list[dict], out_dir: Path, logger: logging.Logger) -> None:
    # metadata.csv
    meta_csv = out_dir / "metadata.csv"
    with meta_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for rec in records:
            writer.writerow(rec)

    # metadata.jsonl
    meta_jsonl = out_dir / "metadata.jsonl"
    with meta_jsonl.open("w", encoding="utf-8") as f:
        for rec in records:
            row = {k: rec[k] for k in CSV_FIELDS}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    # core_papers.csv
    core = [r for r in records if is_core_paper(r)]
    core.sort(key=lambda x: (-x["citations"], -x["year"], x["title"]))
    core_csv = out_dir / "core_papers.csv"
    with core_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for rec in core:
            writer.writerow(rec)

    # summary.md
    tag_counts = Counter()
    source_counts = Counter()
    ev_counts = Counter()
    year_counts = Counter()
    journal_counts = Counter()
    oa_count = 0
    ft_count = 0

    for rec in records:
        for t in rec["query_tags_set"]:
            tag_counts[t] += 1
        for s in rec["sources_set"]:
            source_counts[s] += 1
        ev_counts[rec["evidence_level"]] += 1
        if rec["year"]:
            year_counts[rec["year"]] += 1
        if rec["journal"]:
            journal_counts[rec["journal"]] += 1
        if rec["is_oa"]:
            oa_count += 1
        if rec["fulltext_path"]:
            ft_count += 1

    lines = [
        "# Exoskeleton & Physiotherapy Research Paper Collection Summary",
        "",
        f"- **Total relevant unique papers:** {len(records)}",
        f"- **Core papers (guidelines, systematic reviews/meta-analyses, RCTs, commercial brands):** {len(core)}",
        f"- **Open-access papers:** {oa_count}",
        f"- **Full-text XMLs downloaded:** {ft_count}",
        "",
        "## Counts by Query Tag",
        "",
        "| Query Tag | Papers |",
        "|---|---:|",
    ]
    for tag, cnt in tag_counts.most_common():
        lines.append(f"| `{tag}` | {cnt} |")

    lines += [
        "",
        "## Counts by Source",
        "",
        "| Source | Papers |",
        "|---|---:|",
    ]
    for src, cnt in source_counts.most_common():
        lines.append(f"| `{src}` | {cnt} |")

    lines += [
        "",
        "## Counts by Evidence Level",
        "",
        "| Evidence Level | Papers |",
        "|---|---:|",
    ]
    for ev, cnt in ev_counts.most_common():
        lines.append(f"| {ev} | {cnt} |")

    lines += [
        "",
        "## Counts by Year",
        "",
        "| Year | Papers |",
        "|---|---:|",
    ]
    for yr in sorted(year_counts.keys()):
        lines.append(f"| {yr} | {year_counts[yr]} |")

    lines += [
        "",
        "## Top 15 Journals",
        "",
        "| Journal | Papers |",
        "|---|---:|",
    ]
    for j, cnt in journal_counts.most_common(15):
        j_safe = j.replace("|", "\\|")
        lines.append(f"| {j_safe} | {cnt} |")

    lines += [
        "",
        "## Top 25 Most-Cited Core Papers",
        "",
        "| # | Citations | Year | Evidence | Title | Journal | DOI |",
        "|---:|---:|---:|---|---|---|---|",
    ]
    for idx, rec in enumerate(core[:25], 1):
        title_safe = rec["title"].replace("|", "\\|")
        journal_safe = rec["journal"].replace("|", "\\|")
        doi_str = f"https://doi.org/{rec['doi']}" if rec["doi"] else ""
        lines.append(
            f"| {idx} | {rec['citations']} | {rec['year']} | {rec['evidence_level']} "
            f"| {title_safe} | {journal_safe} | {doi_str} |"
        )

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # README.md
    readme = """# Exoskeleton & Physiotherapy Research Paper Corpus

This directory contains metadata, abstracts, and open-access full-text XMLs collected for the Cosmos Bionics exoskeleton digital twin project.

## Sources
- **Europe PMC REST API** (`https://www.ebi.ac.uk/europepmc/webservices/rest/`)
- **OpenAlex Works API** (`https://api.openalex.org/works`)

No publisher websites were scraped. Only official open scholarly APIs were queried.

## Files
- `metadata.csv` / `metadata.jsonl`: Deduplicated, relevance-filtered papers (2005–2026) with metadata, abstracts, evidence level tags, and full-text paths.
- `core_papers.csv`: High-priority subset (clinical practice guidelines, systematic reviews/meta-analyses, RCTs, and commercial exoskeleton brand studies) sorted by citation count.
- `fulltext/`: Open-access full-text JATS XML files downloaded from Europe PMC (prioritizing core papers).
- `summary.md`: Breakdown by query tag, source, evidence level, year, top journals, and top 25 most-cited core papers.
- `collect.log`: Run log.

## How to Rerun
```bash
# Quick smoke test (50 results per query per source, up to 20 full-text XMLs)
python3 collect_papers.py --limit 50 --max-fulltext 20

# Full collection (1000 results per query per source, up to 500 full-text XMLs)
python3 collect_papers.py
```

## Licensing & Usage Note
- Paywalled articles include metadata and abstracts only.
- Full-text XML files in `fulltext/` come exclusively from Europe PMC open-access holdings. Respect each article's individual license (typically CC BY or CC BY-NC) before redistributing or using in commercial products.
"""
    (out_dir / "README.md").write_text(readme, encoding="utf-8")
    logger.info("Wrote metadata.csv, metadata.jsonl, core_papers.csv, summary.md, README.md")


def main() -> None:
    parser = argparse.ArgumentParser(description="Collect exoskeleton & physiotherapy research papers.")
    parser.add_argument("--limit", type=int, default=1000, help="Max results per query per source (default: 1000)")
    parser.add_argument("--max-fulltext", type=int, default=500, help="Max OA full-text XML downloads (default: 500)")
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path(__file__).resolve().parent),
        help="Output directory (default: directory of this script)",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    logger = setup_logging(out_dir / "collect.log")

    logger.info("Starting collection: limit=%d per query/source, max_fulltext=%d", args.limit, args.max_fulltext)
    raw_records = []

    for tag, q in EPMC_QUERIES.items():
        raw_records.extend(fetch_epmc_query(tag, q, args.limit, logger))

    for tag, qs in OPENALEX_QUERIES.items():
        raw_records.extend(fetch_openalex_query(tag, qs, args.limit, logger))

    records = merge_and_dedupe(raw_records, logger)
    download_fulltexts(records, out_dir / "fulltext", args.max_fulltext, logger)
    write_outputs(records, out_dir, logger)
    logger.info("Done.")


if __name__ == "__main__":
    main()
