"""
Option B · Tests for Custom FastAPI + Offline Clinical Web Cockpit (src/web/).
"""

from __future__ import annotations

import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.ui.data_access import DEFAULT_DB_PATH
from src.web.app import STATIC_DIR, create_app


def test_static_frontend_has_zero_external_cdn_links() -> None:
    """Every custom UI asset must be 100% offline with zero http:// or https:// calls."""
    for fname in ("index.html", "app.css", "app.js"):
        txt = (STATIC_DIR / fname).read_text(encoding="utf-8")
        assert "http://" not in txt, f"External HTTP link found in {fname}"
        assert "https://" not in txt, f"External HTTPS link found in {fname}"


def test_web_app_serves_html_without_3d_viewer() -> None:
    client = TestClient(create_app())
    r_idx = client.get("/")
    assert r_idx.status_code == 200
    assert "StrideTwin" in r_idx.text
    assert "Cosmos Bionics" not in r_idx.text
    assert "three.min.js" not in r_idx.text
    assert "THREE" not in (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    r_css = client.get("/static/app.css")
    assert r_css.status_code == 200
    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    r_vendor = client.get("/vendor/three.min.js")
    assert r_vendor.status_code == 404

    # Physiotherapist-first single overview + progressive detail drawer (no old 3-tab engineering nav)
    assert 'data-theme="dusk"' in r_idx.text
    assert 'id="detail-drawer"' in r_idx.text
    assert 'id="overview-ring-gauges"' in r_idx.text
    assert "backdrop-filter" in r_css.text
    assert "buildSmoothBezier" in r_js.text
    assert "renderStructuredAi5Brief" in r_js.text
    assert "127.0.0.1:8765" not in r_idx.text
    assert "Hardware &amp; 50 Hz Telemetry" not in r_idx.text


def test_patients_and_strict_single_patient_isolation() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())
    assert client.get("/api/health").json()["zero_cross_patient_learning"] is True

    pts = client.get("/api/patients").json()
    assert pts["count"] == 42
    ids = {p["patient_id"] for p in pts["patients"]}
    assert {"EXOSTIM_S01", "EXOSTIM_S03", "EXOSTIM_S04", "SIM_P016"}.issubset(ids)

    # Showcase patients load cleanly
    for pid in ("EXOSTIM_S01", "EXOSTIM_S03", "EXOSTIM_S04", "SIM_P016"):
        ov = client.get(f"/api/patients/{pid}/overview")
        assert ov.status_code == 200
        body = ov.json()
        assert body["patient_id"] == pid
        assert body["requires_clinician_signoff"] is True

    # Reject Stroke Phase-2 ID & wildcard injection attempts
    for bad in ("SIM_P001", "EXOSTIM_*", "EXOSTIM_%", "bad' OR '1'='1"):
        r = client.get(f"/api/patients/{bad}/overview")
        assert r.status_code == 400


def test_telemetry_replay_and_hardware_endpoints() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())

    r_norm = client.get("/api/telemetry/replay/normal")
    assert r_norm.status_code == 200
    d_norm = r_norm.json()
    assert d_norm["sampling_hz"] == 50.0
    assert len(d_norm["frames"]) > 0
    assert "hip_l" in d_norm["joint_health"]

    r_therm = client.get("/api/telemetry/replay/thermal")
    assert r_therm.status_code == 200
    d_therm = r_therm.json()
    assert any(f["alert_level"] == "critical" for f in d_therm["frames"])

    r_hw = client.get("/api/hardware/overview")
    assert r_hw.status_code == 200
    hw = r_hw.json()
    assert hw["limits"]["hardware_limits"]["motor_temp_max_c"] == 65.0
    assert hw["cwru_metrics"]

    # Reject live-stream requests targeting real patient IDs (EXOSTIM_*, SIM_P016)
    for blocked_pid in ("EXOSTIM_S01", "SIM_P016"):
        r_blocked = client.get(f"/api/telemetry/live-stream?patient_id={blocked_pid}&max_ticks=2&interval_ms=0")
        assert r_blocked.status_code == 400
        assert "DEMO_" in r_blocked.json()["detail"]

    # Verify live SSE stream runs AI 1 + AI 3 + AI 4 on DEMO_LIVE_SIM with stable phase
    r_live = client.get("/api/telemetry/live-stream?patient_id=DEMO_LIVE_SIM&max_ticks=2&interval_ms=0")
    assert r_live.status_code == 200
    assert "text/event-stream" in r_live.headers["content-type"]
    packets = [
        __import__("json").loads(line[len("data: "):])
        for line in r_live.text.splitlines()
        if line.startswith("data: ")
    ]
    assert len(packets) == 2
    for pkt in packets:
        assert pkt["patient_id"] == "DEMO_LIVE_SIM"
        assert pkt["linked_to_patient"] is False
        cad = pkt["gait_summary"]["cadence_steps_min"]
        assert 80.0 <= cad <= 115.0, f"Unexpected normal cadence: {cad}"
        assert pkt["joint_health"]["hip_l"]["score"] >= 88.0
        assert pkt["joint_health"]["hip_l"]["status"] == "Healthy"


