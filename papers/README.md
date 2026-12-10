# Exoskeleton & Physiotherapy Research Paper Corpus (Q1 & Q2)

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
