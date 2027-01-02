"""
M1-2 · Offline BM25 Clinical Evidence Retriever (AI 4 RAG).

Loads data/processed/rag/chunks.jsonl into an offline rank_bm25 index with:
  - Clinical tokenization & abbreviation expansion (SCI, 10MWT, 6MWT, WISCI-II,
    SCIM-III, LEMS, MAS, T6, tSCS, ROM)
  - Strict condition filtering: condition="sci" (default) excludes Stroke-only
    papers and prioritizes explicit SCI Q1/Q2 RCTs, guidelines, and systematic reviews
  - 100% DB-verified DOI enforcement (require_doi=True by default)
  - Per-paper deduplication (max_per_paper=1 by default so top-k returns k distinct DOIs)
  - Automatic mtime-validated pickle caching for <50 ms offline queries
"""

from __future__ import annotations

import json
import pickle
import re
import sys
import time
from pathlib import Path
from typing import Any

from rank_bm25 import BM25Okapi

from src.rag.chunk_papers import DEFAULT_CHUNKS_PATH, DEFAULT_RAG_DIR, build_rag_chunks

DEFAULT_BM25_CACHE_PATH = DEFAULT_RAG_DIR / "bm25_cache.pkl"

TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)?")

STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "been", "being", "but", "by",
        "can", "could", "did", "do", "does", "done", "during", "each", "either",
        "for", "from", "further", "had", "has", "have", "having", "he", "her",
        "here", "hers", "him", "his", "how", "however", "i", "if", "in", "into",
        "is", "it", "its", "itself", "may", "might", "more", "most", "must",
        "no", "nor", "not", "of", "on", "once", "only", "or", "other", "our",
        "ours", "out", "over", "own", "same", "she", "should", "so", "some",
        "such", "than", "that", "the", "their", "theirs", "them", "then",
        "there", "these", "they", "this", "those", "through", "to", "too",
        "under", "until", "up", "very", "was", "we", "were", "what", "when",
        "where", "which", "while", "who", "whom", "why", "will", "with", "would",
        "also", "between", "both", "using", "used", "use", "study", "studies",
        "results", "based", "among", "within", "across",
    }
)

# Lightweight clinical query expansion so short clinician abbreviations match full prose
CLINICAL_QUERY_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "sci": ("spinal", "cord", "injury"),
    "10mwt": ("10-meter", "walk", "walking", "speed"),
    "6mwt": ("6-minute", "walk", "endurance", "distance"),
    "tug": ("timed", "up", "go"),
    "wisci": ("walking", "index", "spinal", "cord"),
    "wisci-ii": ("wisci", "walking", "index", "spinal"),
    "scim": ("spinal", "cord", "independence", "measure"),
    "scim-iii": ("scim", "independence", "measure"),
    "lems": ("lower", "extremity", "motor", "score"),
    "mas": ("modified", "ashworth", "spasticity"),
    "tscs": ("transcutaneous", "spinal", "cord", "stimulation"),
    "rom": ("range", "motion"),
    "ad": ("autonomic", "dysreflexia"),
    "oh": ("orthostatic", "hypotension"),
    "dvt": ("deep", "vein", "thrombosis", "venous", "thromboembolism"),
    "bmd": ("bone", "mineral", "density", "osteoporosis", "fracture"),
    "crutch": ("forearm", "crutches", "upper", "extremity", "weight", "bearing"),
    "overground": ("overground", "powered", "exoskeleton", "wearable"),
    "mcid": ("minimal", "clinically", "important", "difference"),
    "mdc": ("minimal", "detectable", "change"),
    "pressure": ("pressure", "injury", "ulcer", "skin", "integrity", "cuff"),
    "asymmetry": ("gait", "symmetry", "step", "length", "bilateral"),
    "fatigue": ("cadence", "decline", "muscle", "fatigue", "endurance"),
}