def test_signoff_persists_to_doctor_reports_on_isolated_db(tmp_path: Path) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    tmp_db = tmp_path / "signoff_test.db"
    shutil.copyfile(DEFAULT_DB_PATH, tmp_db)
    client = TestClient(create_app(db_path=tmp_db))

    r_post = client.post(
        "/api/patients/EXOSTIM_S01/signoff",
        json={
            "clinician_status": "approved",
            "recommended_plan": "SCI_PLAN_02 · Exo + tSCS 3x/wk",
            "clinician_notes": "Verified baseline BP and symmetric foot straps.",
            "summary_text": "Automated AI 5 summary snapshot",
        },
    )
    assert r_post.status_code == 200
    saved = r_post.json()
    assert saved["clinician_status"] == "approved"

    con = sqlite3.connect(tmp_db)
    rows = con.execute(
        "SELECT clinician_status, recommended_plan FROM doctor_reports WHERE report_id = ?",
        (saved["report_id"],),
    ).fetchall()
    con.close()
    assert rows == [("approved", "SCI_PLAN_02 · Exo + tSCS 3x/wk")]


def test_offline_rag_and_diagnosis_endpoints() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())
    r_diag = client.get("/api/patients/EXOSTIM_S15/diagnosis?stage=interim&k=2")
    assert r_diag.status_code == 200
    diag = r_diag.json()
    assert "PATTERN_SPASTICITY_TONE_INTERFERENCE" in {f["pattern_id"] for f in diag["findings"]}

    r_rag = client.get("/api/rag/search?q=autonomic%20dysreflexia%20T6&k=3")
    assert r_rag.status_code == 200
    rag = r_rag.json()
    assert rag["count"] == 3
    assert all(h["doi"] for h in rag["hits"])

    # Verify automated report endpoint + static JS payload uses valid useCache key & honest CWRU caveats
    js_src = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    html_src = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert "{ use_cache: useCache }" in js_src
    assert "{ use_cache }" not in js_src
    assert "Transferable" not in js_src
    assert "0.5368" not in js_src
    assert "0.9039" not in js_src
    assert "cwru-benchmark-box" not in html_src
    assert "cwru-benchmark-box" not in js_src
    assert "maint-events-table" in html_src
    assert "maint-events-table" in js_src

    # EXOSTIM_S01 has 0.0 walking baselines (non-completion): must not mark walk_10m_speed_ms or walk_6m_dist_m as meets_mcid=True
    ov_s01 = client.get("/api/patients/EXOSTIM_S01/overview").json()
    mcid_by_key = {row["metric_key"]: row for row in ov_s01["mcid_deltas"]}
    assert mcid_by_key["walk_10m_speed_ms"]["meets_mcid"] is False
    assert mcid_by_key["walk_10m_speed_ms"]["delta"] is None
    assert mcid_by_key["walk_6m_dist_m"]["meets_mcid"] is False
    assert mcid_by_key["walk_6m_dist_m"]["delta"] is None

    r_rep = client.post("/api/patients/EXOSTIM_S01/report", json={"use_cache": True})
    assert r_rep.status_code == 200
    rep = r_rep.json()
    assert rep["patient_id"] == "EXOSTIM_S01"
    assert rep["report_markdown"]
    assert len(rep["cited_dois"]) >= 1


