"""
M6-5 · Automated N=1 Patient Isolation Proof Test.

Copies `data/exo_digital_twin.db` into `tmp_path`, mutates Patient A (`EXOSTIM_S01`
and `SIM_P016` assessments & sessions) inside the temporary copy, and asserts that
Patient B (`EXOSTIM_S03`) produces byte-for-byte identical:
  1. Web Cockpit `/api/patients/EXOSTIM_S03/overview`
  2. Deterministic `/api/patients/EXOSTIM_S03/personalized-forecast`
  3. AI 4 safety alerts & diagnosis findings
  4. AI 5 RAG prompt payload
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.clinical.diagnosis_support import diagnose_patient_from_db
from src.rag.copilot import (
    _build_auto_rag_query,
    _build_prompt_payload,
    load_single_patient_chart,
)
from src.rag.retriever import search_with_counter_evidence
from src.ui.data_access import DEFAULT_DB_PATH
from src.web.app import create_app


def _snapshot_patient_b(db_path: Path, patient_b: str = "EXOSTIM_S03") -> dict:
    client = TestClient(create_app(db_path=db_path))
    ov = client.get(f"/api/patients/{patient_b}/overview")
    assert ov.status_code == 200
    pf = client.get(f"/api/patients/{patient_b}/personalized-forecast")
    assert pf.status_code == 200

    chart = load_single_patient_chart(patient_b, db_path=db_path)
    diag = diagnose_patient_from_db(patient_b, db_path=db_path, k_papers=2)
    q = _build_auto_rag_query(chart, diag, {}, {})
    ret = search_with_counter_evidence(q, k=5, condition="sci", counter_k=2, expand_neighbors=True)
    prompt = _build_prompt_payload(
        patient_chart=chart,
        clinical_report=diag,
        passages=ret["passages"],
        forecast_map={},
        ranked_plans=None,
        hardware_map={},
        evidence_sufficiency=ret["evidence_sufficiency"],
    )
    return {
        "overview": ov.json(),
        "personalized_forecast": pf.json(),
        "safety_alerts": diag["safety_alerts"],
        "rag_prompt": prompt,
    }


def test_mutating_patient_a_has_zero_effect_on_patient_b(tmp_path: Path) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    tmp_db = tmp_path / "n1_isolation_copy.db"
    shutil.copyfile(DEFAULT_DB_PATH, tmp_db)

    before = _snapshot_patient_b(tmp_db, "EXOSTIM_S03")

    # Mutate EXOSTIM_S01 and SIM_P016 aggressively inside the temporary DB copy only
    con = sqlite3.connect(tmp_db)
    try:
        cur = con.cursor()
        cur.execute(
            """
            UPDATE clinical_assessments
            SET lems = 50.0, mas_score = 4.0, walk_10m_speed_ms = 1.95,
                walk_6m_dist_m = 650.0, tug_sec = 5.0, wisci_ii = 20, scim_iii = 100
            WHERE patient_id IN ('EXOSTIM_S01', 'SIM_P016')
            """
        )
        assert cur.rowcount > 0
        cur.execute(
            """
            UPDATE rehabilitation_sessions
            SET mean_speed_ms = 2.25, duration_min = 120, exo_assist_pct = 95.0,
                step_count = 99999, clinician_notes = 'N1_ISOLATION_MUTATION_SENTINEL'
            WHERE patient_id IN ('EXOSTIM_S01', 'SIM_P016')
            """
        )
        assert cur.rowcount > 0
        con.commit()
    finally:
        con.close()

    after = _snapshot_patient_b(tmp_db, "EXOSTIM_S03")

    assert after["overview"] == before["overview"]
    assert after["personalized_forecast"] == before["personalized_forecast"]
    assert after["safety_alerts"] == before["safety_alerts"]
    assert after["rag_prompt"] == before["rag_prompt"]
    assert "N1_ISOLATION_MUTATION_SENTINEL" not in after["rag_prompt"]
