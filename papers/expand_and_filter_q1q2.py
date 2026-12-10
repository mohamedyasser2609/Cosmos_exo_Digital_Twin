#!/usr/bin/env python3
"""
Expand the existing research paper corpus with clinical physiotherapy & neurorehabilitation
literature, classify all journals using official SCImago SJR quartiles (sjr_latest.csv),
and remove everything below Q1 and Q2 (Q3, Q4, and unranked venues).

Uses Python standard library only.
"""

import argparse
import concurrent.futures
import csv
import http.client
import json
import logging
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
USER_AGENT = f"exo-digital-twin-research/0.2 (student project; mailto:{MAILTO})"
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
    "neurorehabilitation",
    "physiotherapy",
    "physical therapy",
    "balance",
    "spasticity",
    "ambulation",
    "orthosis",
    "mobility",
]

EXO_TERMS = [
    "exoskeleton",
    "ekso",
    "rewalk",
    "indego",
    "atalante",
    "lokomat",
    "hybrid assistive limb",
    "cosmos bionics",
    "robotic gait",
    "robot-assisted gait",
    "electromechanical-assisted",
    "wearable robot",
]

PHYSIO_TERMS = [
    "physiotherapy",
    "physical therapy",
    "locomotor training",
    "treadmill training",
    "overground gait",
    "task-specific",
    "neurorehabilitation",
    "10-meter walk",
    "10 meter walk",
    "10mwt",
    "6-minute walk",
    "6 minute walk",
    "6mwt",
    "berg balance",
    "fugl-meyer",
    "timed up and go",
    "wisci",
    "functional ambulation",
    "spasticity",
    "foot drop",
    "ankle-foot orthosis",
    "functional electrical stimulation",
    "clinical practice guideline",
    "rehabilitation protocol",
    "treatment plan",
    "dose-response",
    "training intensity",
    "balance training",
    "motor relearning",
]

NEW_EPMC_QUERIES = {
    "physio_gait_interventions": (
        '("physical therapy" OR physiotherapy OR "gait training" OR "locomotor training" '
        'OR "body weight supported treadmill" OR "task-specific training" OR "high-intensity gait") AND '
        '(stroke OR "spinal cord injury") AND '
        '("randomized controlled trial" OR "clinical trial" OR "systematic review" OR "meta-analysis")'
    ),
    "physio_outcome_measures": (
        '("10-meter walk test" OR "6-minute walk test" OR "Berg Balance Scale" OR "Fugl-Meyer" '
        'OR "Timed Up and Go" OR "WISCI" OR "Functional Ambulation Category" '
        'OR "minimal clinically important difference") AND '
        '(stroke OR "spinal cord injury") AND (physiotherapy OR "physical therapy" OR rehabilitation)'
    ),
    "physio_impairments_spasticity": (
        '(spasticity OR "foot drop" OR "knee hyperextension" OR circumduction '
        'OR "gait asymmetry" OR "balance impairment") AND '
        '(physiotherapy OR "physical therapy" OR "functional electrical stimulation" '
        'OR "ankle-foot orthosis" OR rehabilitation) AND (stroke OR "spinal cord injury")'
    ),
    "physio_dosage_fitt": (
        '(dosage OR "dose-response" OR "therapy dose" OR "training intensity" OR "high-intensity") AND '
        '("gait rehabilitation" OR "locomotor training" OR physiotherapy OR "physical therapy" OR neurorehabilitation) '
        'AND (stroke OR "spinal cord injury")'
    ),
    "neurorehab_journals_core": (
        '(JOURNAL:"Arch Phys Med Rehabil" OR JOURNAL:"Neurorehabil Neural Repair" '
        'OR JOURNAL:"Phys Ther" OR JOURNAL:"J Neurol Phys Ther" OR JOURNAL:"Clin Rehabil" '
        'OR JOURNAL:"Spinal Cord" OR JOURNAL:"Stroke" OR JOURNAL:"Gait Posture" '
        'OR JOURNAL:"Top Stroke Rehabil" OR JOURNAL:"Disabil Rehabil") AND '
        '(gait OR walking OR mobility OR balance OR locomotion) AND '
        '(rehabilitation OR physiotherapy OR "physical therapy" OR training)'
    ),
    "clinical_decision_rehab": (
        '("treatment plan" OR "rehabilitation protocol" OR "clinical decision" '
        'OR "individualized rehabilitation" OR "personalized rehabilitation") AND '
        '(physiotherapy OR "physical therapy" OR "gait rehabilitation" OR neurorehabilitation) '
        'AND (stroke OR "spinal cord injury")'
    ),
}