def test_personalized_forecast_endpoint_measured_unavailable_and_simulated_deterministic() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())

    # (a) Real measured patient must return explicit unavailable contract (no invented forecast)
    r_meas = client.get("/api/patients/EXOSTIM_S01/personalized-forecast")
    assert r_meas.status_code == 200
    meas = r_meas.json()
    assert meas["patient_id"] == "EXOSTIM_S01"
    assert meas["status"] == "unavailable"
    assert meas["reason_code"] == "no_validated_measured_model"
    assert meas["forecast"]["status"] == "unavailable"
    assert meas["forecast"]["reason_code"] == "no_validated_measured_model"
    assert meas["forecast"]["predicted_mean"] is None
    assert meas["llm_driven"] is False
    assert meas["clinically_validated"] is False

    # (b) Simulated longitudinal patient returns deterministic simulated-only forecast across repeated calls
    r_sim_1 = client.get("/api/patients/SIM_P016/personalized-forecast")
    r_sim_2 = client.get("/api/patients/SIM_P016/personalized-forecast")
    assert r_sim_1.status_code == 200
    assert r_sim_2.status_code == 200
    sim_1 = r_sim_1.json()
    sim_2 = r_sim_2.json()
    assert sim_1 == sim_2
    assert sim_1["patient_id"] == "SIM_P016"
    assert sim_1["simulated_only"] is True
    assert sim_1["clinically_validated"] is False
    assert sim_1["llm_driven"] is False
    assert sim_1["contextual"] is False
    assert sim_1["forecast"]["status"] == "available_simulated_demo_only"
    assert sim_1["forecast"]["input_provenance"] == "simulated"
    assert sim_1["forecast"]["predicted_mean"] is not None

    # Invalid / wildcard / non-SCI IDs are rejected
    assert client.get("/api/patients/EXOSTIM_*/personalized-forecast").status_code == 400
    assert client.get("/api/patients/SIM_P001/personalized-forecast").status_code in (400, 404)


def test_four_live_demo_patients_gating_and_no_store_cache_headers() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())

    # (c) Cache-Control: no-store on / and /static/app.js
    r_root = client.get("/")
    assert r_root.status_code == 200
    assert r_root.headers.get("cache-control") == "no-store"
    r_js = client.get("/static/app.js")
    assert r_js.status_code == 200
    assert r_js.headers.get("cache-control") == "no-store"

    # /api/patients exposes all 4 DEMO_LIVE_* patients under demo_patients with supports_live_stream=True
    pts = client.get("/api/patients").json()
    demo_by_id = {d["patient_id"]: d for d in pts["demo_patients"]}
    live_ids = ("DEMO_LIVE_NORMAL", "DEMO_LIVE_THERMAL", "DEMO_LIVE_ASYMMETRY", "DEMO_LIVE_FATIGUE")
    for pid in live_ids:
        assert pid in demo_by_id
        assert demo_by_id[pid]["supports_live_stream"] is True

    # (a) All 4 DEMO_LIVE_* IDs return HTTP 200 on /overview and /api/telemetry/live-stream with distinct profiles
    profiles_seen: dict[str, dict] = {}
    for pid in live_ids:
        r_ov = client.get(f"/api/patients/{pid}/overview")
        assert r_ov.status_code == 200
        ov = r_ov.json()
        assert ov["patient_id"] == pid
        assert ov["is_demo"] is True
        assert ov["supports_live_stream"] is True

        r_diag = client.get(f"/api/patients/{pid}/diagnosis?k=2")
        assert r_diag.status_code == 200

        r_stream = client.get(f"/api/telemetry/live-stream?patient_id={pid}&max_ticks=2&interval_ms=0")
        assert r_stream.status_code == 200
        assert "text/event-stream" in r_stream.headers["content-type"]
        packets = [
            __import__("json").loads(line[len("data: "):])
            for line in r_stream.text.splitlines()
            if line.startswith("data: ")
        ]
        assert len(packets) == 2
        pkt = packets[-1]
        assert pkt["patient_id"] == pid
        frames = pkt["frames"]
        profiles_seen[pid] = {
            "scenario": pkt["scenario"],
            "peak_temp": max(f["motor_temp_c"] for f in frames),
            "symmetry": pkt["gait_summary"]["symmetry_index"],
            "cadence": pkt["gait_summary"]["cadence_steps_min"],
            "alert_ids": {a["id"] for a in pkt["live_alerts"]},
        }

    # Verify distinct telemetry profiles across the 4 live demo patients
    assert {"FLAG_ASYMMETRY", "FLAG_SPASTICITY"}.issubset(profiles_seen["DEMO_LIVE_ASYMMETRY"]["alert_ids"])
    assert profiles_seen["DEMO_LIVE_ASYMMETRY"]["symmetry"] > 15.0
    assert profiles_seen["DEMO_LIVE_NORMAL"]["symmetry"] < 5.0
    assert profiles_seen["DEMO_LIVE_FATIGUE"]["scenario"] == "fatigue"
    assert profiles_seen["DEMO_LIVE_THERMAL"]["scenario"] == "thermal"

    # (b) EXOSTIM_S01, SIM_P016, and DEMO_BLOCKED return HTTP 400 on /api/telemetry/live-stream
    for blocked_pid in ("EXOSTIM_S01", "SIM_P016", "DEMO_BLOCKED"):
        r_blk = client.get(f"/api/telemetry/live-stream?patient_id={blocked_pid}&max_ticks=2&interval_ms=0")
        assert r_blk.status_code == 400


