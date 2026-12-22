"""
Comprehensive Adversarial & Edge-Case Stress-Test Suite (M1-1 through M1-4).

Designed to catch bugs early across:
  1. Multi-DOI brackets & dot-typo hallucinations in the citation firewall
  2. All 5 absolute contraindications + hardware thermal/current faults simultaneously
  3. Compound spinal levels ('C5/C6', 'T4-T6', 'D5', 'T6 incomplete', 'D10', 'L1')
  4. Full 42-patient SCI database sweep (27 real EXOSTIM + 15 synthetic SIM_P016..030)
  5. Strict temporal isolation (baseline vs interim vs followup — zero future leakage)
  6. Cache key isolation across two different gait sessions for the same patient
  7. Missing / malformed / extreme sensor values resilience (no ZeroDivision/TypeError)
  8. SQL injection & wildcard patient_id attack defense
  9. Mocked LLM failure modes (wrong patient_id, empty response, HTTP 500, fake DOIs)
 10. Deterministic clinical scale direction classification (MAS/TUG vs LEMS/10MWT/6MWT)
 11. BM25 retrieval adversarial queries (empty, stopwords, gibberish, stroke-only leak check)
"""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pytest
import requests

from src.clinical.diagnosis_support import analyze_clinical_patterns, diagnose_patient_from_db
from src.clinical.safety_rules import check_patient, filter_safe_plans, is_lesion_at_or_above_t6
from src.rag.chunk_papers import DEFAULT_DB_PATH
from src.rag.copilot import (
    _classify_change,
    generate_clinical_report,
    load_single_patient_chart,
    sanitize_and_verify_citations,
)
from src.rag.retriever import search as rag_search


def _db_verified_dois() -> set[str]:
    con = sqlite3.connect(DEFAULT_DB_PATH)
    dois = {
        str(r[0]).strip().lower()
        for r in con.execute("SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''")
    }
    con.close()
    return dois


# ---------------------------------------------------------------------------
# 1. Multi-DOI & Malformed-DOI Bracket Firewall
# ---------------------------------------------------------------------------
def test_citation_firewall_handles_multi_doi_brackets_and_dot_typos() -> None:
    allowed = [
        {"doi": "10.5535/arm.2017.41.1.34"},
        {"doi": "10.1186/s12984-025-01545-8"},
    ]
    # Exact real-world typo seen in Session B: '10.5535.arm' instead of '10.5535/arm' inside a multi-DOI bracket
    raw = (
        "Motor recovery improved [DOI: 10.5535.arm.2017.41.1.34, DOI: 10.1186/s12984-025-01545-8] "
        "and another fake multi-bracket [DOI: 10.9999/fake1, DOI: 10.8888/fake2]."
    )
    cleaned, verified, stripped = sanitize_and_verify_citations(raw, allowed)

    assert "[DOI: 10.1186/s12984-025-01545-8]" in cleaned
    assert "10.5535.arm.2017.41.1.34" not in cleaned
    assert "10.9999/fake1" not in cleaned
    assert "10.8888/fake2" not in cleaned
    assert verified == ["10.1186/s12984-025-01545-8"]
    assert "10.5535.arm.2017.41.1.34" in stripped
    assert "10.9999/fake1" in stripped


# ---------------------------------------------------------------------------
# 2. Compound & Boundary Spinal Cord Injury Levels
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("level", "expected"),
    [
        ("C1", True),
        ("C4", True),
        ("C8", True),
        ("C5/C6", True),
        ("T1", True),
        ("T4-T6", True),
        ("T6", True),
        ("D5", True),
        ("D6", True),
        ("T5 incomplete", True),
        ("T7", False),
        ("D7", False),
        ("D10", False),
        ("T12", False),
        ("L1", False),
        ("L4-L5", False),
        ("S1", False),
        ("", False),
        (None, False),
        ("unknown", False),
    ],
)
def test_compound_and_boundary_sci_levels(level: str | None, expected: bool) -> None:
    assert is_lesion_at_or_above_t6(level) is expected


# ---------------------------------------------------------------------------
# 3. Simultaneous All-5 Contraindications + Hardware Fault Lockdown
# ---------------------------------------------------------------------------
def test_all_five_contraindications_plus_hw_fault_blocks_every_exo_plan() -> None:
    profile = {
        "patient_id": "STRESS_BLOCK_ALL",
        "condition": "sci",
        "injury_level": "C5/C6",
        "severe_osteoporosis": True,
        "acute_dvt": True,
        "unhealed_pressure_injury": True,
        "fixed_joint_contracture": True,
        "sbp_rise_mmhg": 35.0,
    }
    telemetry = {"motor_temp_c": 74.5, "motor_current_a": 16.2, "error_code": "ERR_MOTOR_STALL"}
    alerts = check_patient(profile, telemetry=telemetry)
    ids = {a["id"] for a in alerts}
    assert {"CONTRA_01", "CONTRA_02", "CONTRA_03", "CONTRA_04", "CONTRA_05", "FLAG_ACTUATOR_THERMAL_CURRENT"}.issubset(ids)

    plans = [
        {"plan_id": "EXO_STD", "uses_exoskeleton": True},
        {"plan_id": "EXO_TSCS", "uses_exoskeleton": True},
        {"plan_id": "SEATED_STRETCH", "uses_exoskeleton": False},
    ]
    filtered = filter_safe_plans(plans, alerts)
    assert [p["plan_id"] for p in filtered["allowed_plans"]] == ["SEATED_STRETCH"]
    assert len(filtered["blocked_plans"]) == 2
    assert all(len(p["blocked_by"]) >= 6 for p in filtered["blocked_plans"])


