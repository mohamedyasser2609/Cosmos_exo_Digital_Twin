"""
M1-3 · Unit & Integration Tests for Clinical Gait Anomaly & Diagnosis-Support Mapper.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

import pytest

from src.clinical.diagnosis_support import (
    DEFAULT_DB_PATH,
    analyze_clinical_patterns,
    diagnose_patient_from_db,
)


def _db_verified_dois() -> set[str]:
    con = sqlite3.connect(DEFAULT_DB_PATH)
    dois = {
        str(r[0]).strip().lower()
        for r in con.execute("SELECT doi FROM research_documents WHERE doi IS NOT NULL AND doi != ''")
    }
    con.close()
    return dois


from src.clinical.safety_rules import SCREENING_ITEMS


def test_normal_symmetric_lower_thoracic_sci_triggers_zero_anomalies() -> None:
    """Normal symmetric session below T6 with cleared screening should produce zero clinical anomaly patterns."""
    profile = {
        "patient_id": "TEST_SCI_OK",
        "condition": "sci",
        "injury_level": "T10",
        "ais_grade": "D",
        "screening": {item: "cleared" for item in SCREENING_ITEMS},
    }
    assessment = {"mas_score": 1.0, "lems": 38}
    gait = {
        "symmetry_index": 7.5,
        "knee_rom_l_deg": 52.0,
        "knee_rom_r_deg": 54.0,
        "hip_rom_l_deg": 33.0,
        "hip_rom_r_deg": 34.0,
        "stance_pct_l": 62.0,
        "stance_pct_r": 63.0,
        "cadence_steps_min": 64.0,
        "fatigue_drop_pct": 6.0,
    }
    res = analyze_clinical_patterns(profile, assessment=assessment, gait_metrics=gait, k_papers=2)
    assert res["is_safe_for_exoskeleton"] is True
    assert res["findings_count"] == 0
    assert res["decision_support_only"] is True
    assert res["requires_clinician_signoff"] is True


def test_asymmetry_and_reduced_rom_return_db_verified_q1_q2_citations() -> None:
    """Asymmetric gait + low knee/hip ROM must return cited SCI Q1/Q2 papers verified in DB."""
    db_dois = _db_verified_dois()
    profile = {"patient_id": "TEST_SCI_GAIT", "condition": "sci", "injury_level": "T11", "ais_grade": "C"}
    gait = {
        "symmetry_index": 23.4,
        "stance_pct_l": 56.0,
        "stance_pct_r": 65.0,
        "knee_rom_l_deg": 31.0,
        "knee_rom_r_deg": 48.0,
        "hip_rom_deg": 19.5,
    }

    res = analyze_clinical_patterns(profile, gait_metrics=gait, k_papers=3)
    pattern_ids = {f["pattern_id"] for f in res["findings"]}
    assert "PATTERN_GAIT_ASYMMETRY" in pattern_ids
    assert "PATTERN_REDUCED_KNEE_ROM_CLEARANCE" in pattern_ids
    assert "PATTERN_REDUCED_HIP_ROM_PROPULSION" in pattern_ids

    for finding in res["findings"]:
        assert finding["decision_support_only"] is True
        assert finding["requires_clinician_signoff"] is True
        assert len(finding["supporting_evidence"]) >= 2
        for ev in finding["supporting_evidence"]:
            assert ev["doi"].lower() in db_dois
            assert ev["journal_quartile"] in ("Q1", "Q2")
            assert int(ev["year"]) >= 2016


def test_fatigue_and_guarded_stance_patterns_detected() -> None:
    """Late-session fatigue drop (>15%) and prolonged stance (>68%) must trigger specific findings."""
    profile = {"patient_id": "TEST_SCI_FATIGUE", "condition": "sci", "injury_level": "L1", "ais_grade": "D"}
    gait = {"fatigue_drop_pct": 21.0, "stance_pct_l": 72.5, "cadence_steps_min": 38.0}
    res = analyze_clinical_patterns(profile, gait_metrics=gait, k_papers=2)
    pattern_ids = {f["pattern_id"] for f in res["findings"]}
    assert "PATTERN_NEUROMUSCULAR_FATIGUE_DECAY" in pattern_ids
    assert "PATTERN_GUARDED_STANCE_LOW_CADENCE" in pattern_ids


def test_schema_agnostic_accepts_pydantic_style_and_dataclass_objects() -> None:
    """Verify seamless zero-rework compatibility with M6-1 Pydantic (.model_dump) and dataclasses."""

    class MockPydanticProfile:
        def model_dump(self) -> dict:
            return {"patient_id": "MOCK_M6_1", "condition": "sci", "injury_level": "C6", "ais_grade": "C"}

    @dataclass
    class MockGaitSummary:
        symmetry_index_pct: float = 19.2
        knee_rom_deg: float = 34.0

    res = analyze_clinical_patterns(
        MockPydanticProfile(),
        gait_metrics=MockGaitSummary(),
        k_papers=2,
    )
    pattern_ids = {f["pattern_id"] for f in res["findings"]}
    assert "PATTERN_GAIT_ASYMMETRY" in pattern_ids
    assert "PATTERN_REDUCED_KNEE_ROM_CLEARANCE" in pattern_ids
    assert "PATTERN_HIGH_SCI_AUTONOMIC_VIGILANCE" in pattern_ids


def test_real_exostim_db_diagnosis_and_single_patient_guard() -> None:
    """Real SCI subject EXOSTIM_S15 (C4, AIS C, interim MAS=3.0) triggers spasticity + T6 autonomic vigilance."""
    db_dois = _db_verified_dois()
    res = diagnose_patient_from_db("EXOSTIM_S15", assessment_stage="interim", k_papers=2)

    assert res["patient_id"] == "EXOSTIM_S15"
    assert res["condition"] == "sci"
    pattern_ids = {f["pattern_id"] for f in res["findings"]}
    assert "PATTERN_SPASTICITY_TONE_INTERFERENCE" in pattern_ids
    assert "PATTERN_HIGH_SCI_AUTONOMIC_VIGILANCE" in pattern_ids
    assert any(a["id"] == "FLAG_SPASTICITY" for a in res["safety_alerts"])
    assert len(res["cited_dois"]) >= 2
    for doi in res["cited_dois"]:
        assert doi.lower() in db_dois

    with pytest.raises(ValueError):
        diagnose_patient_from_db("")
    with pytest.raises(ValueError):
        diagnose_patient_from_db("EXOSTIM_%")