HORNBY_2020_DOI = "10.1097/npt.0000000000000303"
HORNBY_2020_SCOPE_CAVEAT = (
    "[SCOPE CAVEAT: Hornby 2020 recommends AGAINST robotic-assisted training to improve "
    "walking speed/distance in ambulatory chronic (>6 mo) incomplete SCI; its LIMITATIONS "
    "note it may not apply to non-ambulatory patients needing substantial physical assistance. "
    "Do NOT cite as support for overground exoskeleton walking plans.]"
)

EVIDENCE_BOOST: dict[str, float] = {
    "guideline": 1.14,
    "systematic_review": 1.10,
    "rct": 1.10,
    "clinical_trial": 1.05,
    "observational": 1.00,
}

_SECTION_HIGH_TERMS = ("result", "conclusion", "safety", "adverse", "limitation")
_SECTION_MID_TERMS = ("discussion", "abstract")
_SECTION_LOW_TERMS = ("reference", "acknowledg", "supplement", "funding", "declaration")


def _section_relevance_multiplier(section: str) -> float:
    sec = (section or "").strip().lower()
    if not sec:
        return 1.0
    if any(term in sec for term in _SECTION_LOW_TERMS):
        return 0.65
    if any(term in sec for term in _SECTION_HIGH_TERMS):
        return 1.12
    if any(term in sec for term in _SECTION_MID_TERMS):
        return 1.06
    return 1.0


def apply_scope_caveat(doi: str, text: str) -> str:
    """Append the Hornby 2020 applicability guard whenever that DOI is returned."""
    if (doi or "").strip().rstrip(".,;:)").lower() == HORNBY_2020_DOI:
        if HORNBY_2020_SCOPE_CAVEAT not in text:
            return f"{text.rstrip()}\n{HORNBY_2020_SCOPE_CAVEAT}"
    return text


def tokenize_clinical(text: str, *, expand_abbreviations: bool = False) -> list[str]:
    """Tokenize biomedical/engineering text while preserving hyphenated clinical scales."""
    raw_tokens = TOKEN_RE.findall(text.lower())
    out: list[str] = []
    for tok in raw_tokens:
        if tok in STOPWORDS or (len(tok) == 1 and not tok.isdigit()):
            continue
        out.append(tok)
        # Also split hyphenated tokens (e.g. 'wisci-ii' -> 'wisci') for recall
        if "-" in tok:
            head = tok.split("-", 1)[0]
            if len(head) >= 2 and head not in STOPWORDS:
                out.append(head)
        if expand_abbreviations and tok in CLINICAL_QUERY_EXPANSIONS:
            out.extend(CLINICAL_QUERY_EXPANSIONS[tok])
    return out


def _matches_condition(cond_tags: list[str], condition: str) -> bool:
    cond = (condition or "sci").strip().lower()
    if cond == "all":
        return True
    if cond == "sci":
        # Allow explicit SCI papers + general exoskeleton biomechanics/guidelines;
        # strictly exclude Stroke-only papers ('stroke' without 'sci').
        return ("sci" in cond_tags) or ("exo_general" in cond_tags)
    if cond == "sci_strict":
        return "sci" in cond_tags
    if cond == "stroke":
        return "stroke" in cond_tags
    return cond in cond_tags