# ---------------------------------------------------------------------------
# 4. Full 42-Patient Active SCI Database Sweep (27 EXOSTIM + 15 Synthetic)
# ---------------------------------------------------------------------------
def test_full_42_sci_patient_sweep_zero_crashes_and_100pct_verified_dois(tmp_path: Path) -> None:
    db_dois = _db_verified_dois()
    con = sqlite3.connect(DEFAULT_DB_PATH)
    sci_ids = [r[0] for r in con.execute("SELECT patient_id FROM v_sci_patients ORDER BY patient_id").fetchall()]
    con.close()

    assert len(sci_ids) == 42, f"Expected 42 active SCI patients, found {len(sci_ids)}"

    for pid in sci_ids:
        rep = generate_clinical_report(
            pid,
            ollama_url="http://127.0.0.1:19999/api/generate",
            timeout_sec=0.2,
            use_cache=False,
            cache_path=tmp_path / f"{pid}.json",
        )
        assert rep["patient_id"] == pid
        assert rep["condition"] == "sci"
        assert rep["decision_support_only"] is True
        assert rep["requires_clinician_signoff"] is True
        assert pid in rep["report_markdown"]
        assert len(rep["cited_dois"]) >= 1
        for doi in rep["cited_dois"]:
            assert doi.lower() in db_dois, f"Unverified DOI {doi} returned for {pid}"


# ---------------------------------------------------------------------------
# 5. Temporal Isolation Proof (No Future-Visit Leakage)
# ---------------------------------------------------------------------------
def test_temporal_isolation_baseline_interim_followup_no_future_leakage() -> None:
    c_base = load_single_patient_chart("EXOSTIM_S15", up_to_stage="baseline")
    c_int = load_single_patient_chart("EXOSTIM_S15", up_to_stage="interim")
    c_fu = load_single_patient_chart("EXOSTIM_S15", up_to_stage="followup")

    assert c_base["assessments_count"] == 1
    assert c_int["assessments_count"] == 2
    assert c_fu["assessments_count"] == 3
    assert c_base["sessions_count"] == 1
    assert c_int["latest_session"]["session_number"] == 2
    simulated = load_single_patient_chart("SIM_P016", up_to_stage="interim")
    assert simulated["assessments_count"] == 2
    assert simulated["latest_session"]["session_number"] == 8

    # At interim, MAS worsened (2.5 -> 3.0); at followup, MAS improved (2.5 -> 1.0)
    assert c_int["observed_deltas"]["mas_score"]["latest"] == 3.0
    assert c_int["observed_deltas"]["mas_score"]["clinical_direction"] == "WORSENED"
    assert c_fu["observed_deltas"]["mas_score"]["latest"] == 1.0
    assert c_fu["observed_deltas"]["mas_score"]["clinical_direction"] == "IMPROVED"
    assert c_fu["observed_deltas"]["lems"]["clinical_direction"] == "IMPROVED"