def test_live_audit_fixes_assessments_thermal_hold_and_fatigue_trigger() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    import json

    client = TestClient(create_app())

    # (a) DEMO_LIVE_THERMAL overview assessments include 'lems' (not 'lems_score')
    ov_therm = client.get("/api/patients/DEMO_LIVE_THERMAL/overview").json()
    assert ov_therm["assessments"]
    for a in ov_therm["assessments"]:
        assert "lems" in a
        assert "lems_score" not in a
        assert "wisci_ii" in a
        assert "scim_iii" in a

    # (b) DEMO_LIVE_THERMAL starts CLEAR at tick 0, pauses stepping during thermal CLINICAL HOLD, and triggers FLAG_ACTUATOR_THERMAL_CURRENT
    r_th = client.get("/api/telemetry/live-stream?patient_id=DEMO_LIVE_THERMAL&max_ticks=40&interval_ms=0")
    assert r_th.status_code == 200
    th_packets = [json.loads(line[len("data: "):]) for line in r_th.text.splitlines() if line.startswith("data: ")]
    assert len(th_packets) == 40

    tick0 = th_packets[0]
    assert tick0["tick"] == 0
    assert tick0["live_clearance"]["level"] == "clear"
    assert max(f["motor_temp_c"] for f in tick0["frames"]) < 45.0

    hold_packets = [p for p in th_packets if p["live_clearance"]["level"] == "hold"]
    assert hold_packets, "Expected DEMO_LIVE_THERMAL to enter CLINICAL HOLD during thermal fault"
    assert any(
        any(a["id"] == "FLAG_ACTUATOR_THERMAL_CURRENT" for a in p["live_alerts"])
        for p in hold_packets
    )
    for hp in hold_packets:
        cad = hp["gait_summary"]["cadence_steps_min"]
        assert cad == 0 or cad < 15, f"Expected stepping paused during thermal hold, got cadence={cad}"
        assert hp["gait_summary"].get("pattern") == "Paused — Thermal Hold"

    # Cooldown clears protective hold cleanly after tick 35
    cooled_last = th_packets[-1]
    assert cooled_last["live_clearance"]["level"] == "clear"

    # (c) DEMO_LIVE_FATIGUE triggers FLAG_FATIGUE by tick 55
    r_fat = client.get("/api/telemetry/live-stream?patient_id=DEMO_LIVE_FATIGUE&max_ticks=56&interval_ms=0")
    assert r_fat.status_code == 200
    fat_packets = [json.loads(line[len("data: "):]) for line in r_fat.text.splitlines() if line.startswith("data: ")]
    assert len(fat_packets) == 56
    assert any(
        any(a["id"] == "FLAG_FATIGUE" for a in p["live_alerts"])
        for p in fat_packets
    ), "Expected DEMO_LIVE_FATIGUE to trigger FLAG_FATIGUE by tick 55"