NEW_OPENALEX_QUERIES = {
    "physio_gait_interventions": [
        "physical therapy gait training stroke spinal cord injury randomized controlled trial",
        "high intensity locomotor training neurorehabilitation stroke spinal cord injury",
    ],
    "physio_outcome_measures": [
        "10 meter walk test 6 minute walk test Berg Balance Scale stroke spinal cord injury rehabilitation",
        "Fugl Meyer WISCI minimal clinically important difference gait physiotherapy",
    ],
    "physio_impairments_spasticity": [
        "spasticity foot drop gait asymmetry physiotherapy rehabilitation stroke spinal cord injury",
        "functional electrical stimulation ankle foot orthosis gait rehabilitation stroke",
    ],
    "physio_dosage_fitt": [
        "physiotherapy dosage intensity dose response gait rehabilitation stroke spinal cord injury",
    ],
    "neurorehab_journals_core": [
        "neurorehabilitation gait balance walking recovery stroke spinal cord injury physical therapy",
    ],
    "clinical_decision_rehab": [
        "personalized rehabilitation protocol clinical decision making physiotherapy stroke spinal cord injury",
    ],
}

JOURNAL_ALIASES = {
    "neurology report": "journal of neurologic physical therapy",
    "pm and r": "pm r",
    "pmr": "pm r",
    "ieee transactions on bio medical engineering": "ieee transactions on biomedical engineering",
    "cochrane database of systematic reviews": "cochrane database of systematic reviews",
    "plos one": "plos one",
    "journal of clinical medicine": "journal of clinical medicine",
    "archives of physical medicine and rehabilitation": "archives of physical medicine and rehabilitation",
    "neurorehabilitation and neural repair": "neurorehabilitation and neural repair",
    "physical therapy": "physical therapy",
    "clinical rehabilitation": "clinical rehabilitation",
    "disability and rehabilitation": "disability and rehabilitation",
    "topics in stroke rehabilitation": "topics in stroke rehabilitation",
    "gait and posture": "gait and posture",
    "spinal cord": "spinal cord",
    "stroke": "stroke",
    "journal of rehabilitation medicine": "journal of rehabilitation medicine",
    "american journal of physical medicine and rehabilitation": "american journal of physical medicine and rehabilitation",
    "european journal of physical and rehabilitation medicine": "european journal of physical and rehabilitation medicine",
    "journal of physiotherapy": "journal of physiotherapy",
    "physiotherapy": "physiotherapy",
    "bmj open": "bmj open",
    "annals of physical and rehabilitation medicine": "annals of physical and rehabilitation medicine",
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
    "journal_quartile",
    "sjr_score",
    "sjr_h_index",
    "sjr_categories",
    "domain_focus",
    "abstract",
    "is_oa",
    "oa_url",
    "evidence_level",
    "citations",
    "query_tags",
    "sources",
    "fulltext_path",
]

_rate_lock = threading.Lock()
_last_req_time = 0.0


def setup_logging(log_path: Path) -> logging.Logger:
    logger = logging.getLogger("expand_filter")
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


def http_get(url: str, logger: logging.Logger, allow_not_found: bool = False) -> bytes | None:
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
    m = re.search(r"(\d+)$", str(raw).strip())
    return m.group(1) if m else ""


def clean_pmcid(raw: str | None) -> str:
    if not raw:
        return ""
    m = re.search(r"(PMC\d+)", str(raw).strip().rstrip("/"), re.IGNORECASE)
    return m.group(1).upper() if m else ""


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    return re.sub(r"[^a-z0-9]", "", title.lower())


def clean_text(text: str | None) -> str:
    if not text:
        return ""
    s = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", s).strip()


