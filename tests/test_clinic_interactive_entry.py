"""Tests for interactive clinician overlay store and Web Cockpit patient/assessment/screening endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.clinical.safety_rules import SCREENING_ITEMS
from src.ui.data_access import DEFAULT_DB_PATH
from src.web import clinic_store
from src.web.app import create_app


def test_interactive_clinic_patient_assessments_screening_and_n1_isolation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    tmp_store = tmp_path / "clinic_local_entries.json"
    monkeypatch.setattr(clinic_store, "DEFAULT_CLINIC_STORE_PATH", tmp_store)

    client = TestClient(create_app())

    # Capture EXOSTIM_S01 and EXOSTIM_S03 baselines before any clinic writes (N=1 isolation proof)
    s01_before = client.get("/api/patients/EXOSTIM_S01/overview").json()
    s03_before = client.get("/api/patients/EXOSTIM_S03/overview").json()

    # 1. POST /api/patients creates CLINIC_P001, appears in GET /api/patients, and starts SCREENING_INCOMPLETE (fail-closed)
    r_create = client.post(
        "/api/patients",
        json={
            "age": 43,
            "sex": "M",
            "injury_level": "T10",
            "ais_grade": "C",
            "days_post_injury": 75,
            "baseline_assessment": {
                "lems": 24.0,
                "walk_10m_speed_ms": 0.30,
                "walk_6m_dist_m": 95.0,
                "tug_sec": 35.0,
                "wisci_ii": 11,
                "scim_iii": 64,
                "mas_score": 1.5,
            },
        },
    )
    assert r_create.status_code == 200
    created = r_create.json()
    assert created["patient_id"] == "CLINIC_P001"
    assert created["is_clinic_patient"] is True
    assert created["is_safe_for_exoskeleton"] is False
    assert created["clearance"]["level"] == "screening_incomplete"
    assert any(a["id"] == "SCREENING_INCOMPLETE" for a in created["alerts"])

    pts = client.get("/api/patients").json()
    clinic_ids = {p["patient_id"] for p in pts["patients"] if p.get("is_clinic_patient")}
    assert "CLINIC_P001" in clinic_ids

    r_ov = client.get("/api/patients/CLINIC_P001/overview")
    assert r_ov.status_code == 200
    ov = r_ov.json()
    assert ov["clearance"]["level"] == "screening_incomplete"
    assert len(ov["assessments"]) == 1

    # Personalized forecast for CLINIC_P001 returns explicit unavailable contract
    r_pf = client.get("/api/patients/CLINIC_P001/personalized-forecast")
    assert r_pf.status_code == 200
    assert r_pf.json()["reason_code"] == "no_validated_measured_model"

    # Live stream remains strictly restricted to DEMO_LIVE_*
    assert client.get("/api/telemetry/live-stream?patient_id=CLINIC_P001&max_ticks=2&interval_ms=0").status_code == 400

    # 2. POST /api/patients/CLINIC_P001/assessments logs a 2nd visit and updates LEMS/10MWT + Stage 1 context
    r_add = client.post(
        "/api/patients/CLINIC_P001/assessments",
        json={
            "assessment_stage": "week_4",
            "lems": 30.0,
            "walk_10m_speed_ms": 0.44,
            "walk_6m_dist_m": 148.0,
            "tug_sec": 26.0,
            "wisci_ii": 14,
            "scim_iii": 72,
            "mas_score": 1.0,
        },
    )
    assert r_add.status_code == 200
    ov2 = r_add.json()
    assert len(ov2["assessments"]) == 2
    assert ov2["assessments"][-1]["lems"] == 30.0
    assert ov2["assessments"][-1]["walk_10m_speed_ms"] == 0.44
    assert ov2["a2_context"] and ov2["a2_context"].get("insights")

    # Mutating historical EXOSTIM_S01 / SIM_P016 assessments or screening must return HTTP 403
    assert client.post("/api/patients/EXOSTIM_S01/assessments", json={"lems": 40.0}).status_code == 403
    assert client.post("/api/patients/SIM_P016/assessments", json={"lems": 40.0}).status_code == 403
    assert client.post("/api/patients/EXOSTIM_S01/screening", json={"screening": {"fall_risk": True}}).status_code == 403

    # 3. POST /api/patients/CLINIC_P001/screening with all 10 items cleared flips to CLEAR FOR EXOSKELETON
    all_cleared = {item: True for item in SCREENING_ITEMS}
    r_clear = client.post("/api/patients/CLINIC_P001/screening", json={"screening": all_cleared})
    assert r_clear.status_code == 200
    sc_clear = r_clear.json()
    assert sc_clear["is_safe_for_exoskeleton"] is True
    assert sc_clear["clearance"]["level"] == "clear"
    assert sc_clear["clearance"]["label"] == "CLEAR FOR EXOSKELETON"
    assert len(sc_clear["plan_gate"]["allowed_plans"]) >= 3

    # Setting 1 contraindication (cardiovascular_dvt = False) flips back to CLINICAL HOLD
    r_hold = client.post(
        "/api/patients/CLINIC_P001/screening",
        json={"screening": {**all_cleared, "cardiovascular_dvt": False}},
    )
    assert r_hold.status_code == 200
    sc_hold = r_hold.json()
    assert sc_hold["is_safe_for_exoskeleton"] is False
    assert sc_hold["clearance"]["level"] == "hold"
    assert any(a["blocks_exoskeleton"] for a in sc_hold["alerts"])
    assert all(not p["uses_exoskeleton"] for p in sc_hold["plan_gate"]["allowed_plans"])

    # 4. N=1 isolation: EXOSTIM_S01 and EXOSTIM_S03 are completely unchanged
    assert client.get("/api/patients/EXOSTIM_S01/overview").json() == s01_before
    assert client.get("/api/patients/EXOSTIM_S03/overview").json() == s03_before