class ClinicalBM25Retriever:
    """Offline BM25 retriever over verified 2016–2026 Q1/Q2 chunks."""

    def __init__(
        self,
        chunks_path: Path = DEFAULT_CHUNKS_PATH,
        cache_path: Path | None = DEFAULT_BM25_CACHE_PATH,
    ) -> None:
        if not chunks_path.is_file():
            build_rag_chunks(chunks_out=chunks_path)

        self.chunks_path = chunks_path
        self.chunks: list[dict[str, Any]] = []
        self.uid_to_indices: dict[str, list[int]] = {}
        self.chunk_id_to_index: dict[str, int] = {}
        with chunks_path.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    idx = len(self.chunks)
                    obj = json.loads(line)
                    self.chunks.append(obj)
                    uid = obj.get("uid", "")
                    if uid:
                        self.uid_to_indices.setdefault(uid, []).append(idx)
                    cid = obj.get("chunk_id", "")
                    if cid:
                        self.chunk_id_to_index[cid] = idx

        stat = chunks_path.stat()
        cache_sig = ("v2_sci_subindex", stat.st_size, int(stat.st_mtime_ns), len(self.chunks))
        self.sci_indices: list[int] = [
            i
            for i, c in enumerate(self.chunks)
            if _matches_condition(c.get("condition_tags") or [], "sci")
            and int(c.get("year", 0)) >= 2016
            and c.get("journal_quartile") in ("Q1", "Q2")
            and bool(c.get("doi"))
            and bool(c.get("doi_in_db", False))
        ]

        loaded_pair: tuple[BM25Okapi, BM25Okapi] | None = None
        if cache_path is not None and cache_path.is_file():
            try:
                with cache_path.open("rb") as cf:
                    saved_sig, saved_all, saved_sci = pickle.load(cf)
                if (
                    saved_sig == cache_sig
                    and isinstance(saved_all, BM25Okapi)
                    and isinstance(saved_sci, BM25Okapi)
                ):
                    loaded_pair = (saved_all, saved_sci)
            except Exception:
                loaded_pair = None

        if loaded_pair is not None:
            self.bm25, self.bm25_sci = loaded_pair
        else:
            corpus_tokens = [
                tokenize_clinical(f"{c['title']} {c['section']} {c['text']}")
                for c in self.chunks
            ]
            self.bm25 = BM25Okapi(corpus_tokens)
            sci_tokens = [corpus_tokens[i] for i in self.sci_indices]
            self.bm25_sci = BM25Okapi(sci_tokens)
            if cache_path is not None:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
                with cache_path.open("wb") as cf:
                    pickle.dump(
                        (cache_sig, self.bm25, self.bm25_sci),
                        cf,
                        protocol=pickle.HIGHEST_PROTOCOL,
                    )

    def search(
        self,
        query: str,
        k: int = 5,
        condition: str = "sci",
        *,
        quartiles: tuple[str, ...] = ("Q1", "Q2"),
        require_doi: bool = True,
        max_per_paper: int = 1,
        max_per_doi: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve top-k verified Q1/Q2 evidence chunks offline.

        Parameters
        ----------
        query : str
            Clinical or biomechanical search query.
        k : int
            Number of passages to return (default 5).
        condition : str
            'sci' (default, blocks Stroke-only papers), 'sci_strict', 'stroke', or 'all'.
        quartiles : tuple[str, ...]
            Allowed SCImago quartiles (default ('Q1', 'Q2')).
        require_doi : bool
            When True (default), only return chunks whose DOI is non-empty and
            verified inside exo_digital_twin.db.
        max_per_paper : int
            Maximum chunks returned from the same paper UID (default 1 = k distinct papers).
        """
        if not query or not query.strip() or k <= 0:
            return []

        q_tokens = list(dict.fromkeys(tokenize_clinical(query, expand_abbreviations=True)))
        if not q_tokens:
            return []

        allowed_q = {q.upper() for q in quartiles}
        cond_norm = (condition or "sci").strip().lower()

        scored_indices: list[tuple[float, int]] = []
        if cond_norm == "sci" and require_doi and allowed_q == {"Q1", "Q2"}:
            raw_scores = self.bm25_sci.get_scores(q_tokens)
            iter_pairs = ((raw_scores[pos], orig_idx) for pos, orig_idx in enumerate(self.sci_indices))
        else:
            raw_scores = self.bm25.get_scores(q_tokens)
            iter_pairs = enumerate(raw_scores)
            iter_pairs = ((base_score, idx) for idx, base_score in iter_pairs)

        for base_score, idx in iter_pairs:
            if base_score <= 0.0:
                continue
            chunk = self.chunks[idx]
            if chunk.get("journal_quartile") not in allowed_q:
                continue
            if int(chunk.get("year", 0)) < 2016:
                continue
            if require_doi and (not chunk.get("doi") or not chunk.get("doi_in_db", False)):
                continue

            ctags = chunk.get("condition_tags") or []
            if not _matches_condition(ctags, cond_norm):
                continue

            adj_score = float(base_score)
            # Prioritize explicit SCI clinical evidence over generic exo mechanics on SCI queries
            if cond_norm == "sci" and "sci" in ctags:
                adj_score *= 1.25
            if chunk.get("journal_quartile") == "Q1":
                adj_score *= 1.08
            adj_score *= EVIDENCE_BOOST.get(str(chunk.get("evidence_level", "")), 1.0)
            adj_score *= _section_relevance_multiplier(str(chunk.get("section", "")))

            scored_indices.append((adj_score, idx))

        scored_indices.sort(key=lambda pair: pair[0], reverse=True)

        results: list[dict[str, Any]] = []
        paper_counts: dict[str, int] = {}
        doi_counts: dict[str, int] = {}
        effective_max_per_doi = max_per_doi if max_per_doi is not None else max_per_paper

        for score, idx in scored_indices:
            chunk = self.chunks[idx]
            uid = chunk["uid"]
            doi = chunk.get("doi", "")
            norm_doi = doi.strip().lower()
            if max_per_paper > 0 and paper_counts.get(uid, 0) >= max_per_paper:
                continue
            if effective_max_per_doi > 0 and norm_doi and doi_counts.get(norm_doi, 0) >= effective_max_per_doi:
                continue
            paper_counts[uid] = paper_counts.get(uid, 0) + 1
            if norm_doi:
                doi_counts[norm_doi] = doi_counts.get(norm_doi, 0) + 1

            quartile = chunk.get("journal_quartile", "")
            year = chunk.get("year", "")
            passage_text = apply_scope_caveat(doi, chunk["text"])
            entry: dict[str, Any] = {
                "rank": len(results) + 1,
                "score": round(score, 4),
                "chunk_id": chunk["chunk_id"],
                "uid": uid,
                "doi": doi,
                "pmid": chunk.get("pmid", ""),
                "pmcid": chunk.get("pmcid", ""),
                "title": chunk["title"],
                "journal": chunk.get("journal", ""),
                "year": year,
                "journal_quartile": quartile,
                "evidence_level": chunk.get("evidence_level", ""),
                "section": chunk["section"],
                "source_type": chunk["source_type"],
                "condition_tags": chunk.get("condition_tags", []),
                "citation_label": f"[DOI: {doi} | {quartile} | {year}]",
                "provenance": "published_aggregate",
                "text": passage_text,
            }
            if norm_doi == HORNBY_2020_DOI:
                entry["scope_caveat"] = HORNBY_2020_SCOPE_CAVEAT
            results.append(entry)
            if len(results) >= k:
                break

        return results

    def expand_hit_context(
        self,
        hit: dict[str, Any],
        *,
        max_extra_chars: int = 900,
    ) -> dict[str, Any]:
        """
        For multi-chunk full-text papers, attach the immediate next sequential chunk (k+1)
        and/or the paper's limitations/conclusions chunk within `max_extra_chars` so
        qualifying sentences right after a positive result are preserved.
        """
        uid = hit.get("uid", "")
        cid = hit.get("chunk_id", "")
        uid_indices = self.uid_to_indices.get(uid) or []
        if len(uid_indices) <= 1 or cid not in self.chunk_id_to_index:
            return {**hit, "expanded": False, "expanded_chunk_ids": []}

        hit_idx = self.chunk_id_to_index[cid]
        try:
            pos = uid_indices.index(hit_idx)
        except ValueError:
            return {**hit, "expanded": False, "expanded_chunk_ids": []}

        companion_indices: list[tuple[str, int]] = []
        seen_idx = {hit_idx}

        # 1. Immediate next sequential full-text chunk (k + 1)
        if pos + 1 < len(uid_indices):
            nxt = uid_indices[pos + 1]
            if nxt not in seen_idx and self.chunks[nxt].get("source_type") == "fulltext_xml":
                companion_indices.append(("Next Section Context", nxt))
                seen_idx.add(nxt)

        # 2. Paper's limitations / conclusions chunk if distinct
        lim_idx: int | None = None
        for idx in uid_indices:
            if idx in seen_idx:
                continue
            sec_low = str(self.chunks[idx].get("section") or "").lower()
            if "limitation" in sec_low:
                lim_idx = idx
                break
        if lim_idx is None:
            for idx in uid_indices:
                if idx in seen_idx:
                    continue
                sec_low = str(self.chunks[idx].get("section") or "").lower()
                txt_low = str(self.chunks[idx].get("text") or "").lower()
                if "conclusion" in sec_low or "limitations" in txt_low:
                    lim_idx = idx
                    break
        if lim_idx is not None:
            companion_indices.append(("Paper Limitations/Conclusions", lim_idx))
            seen_idx.add(lim_idx)

        if not companion_indices:
            return {**hit, "expanded": False, "expanded_chunk_ids": []}

        extra_parts: list[str] = []
        expanded_cids: list[str] = []
        remaining = max_extra_chars
        for label, c_idx in companion_indices:
            if remaining < 80:
                break
            c_obj = self.chunks[c_idx]
            c_txt = " ".join(str(c_obj.get("text") or "").split())
            if not c_txt:
                continue
            if len(c_txt) > remaining:
                c_txt = c_txt[:remaining].rsplit(" ", 1)[0].strip()
            extra_parts.append(f"[{label} · {c_obj.get('section', '')}]: {c_txt}")
            expanded_cids.append(c_obj.get("chunk_id", ""))
            remaining -= len(c_txt) + len(label) + 12

        if not extra_parts:
            return {**hit, "expanded": False, "expanded_chunk_ids": []}

        base_text = hit.get("text", "")
        # Keep Hornby 2020 caveat cleanly at the end if applicable
        if HORNBY_2020_SCOPE_CAVEAT in base_text:
            base_text = base_text.replace(HORNBY_2020_SCOPE_CAVEAT, "").rstrip()
        combined = f"{base_text}\n" + "\n".join(extra_parts)
        combined = apply_scope_caveat(hit.get("doi", ""), combined)
        return {
            **hit,
            "text": combined,
            "expanded": True,
            "expanded_chunk_ids": expanded_cids,
        }

    def search_with_counter_evidence(
        self,
        query: str,
        k: int = 5,
        condition: str = "sci",
        *,
        counter_k: int = 2,
        expand_neighbors: bool = True,
        weak_score_threshold: float = 3.0,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """
        Python-controlled retrieval combining:
          1. Primary BM25 query
          2. Bounded corrective retry (at most 1 relaxed retry on empty/weak primary results)
          3. Fast secondary counter-evidence BM25 query (limitations/adverse events/null results)
          4. Optional neighbor & limitations chunk expansion for multi-chunk papers
        """
        t0 = time.perf_counter()
        q_tokens = list(dict.fromkeys(tokenize_clinical(query, expand_abbreviations=True)))
        primary_hits = self.search(query=query, k=k, condition=condition, **kwargs)
        retry_attempted = False
        evidence_sufficiency = "sufficient"

        def _is_weak(hits: list[dict[str, Any]]) -> bool:
            if not hits or hits[0]["score"] < weak_score_threshold:
                return True
            if len(q_tokens) >= 3:
                top_toks = set(
                    tokenize_clinical(
                        f"{hits[0].get('title', '')} {hits[0].get('section', '')} {hits[0].get('text', '')}",
                        expand_abbreviations=False,
                    )
                )
                overlap = sum(1 for t in q_tokens if t in top_toks)
                if overlap < 2:
                    return True
            return False

        if _is_weak(primary_hits):
            retry_attempted = True
            # At most 1 bounded relaxed retry: keep broad core tokens & relax strict condition
            raw_toks = [t for t in tokenize_clinical(query, expand_abbreviations=False) if len(t) >= 3 and t.isalpha()]
            relaxed_q = " ".join(raw_toks[:4]) if raw_toks else query
            relaxed_cond = "sci" if condition == "sci_strict" else condition
            retry_hits = self.search(query=relaxed_q, k=k, condition=relaxed_cond, **kwargs)
            if retry_hits and (not primary_hits or retry_hits[0]["score"] > primary_hits[0]["score"]):
                primary_hits = retry_hits
            if _is_weak(primary_hits):
                evidence_sufficiency = "insufficient"

        for h in primary_hits:
            h["retrieval_role"] = "primary"

        counter_hits: list[dict[str, Any]] = []
        if counter_k > 0 and primary_hits and evidence_sufficiency == "sufficient":
            seen_dois = {(h.get("doi") or "").strip().lower() for h in primary_hits if h.get("doi")}
            seen_cids = {h.get("chunk_id") for h in primary_hits}
            counter_query = (
                f"{query} limitations adverse events contraindications no significant difference"
            )
            candidates = self.search(
                query=counter_query,
                k=counter_k + len(primary_hits) + 2,
                condition=condition,
                **kwargs,
            )
            for cand in candidates:
                nd = (cand.get("doi") or "").strip().lower()
                if cand.get("chunk_id") in seen_cids or (nd and nd in seen_dois):
                    continue
                cand["retrieval_role"] = "counter_evidence"
                counter_hits.append(cand)
                seen_cids.add(cand.get("chunk_id"))
                if nd:
                    seen_dois.add(nd)
                if len(counter_hits) >= counter_k:
                    break

        combined = [*primary_hits, *counter_hits]
        if expand_neighbors:
            expanded_list: list[dict[str, Any]] = []
            for idx, item in enumerate(combined):
                # Expand top 3 primary hits and all counter-evidence hits
                if idx < 3 or item.get("retrieval_role") == "counter_evidence":
                    expanded_list.append(self.expand_hit_context(item))
                else:
                    expanded_list.append({**item, "expanded": False, "expanded_chunk_ids": []})
            combined = expanded_list

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return {
            "passages": combined,
            "primary_count": len(primary_hits),
            "counter_evidence_count": len(counter_hits),
            "retry_attempted": retry_attempted,
            "evidence_sufficiency": evidence_sufficiency,
            "latency_ms": round(elapsed_ms, 2),
        }


_DEFAULT_RETRIEVER: ClinicalBM25Retriever | None = None


def get_retriever(
    chunks_path: Path = DEFAULT_CHUNKS_PATH,
    cache_path: Path | None = DEFAULT_BM25_CACHE_PATH,
) -> ClinicalBM25Retriever:
    """Return singleton offline BM25 retriever instance."""
    global _DEFAULT_RETRIEVER
    if _DEFAULT_RETRIEVER is None or _DEFAULT_RETRIEVER.chunks_path != chunks_path:
        _DEFAULT_RETRIEVER = ClinicalBM25Retriever(chunks_path=chunks_path, cache_path=cache_path)
    return _DEFAULT_RETRIEVER


def search(
    query: str,
    k: int = 5,
    condition: str = "sci",
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """Module-level convenience wrapper for offline Q1/Q2 evidence search."""
    return get_retriever().search(query=query, k=k, condition=condition, **kwargs)


def search_with_counter_evidence(
    query: str,
    k: int = 5,
    condition: str = "sci",
    **kwargs: Any,
) -> dict[str, Any]:
    """Module-level wrapper for primary + counter-evidence + bounded retry + neighbor expansion."""
    return get_retriever().search_with_counter_evidence(query=query, k=k, condition=condition, **kwargs)


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "exoskeleton gait training walking speed incomplete spinal cord injury WISCI 10MWT"
    t0 = time.perf_counter()
    ret = get_retriever()
    t_load = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    hits = ret.search(q, k=5, condition="sci")
    t_query = (time.perf_counter() - t1) * 1000.0
    print(f"Query: {q!r} | Load: {t_load:.1f} ms | Search: {t_query:.1f} ms | Hits: {len(hits)}")
    for h in hits:
        print(
            f"  #{h['rank']} ({h['score']:.2f}) {h['citation_label']} [{h['source_type']} · {h['section']}]\n"
            f"     Title: {h['title']}\n"
            f"     Snippet: {h['text'][:200]}..."
        )