def norm_journal(name: str | None) -> str:
    if not name:
        return ""
    s = name.lower().strip()
    # Strip subtitle after " : "
    s = re.split(r"\s+:\s+", s, maxsplit=1)[0]
    # Strip trailing parenthetical location e.g. (Basel, Switzerland)
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)
    s = s.replace("bio-medical", "biomedical")
    s = s.replace("&", " and ")
    s = re.sub(r"^the\s+", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def load_sjr_lookup(sjr_csv: Path, logger: logging.Logger) -> dict[str, dict]:
    sjr_map: dict[str, dict] = {}
    with sjr_csv.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = norm_journal(r["title"])
            if not k:
                continue
            sjr_val = float(r["sjr"] or 0)
            if k not in sjr_map or sjr_val > float(sjr_map[k]["sjr"] or 0):
                sjr_map[k] = r
            # Also index without spaces for short acronyms like "PM&R" -> "pmr"
            compact = k.replace(" ", "")
            if len(compact) <= 6 and compact not in sjr_map:
                sjr_map[compact] = r
    logger.info("Loaded SJR lookup with %d normalized journal keys from %s", len(sjr_map), sjr_csv.name)
    return sjr_map


def lookup_sjr(journal_name: str, sjr_map: dict[str, dict]) -> dict | None:
    if not journal_name:
        return None
    k = norm_journal(journal_name)
    if k in JOURNAL_ALIASES:
        alias_k = JOURNAL_ALIASES[k]
        if alias_k in sjr_map:
            return sjr_map[alias_k]
    if k in sjr_map:
        return sjr_map[k]
    # Handle multilingual PubMed titles separated by ". " (e.g. "International journal of rehabilitation research. Internationale Zeitschrift...")
    if ". " in journal_name:
        first_part = norm_journal(journal_name.split(". ", 1)[0])
        if first_part in JOURNAL_ALIASES and JOURNAL_ALIASES[first_part] in sjr_map:
            return sjr_map[JOURNAL_ALIASES[first_part]]
        if first_part in sjr_map:
            return sjr_map[first_part]
    # Try colon-stripped (even without space before colon)
    if ":" in journal_name:
        first_part = norm_journal(journal_name.split(":", 1)[0])
        if first_part in sjr_map:
            return sjr_map[first_part]
    return None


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
    if "practice guideline" in blob or "clinical practice guideline" in blob or "guideline" in blob:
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


def classify_domain(title: str, abstract: str, query_tags: set[str]) -> str:
    blob = (title + " " + abstract).lower()
    has_exo = any(t in blob for t in EXO_TERMS)
    has_physio = any(t in blob for t in PHYSIO_TERMS) or any(
        t.startswith("physio_") or t in ("neurorehab_journals_core", "clinical_decision_rehab")
        for t in query_tags
    )
    if has_exo and has_physio:
        return "both"
    if has_physio:
        return "physiotherapy_clinical"
    if has_exo:
        return "exoskeleton_only"
    return "physiotherapy_clinical"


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
                    "query_tags": {query_tag},
                    "sources": {"europepmc"},
                    "fulltext_path": "",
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
                        "query_tags": {query_tag},
                        "sources": {"openalex"},
                        "fulltext_path": "",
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


def load_existing_metadata(meta_csv: Path, logger: logging.Logger) -> list[dict]:
    if not meta_csv.exists():
        logger.warning("No existing metadata.csv found at %s", meta_csv)
        return []
    records = []
    with meta_csv.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            ev = r.get("evidence_level", "other")
            pub_types = []
            if ev == "guideline":
                pub_types.append("practice guideline")
            elif ev == "meta-analysis/systematic review":
                pub_types.append("systematic review")
            elif ev == "RCT":
                pub_types.append("randomized controlled trial")

            records.append(
                {
                    "doi": clean_doi(r.get("doi")),
                    "pmid": clean_pmid(r.get("pmid")),
                    "pmcid": clean_pmcid(r.get("pmcid")),
                    "title": clean_text(r.get("title")),
                    "authors": clean_text(r.get("authors")),
                    "year": int(r.get("year") or 0),
                    "journal": clean_text(r.get("journal")),
                    "abstract": clean_text(r.get("abstract")),
                    "is_oa": str(r.get("is_oa", "")).lower() == "true",
                    "oa_url": r.get("oa_url", ""),
                    "pub_types": pub_types,
                    "citations": int(r.get("citations") or 0),
                    "query_tags": {t for t in r.get("query_tags", "").split(";") if t},
                    "sources": {s for s in r.get("sources", "").split(";") if s},
                    "fulltext_path": r.get("fulltext_path", ""),
                }
            )
    logger.info("Loaded %d existing records from %s", len(records), meta_csv.name)
    return records


def merge_and_dedupe(all_records: list[dict], logger: logging.Logger) -> list[dict]:
    merged: dict[str, dict] = {}
    doi_index: dict[str, str] = {}
    pmid_index: dict[str, str] = {}
    title_index: dict[str, str] = {}

    for r in all_records:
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
                "query_tags": set(r["query_tags"]),
                "sources": set(r["sources"]),
                "fulltext_path": r.get("fulltext_path", ""),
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
            if r.get("fulltext_path") and not m["fulltext_path"]:
                m["fulltext_path"] = r["fulltext_path"]
            m["pub_types"].update(r["pub_types"])
            m["citations"] = max(m["citations"], r["citations"])
            m["query_tags"].update(r["query_tags"])
            m["sources"].update(r["sources"])

        if doi:
            doi_index[doi] = uid
        if pmid:
            pmid_index[pmid] = uid
        if ntitle:
            title_index[ntitle] = uid

    relevant = []
    dropped_offtopic = 0
    for rec in merged.values():
        if not is_relevant(rec["title"], rec["abstract"]):
            dropped_offtopic += 1
            continue
        rec["evidence_level"] = classify_evidence(list(rec["pub_types"]), rec["title"])
        rec["domain_focus"] = classify_domain(rec["title"], rec["abstract"], rec["query_tags"])
        relevant.append(rec)

    logger.info(
        "Merged total=%d -> Deduped=%d -> Relevant=%d (dropped %d off-topic)",
        len(all_records),
        len(merged),
        len(relevant),
        dropped_offtopic,
    )
    return relevant


def filter_q1_q2(
    records: list[dict], sjr_map: dict[str, dict], logger: logging.Logger
) -> tuple[list[dict], Counter, Counter]:
    quartile_audit = Counter()
    dropped_journals = Counter()
    kept = []

    for rec in records:
        hit = lookup_sjr(rec["journal"], sjr_map)
        if not hit:
            quartile_audit["unranked_or_unmatched"] += 1
            if rec["journal"]:
                dropped_journals[rec["journal"]] += 1
            continue

        q = hit["sjr_best_quartile"].strip().upper()
        quartile_audit[q] += 1
        if q not in ("Q1", "Q2"):
            dropped_journals[f"{rec['journal']} ({q})"] += 1
            continue

        rec["journal_quartile"] = q
        rec["sjr_score"] = hit["sjr"]
        rec["sjr_h_index"] = hit["h_index"]
        rec["sjr_categories"] = hit["categories"]
        rec["query_tags_set"] = set(rec["query_tags"])
        rec["sources_set"] = set(rec["sources"])
        rec["query_tags"] = ";".join(sorted(rec["query_tags"]))
        rec["sources"] = ";".join(sorted(rec["sources"]))
        kept.append(rec)

    kept.sort(key=lambda x: (0 if x["journal_quartile"] == "Q1" else 1, -x["citations"], -x["year"], x["title"]))
    logger.info("Quartile audit before filtering: %s", dict(quartile_audit))
    logger.info("Kept Q1+Q2 papers: %d (dropped %d below Q2 / unranked)", len(kept), len(records) - len(kept))
    return kept, quartile_audit, dropped_journals


def is_core_paper(rec: dict) -> bool:
    return (
        rec["evidence_level"] in ("meta-analysis/systematic review", "RCT", "guideline")
        or "commercial_brands" in rec["query_tags_set"]
        or "neurorehab_journals_core" in rec["query_tags_set"]
    )


def sync_fulltexts(
    records: list[dict], fulltext_dir: Path, max_new_downloads: int, logger: logging.Logger
) -> tuple[int, int, int]:
    fulltext_dir.mkdir(parents=True, exist_ok=True)
    valid_pmcids = {r["pmcid"] for r in records if r["pmcid"]}

    # 1. Remove XMLs for papers that were dropped (below Q1/Q2)
    removed = 0
    for xml_file in fulltext_dir.glob("*.xml"):
        if xml_file.stem not in valid_pmcids:
            xml_file.unlink()
            removed += 1
    logger.info("Pruned %d full-text XMLs belonging to dropped (<Q2 / unranked) papers", removed)

    # 2. Mark already-downloaded XMLs and collect top-priority new physiotherapy Q1/Q2 candidates
    reused = 0
    candidates = []
    for rec in records:
        pmcid = rec["pmcid"]
        if not pmcid:
            rec["fulltext_path"] = ""
            continue
        out_file = fulltext_dir / f"{pmcid}.xml"
        if out_file.exists() and out_file.stat().st_size > 100:
            rec["fulltext_path"] = f"fulltext/{pmcid}.xml"
            reused += 1
        elif rec["is_oa"]:
            rec["fulltext_path"] = ""
            candidates.append(rec)
        else:
            rec["fulltext_path"] = ""

    # Prioritize newly added physiotherapy_clinical & both papers in Q1 first, then high citations
    candidates.sort(
        key=lambda r: (
            0 if r["domain_focus"] in ("physiotherapy_clinical", "both") else 1,
            0 if r["journal_quartile"] == "Q1" else 1,
            0 if is_core_paper(r) else 1,
            -r["citations"],
            -r["year"],
        )
    )

    downloaded = 0
    failed = 0
    idx = 0
    batch_size = 20

    while downloaded < max_new_downloads and idx < len(candidates):
        needed = max_new_downloads - downloaded
        batch = candidates[idx : idx + min(batch_size, needed)]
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
            "New full-text progress: %d downloaded, %d reused, %d unavailable (new cap=%d)",
            downloaded,
            reused,
            failed,
            max_new_downloads,
        )

    logger.info(
        "Full-text sync complete: %d reused + %d newly downloaded = %d total XMLs (%d pruned)",
        reused,
        downloaded,
        reused + downloaded,
        removed,
    )
    return reused + downloaded, downloaded, removed


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        for rec in rows:
            writer.writerow(rec)