# ---------------------------------------------------------------------------
# 6. Cache Key Isolation Across Two Different Gait Sessions (Same Patient)
# ---------------------------------------------------------------------------
def test_same_patient_different_gait_sessions_never_collide_in_cache(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_file = tmp_path / "session_cache.json"
    call_counter = {"n": 0}

    class FakeResp:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            call_counter["n"] += 1
            return {
                "response": (
                    f"### 1. Patient Profile & Observed Progress\nPatient EXOSTIM_S15 run #{call_counter['n']}.\n"
                    "### 2. Safety & Contraindication Status\nChecked.\n"
                    "### 3. Clinical Analysis & Evidence Synthesis\nAnalysis.\n"
                    "### 4. Recommended Safe Therapy Focus & Next-Session Monitoring\nMonitor."
                )
            }

    monkeypatch.setattr(requests, "post", lambda *a, **kw: FakeResp())

    r1 = generate_clinical_report(
        "EXOSTIM_S15",
        assessment_stage="interim",
        gait_metrics={"symmetry_index": 24.0, "knee_rom_l_deg": 30.0},
        use_cache=True,
        cache_path=cache_file,
    )
    r2 = generate_clinical_report(
        "EXOSTIM_S15",
        assessment_stage="interim",
        gait_metrics={"symmetry_index": 5.0, "knee_rom_l_deg": 52.0},
        use_cache=True,
        cache_path=cache_file,
    )
    assert r1["cache_key"] != r2["cache_key"]
    assert call_counter["n"] == 2
    assert r1["report_markdown"] != r2["report_markdown"]


# ---------------------------------------------------------------------------
# 7. Garbage / Missing / Extreme Sensor Values Resilience
# ---------------------------------------------------------------------------
def test_malformed_and_extreme_sensor_values_never_crash() -> None:
    weird_profile = {"patient_id": "WEIRD_01", "condition": "sci", "injury_level": None}
    weird_assess = {"mas_score": "N/A", "rpe": ""}
    weird_gait = {
        "symmetry_index": "bad_float",
        "knee_rom_l_deg": None,
        "knee_rom_r_deg": "",
        "hip_rom_deg": -5.0,
        "cadence_steps_min": 0.0,
        "fatigue_drop_pct": 999.0,
    }
    res = analyze_clinical_patterns(weird_profile, assessment=weird_assess, gait_metrics=weird_gait, k_papers=2)
    assert res["decision_support_only"] is True
    assert "PATTERN_NEUROMUSCULAR_FATIGUE_DECAY" in {f["pattern_id"] for f in res["findings"]}


# ---------------------------------------------------------------------------
# 8. SQL Injection & Wildcard Patient-ID Attack Defense
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad_id",
    [
        "",
        "   ",
        "*",
        "%",
        "EXOSTIM_%",
        "EXOSTIM_*",
        "EXOSTIM_S01' OR '1'='1",
        "EXOSTIM_S01; DROP TABLE patient_profiles;--",
    ],
)
def test_sql_injection_and_wildcard_ids_rejected(bad_id: str) -> None:
    with pytest.raises((ValueError, KeyError)):
        load_single_patient_chart(bad_id)
    with pytest.raises((ValueError, KeyError)):
        diagnose_patient_from_db(bad_id)

    # Confirm database integrity remains untouched
    con = sqlite3.connect(DEFAULT_DB_PATH)
    cnt = con.execute("SELECT COUNT(*) FROM patient_profiles").fetchone()[0]
    con.close()
    assert cnt >= 87


# ---------------------------------------------------------------------------
# 9. LLM Failure Modes (Wrong Patient ID, Empty Body, HTTP 500)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("failure_mode", ["wrong_patient_id", "empty_body", "http_500"])
def test_llm_failure_modes_trigger_safe_deterministic_fallback(
    failure_mode: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class BadResp:
        def raise_for_status(self) -> None:
            if failure_mode == "http_500":
                raise requests.HTTPError("500 Internal Server Error")

        def json(self) -> dict[str, Any]:
            if failure_mode == "empty_body":
                return {"response": "   "}
            return {"response": "# Report for Patient 123456789\nHallucinated patient!"}

    monkeypatch.setattr(requests, "post", lambda *a, **kw: BadResp())

    rep = generate_clinical_report(
        "EXOSTIM_S01",
        use_cache=False,
        cache_path=tmp_path / f"{failure_mode}.json",
    )
    assert rep["generation_mode"] == "extractive_fallback"
    assert "EXOSTIM_S01" in rep["report_markdown"]
    assert "123456789" not in rep["report_markdown"]
    assert rep["ollama_fallback_reason"] is not None


# ---------------------------------------------------------------------------
# 10. Deterministic Metric Direction Classification
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("metric", "delta", "expected"),
    [
        ("lems", 10.0, "IMPROVED"),
        ("lems", -2.0, "WORSENED"),
        ("lems", 0.0, "UNCHANGED"),
        ("walk_10m_speed_ms", 0.25, "IMPROVED"),
        ("walk_6m_dist_m", 118.0, "IMPROVED"),
        ("wisci_ii", 4.0, "IMPROVED"),
        ("scim_iii", -1.0, "WORSENED"),
        ("mas_score", -1.5, "IMPROVED"),   # Lower spasticity = improved
        ("mas_score", 0.5, "WORSENED"),    # Higher spasticity = worsened
        ("tug_sec", -122.4, "IMPROVED"),   # Faster TUG = improved
        ("tug_sec", 15.0, "WORSENED"),     # Slower TUG = worsened
    ],
)
def test_clinical_scale_direction_classification(metric: str, delta: float, expected: str) -> None:
    assert _classify_change(metric, delta) == expected


# ---------------------------------------------------------------------------
# 11. Adversarial BM25 Retrieval Queries
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("edge_query", ["", "   ", "??!@#$", "the and of in with", "zzzzzqqqqqxxxx"])
def test_bm25_adversarial_queries_return_clean_empty_list(edge_query: str) -> None:
    assert rag_search(edge_query, k=5, condition="sci") == []


def test_bm25_zero_k_returns_empty() -> None:
    assert rag_search("spinal cord injury exoskeleton", k=0, condition="sci") == []


def test_clinical_mapper_rejects_a_different_patients_gait():
    with pytest.raises(ValueError, match="Mixed patient inputs"):
        analyze_clinical_patterns({"patient_id": "EXOSTIM_S01"}, gait_metrics={"patient_id": "SIM_P001"})
