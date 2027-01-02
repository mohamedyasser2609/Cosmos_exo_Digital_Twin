"""
Offline RAG v3 Benchmark Script (read-only, zero external network calls).

Evaluates 12 representative SCI / crutch-exoskeleton clinical queries and reports:
  - Hit rate / Recall@5 proxy (queries returning >= 1 verified Q1/Q2 passage)
  - Median & p95 total retrieval latency (ms)
  - % of payloads containing limitations or counter-evidence
  - Hornby 2020 scope caveat compliance (100% when 10.1097/npt.0000000000000303 appears)
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.rag.copilot import _build_prompt_payload
from src.rag.retriever import (
    HORNBY_2020_DOI,
    HORNBY_2020_SCOPE_CAVEAT,
    get_retriever,
    search_with_counter_evidence,
)

BENCHMARK_QUERIES: list[tuple[str, str]] = [
    ("overground_exo_speed", "overground powered exoskeleton gait training walking speed 10MWT incomplete SCI"),
    ("crutch_upper_limb", "crutch forearm weight bearing shoulder pain overground exoskeleton SCI"),
    ("bmd_fracture", "bmd osteoporosis bone mineral density fracture risk exoskeleton SCI"),
    ("dvt_screening", "dvt deep vein thrombosis venous thromboembolism screening spinal cord injury"),
    ("pressure_skin", "pressure injury skin integrity cuff ulcer adverse events exoskeleton SCI"),
    ("autonomic_ad_oh", "ad oh autonomic dysreflexia orthostatic hypotension standing T6 SCI"),
    ("spasticity_mas", "mas spasticity Modified Ashworth Scale robotic gait training SCI"),
    ("gait_asymmetry", "asymmetry bilateral stance step length symmetry exoskeleton gait SCI"),
    ("fatigue_endurance", "fatigue cadence decline 6MWT walking endurance rest intervals SCI"),
    ("mcid_outcomes", "mcid mdc minimal clinically important difference 10MWT 6MWT LEMS WISCI-II SCI"),
    ("tscs_lokomat", "tscs transcutaneous spinal cord stimulation robotic gait Lokomat SCI"),
    ("hornby_guideline", "Hornby clinical practice guideline locomotor function robotic assisted training chronic SCI"),
]


def main() -> None:
    # Warm up singleton BM25 index once
    get_retriever()

    latencies: list[float] = []
    hits_with_results = 0
    payloads_with_counter_or_limits = 0
    hornby_appearances = 0
    hornby_compliant = 0

    for label, query in BENCHMARK_QUERIES:
        t0 = time.perf_counter()
        res = search_with_counter_evidence(
            query,
            k=5,
            condition="sci",
            counter_k=2,
            expand_neighbors=True,
        )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(elapsed_ms)

        passages = res["passages"]
        if res["primary_count"] > 0:
            hits_with_results += 1

        prompt = _build_prompt_payload(
            patient_chart=None,
            clinical_report=None,
            passages=passages,
            forecast_map={},
            ranked_plans=None,
            hardware_map={},
            evidence_sufficiency=res["evidence_sufficiency"],
        )

        has_counter = res["counter_evidence_count"] > 0
        has_lim = "limitation" in prompt.lower() or "counter_evidence" in prompt.lower()
        if has_counter or has_lim:
            payloads_with_counter_or_limits += 1

        if any((p.get("doi") or "").strip().lower() == HORNBY_2020_DOI for p in passages):
            hornby_appearances += 1
            if HORNBY_2020_SCOPE_CAVEAT in prompt:
                hornby_compliant += 1

        print(
            f"  [{label:20s}] primary={res['primary_count']} counter={res['counter_evidence_count']} "
            f"suff={res['evidence_sufficiency']:10s} latency={elapsed_ms:5.1f} ms"
        )

    n = len(BENCHMARK_QUERIES)
    sorted_lat = sorted(latencies)
    median_ms = statistics.median(sorted_lat)
    p95_idx = min(n - 1, int(round(0.95 * (n - 1))))
    p95_ms = sorted_lat[p95_idx]

    print("\n=== Offline RAG v3 Benchmark Summary ===")
    print(f"Queries evaluated:                 {n}")
    print(f"Hit rate / Recall@5 (>=1 hit):     {hits_with_results}/{n} ({100.0 * hits_with_results / n:.1f}%)")
    print(f"Median latency:                    {median_ms:.2f} ms")
    print(f"P95 latency:                       {p95_ms:.2f} ms")
    print(
        f"Payloads w/ limits/counter-ev:     {payloads_with_counter_or_limits}/{n} "
        f"({100.0 * payloads_with_counter_or_limits / n:.1f}%)"
    )
    if hornby_appearances:
        print(
            f"Hornby 2020 caveat compliance:     {hornby_compliant}/{hornby_appearances} "
            f"({100.0 * hornby_compliant / hornby_appearances:.1f}%)"
        )
    else:
        print("Hornby 2020 caveat compliance:     N/A (not retrieved in top passages)")


if __name__ == "__main__":
    main()