def write_outputs(
    records: list[dict],
    quartile_audit: Counter,
    dropped_journals: Counter,
    out_dir: Path,
    logger: logging.Logger,
) -> None:
    # Sort globally by citations desc for metadata.csv
    all_sorted = sorted(records, key=lambda x: (-x["citations"], -x["year"], x["title"]))
    write_csv(out_dir / "metadata.csv", all_sorted)

    with (out_dir / "metadata.jsonl").open("w", encoding="utf-8") as f:
        for rec in all_sorted:
            f.write(json.dumps({k: rec[k] for k in CSV_FIELDS}, ensure_ascii=False) + "\n")

    q1 = [r for r in all_sorted if r["journal_quartile"] == "Q1"]
    q2 = [r for r in all_sorted if r["journal_quartile"] == "Q2"]
    core = [r for r in all_sorted if is_core_paper(r)]

    write_csv(out_dir / "q1_papers.csv", q1)
    write_csv(out_dir / "q2_papers.csv", q2)
    write_csv(out_dir / "core_papers.csv", core)

    tag_counts = Counter()
    source_counts = Counter()
    ev_counts = Counter()
    domain_counts = Counter()
    year_counts = Counter()
    journal_counts = Counter()
    journal_q = {}
    oa_count = 0
    ft_count = 0

    for rec in all_sorted:
        for t in rec["query_tags_set"]:
            tag_counts[t] += 1
        for s in rec["sources_set"]:
            source_counts[s] += 1
        ev_counts[rec["evidence_level"]] += 1
        domain_counts[rec["domain_focus"]] += 1
        if rec["year"]:
            year_counts[rec["year"]] += 1
        if rec["journal"]:
            journal_counts[rec["journal"]] += 1
            journal_q[rec["journal"]] = rec["journal_quartile"]
        if rec["is_oa"]:
            oa_count += 1
        if rec["fulltext_path"]:
            ft_count += 1

    total_before = sum(quartile_audit.values())
    dropped_total = total_before - len(all_sorted)

    lines = [
        "# Exoskeleton & Physiotherapy Research Corpus Summary (Q1 & Q2 Only)",
        "",
        "Filtered using official **SCImago Journal Rank (SJR)** quartiles (`sjr_latest.csv`). "
        "All Q3, Q4, conference proceedings, preprints, and unranked venues have been removed.",
        "",
        f"- **Total Q1 + Q2 unique papers:** {len(all_sorted)} (from {total_before} relevant papers; removed {dropped_total} below Q2 / unranked)",
        f"- **Q1 papers:** {len(q1)} ({len(q1) * 100.0 / max(1, len(all_sorted)):.1f}%)",
        f"- **Q2 papers:** {len(q2)} ({len(q2) * 100.0 / max(1, len(all_sorted)):.1f}%)",
        f"- **Core high-evidence papers (guidelines, systematic reviews/meta-analyses, RCTs, core neurorehab/exo):** {len(core)}",
        f"- **Open-access papers:** {oa_count}",
        f"- **Full-text XMLs in `fulltext/`:** {ft_count}",
        "",
        "## Quartile Filtering Audit (Before Removal)",
        "",
        "| Category | Papers | Status |",
        "|---|---:|---|",
        f"| **Q1** | {quartile_audit.get('Q1', 0)} | Kept (`q1_papers.csv`) |",
        f"| **Q2** | {quartile_audit.get('Q2', 0)} | Kept (`q2_papers.csv`) |",
        f"| Q3 | {quartile_audit.get('Q3', 0)} | Removed |",
        f"| Q4 | {quartile_audit.get('Q4', 0)} | Removed |",
        f"| Unranked / Preprints / Conferences | {quartile_audit.get('unranked_or_unmatched', 0)} | Removed |",
        "",
        "## Domain Balance (Physiotherapy vs. Exoskeletons)",
        "",
        "| Domain Focus | Papers | Share |",
        "|---|---:|---:|",
    ]
    for dom, cnt in domain_counts.most_common():
        lines.append(f"| `{dom}` | {cnt} | {cnt * 100.0 / max(1, len(all_sorted)):.1f}% |")

    lines += [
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
        "## Counts by Evidence Level",
        "",
        "| Evidence Level | Papers |",
        "|---|---:|",
    ]
    for ev, cnt in ev_counts.most_common():
        lines.append(f"| {ev} | {cnt} |")

    lines += [
        "",
        "## Top 20 Q1/Q2 Journals",
        "",
        "| Journal | Quartile | Papers |",
        "|---|---|---:|",
    ]
    for j, cnt in journal_counts.most_common(20):
        j_safe = j.replace("|", "\\|")
        lines.append(f"| {j_safe} | **{journal_q[j]}** | {cnt} |")

    lines += [
        "",
        "## Top 15 Removed Venues (Q3 / Q4 / Unranked)",
        "",
        "| Venue | Removed Papers |",
        "|---|---:|",
    ]
    for j, cnt in dropped_journals.most_common(15):
        j_safe = j.replace("|", "\\|")
        lines.append(f"| {j_safe} | {cnt} |")

    physio_q1 = [r for r in q1 if r["domain_focus"] in ("physiotherapy_clinical", "both")]
    lines += [
        "",
        "## Top 20 Most-Cited Q1 Physiotherapy & Clinical Rehabilitation Papers",
        "",
        "| # | Citations | Year | Evidence | Title | Journal | DOI |",
        "|---:|---:|---:|---|---|---|---|",
    ]
    for idx, rec in enumerate(physio_q1[:20], 1):
        title_safe = rec["title"].replace("|", "\\|")
        journal_safe = rec["journal"].replace("|", "\\|")
        doi_str = f"https://doi.org/{rec['doi']}" if rec["doi"] else ""
        lines.append(
            f"| {idx} | {rec['citations']} | {rec['year']} | {rec['evidence_level']} "
            f"| {title_safe} | {journal_safe} | {doi_str} |"
        )

    exo_q1 = [r for r in q1 if r["domain_focus"] in ("exoskeleton_only", "both")]
    lines += [
        "",
        "## Top 20 Most-Cited Q1 Exoskeleton & Robotic Gait Papers",
        "",
        "| # | Citations | Year | Evidence | Title | Journal | DOI |",
        "|---:|---:|---:|---|---|---|---|",
    ]
    for idx, rec in enumerate(exo_q1[:20], 1):
        title_safe = rec["title"].replace("|", "\\|")
        journal_safe = rec["journal"].replace("|", "\\|")
        doi_str = f"https://doi.org/{rec['doi']}" if rec["doi"] else ""
        lines.append(
            f"| {idx} | {rec['citations']} | {rec['year']} | {rec['evidence_level']} "
            f"| {title_safe} | {journal_safe} | {doi_str} |"
        )

    lines += [
        "",
        "## Counts by Year",
        "",
        "| Year | Papers |",
        "|---|---:|",
    ]
    for yr in sorted(year_counts.keys()):
        lines.append(f"| {yr} | {year_counts[yr]} |")

    (out_dir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    readme = """# Exoskeleton & Physiotherapy Research Paper Corpus (Q1 & Q2)

Curated research corpus for the Cosmos Bionics exoskeleton digital twin & physiotherapy AI copilot project.

## Sources & Quality Filtering
- **Literature APIs:** Europe PMC REST API & OpenAlex Works API (2005–2026). No publisher scraping.
- **Journal Quality Filter:** Official SCImago Journal Rank (SJR) quartiles (`sjr_latest.csv`). Only **Q1** and **Q2** journals are retained; all Q3, Q4, conference proceedings, preprints, and unranked venues are excluded.

## Files
- `metadata.csv` / `metadata.jsonl`: All retained Q1 and Q2 papers with abstracts, DOIs, SJR quartile/score/H-index, `domain_focus` (`physiotherapy_clinical`, `both`, `exoskeleton_only`), evidence level, and full-text XML path.
- `q1_papers.csv`: All Q1 journal papers, sorted by citations.
- `q2_papers.csv`: All Q2 journal papers, sorted by citations.
- `core_papers.csv`: High-evidence Q1/Q2 subset (clinical practice guidelines, systematic reviews/meta-analyses, RCTs, core neurorehabilitation journals, commercial exoskeleton studies).
- `fulltext/`: Open-access JATS XML full texts from Europe PMC (strictly matching retained Q1/Q2 papers).
- `sjr_latest.csv`: SCImago SJR journal quartile lookup table.
- `summary.md`: Full breakdown of Q1/Q2 counts, domain balance, top journals, removed venues, and top-cited papers.
- `collect_papers.py` / `expand_and_filter_q1q2.py`: Reproducible collection and Q1/Q2 filtering scripts.
"""
    (out_dir / "README.md").write_text(readme, encoding="utf-8")
    logger.info("Wrote metadata.csv, metadata.jsonl, q1_papers.csv, q2_papers.csv, core_papers.csv, summary.md, README.md")


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand physiotherapy papers and filter corpus to Q1/Q2 journals.")
    parser.add_argument("--limit", type=int, default=500, help="Max results per new query per source (default: 500)")
    parser.add_argument("--max-new-fulltext", type=int, default=150, help="Max new OA full-text XML downloads (default: 150)")
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(Path(__file__).resolve().parent),
        help="Papers directory",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    logger = setup_logging(out_dir / "expand_filter.log")
    logger.info("Starting expansion + Q1/Q2 filtering (limit=%d, max_new_fulltext=%d)", args.limit, args.max_new_fulltext)

    sjr_map = load_sjr_lookup(out_dir / "sjr_latest.csv", logger)
    all_records = load_existing_metadata(out_dir / "metadata.csv", logger)

    for tag, q in NEW_EPMC_QUERIES.items():
        all_records.extend(fetch_epmc_query(tag, q, args.limit, logger))

    for tag, qs in NEW_OPENALEX_QUERIES.items():
        all_records.extend(fetch_openalex_query(tag, qs, args.limit, logger))

    relevant = merge_and_dedupe(all_records, logger)
    kept, quartile_audit, dropped_journals = filter_q1_q2(relevant, sjr_map, logger)
    sync_fulltexts(kept, out_dir / "fulltext", args.max_new_fulltext, logger)
    write_outputs(kept, quartile_audit, dropped_journals, out_dir, logger)
    logger.info("Done.")


if __name__ == "__main__":
    main()
