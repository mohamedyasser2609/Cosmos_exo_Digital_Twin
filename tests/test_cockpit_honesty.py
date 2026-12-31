"""Tests for cockpit honesty fixes in src/web/ (no auto-loaded scenarios, honest labels, no prior shading, neutral initial badge)."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.ui.data_access import DEFAULT_DB_PATH
from src.web.app import STATIC_DIR, create_app

NO_DEVICE_MSG = "No device data recorded for this patient"


def test_initial_clearance_badge_is_neutral_not_green() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    css = (STATIC_DIR / "app.css").read_text(encoding="utf-8")

    assert 'class="clearance-badge clearance-pending" id="hero-clearance"' in html
    assert 'class="clearance-badge clearance-clear" id="hero-clearance"' not in html
    assert ".clearance-pending" in css
    assert "background: var(--bg-subtle);" in css.split(".clearance-pending", 1)[1].split("}", 1)[0]


def test_day1_prior_bands_and_expected_ranges_removed_from_web() -> None:
    app_py = (Path(__file__).resolve().parents[1] / "src" / "web" / "app.py").read_text(encoding="utf-8")
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    assert "day1_prior_bands" not in app_py
    assert "compute_day1_prior_bands" not in app_py
    assert "day1_prior_bands" not in js
    assert "chart-band-fill" not in js
    assert "expected sci recovery ranges" not in html.lower()
    assert "expected sci recovery ranges" not in js.lower()


def test_no_auto_load_scenario_and_clears_previous_patient_device_readings() -> None:
    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    js = (STATIC_DIR / "app.js").read_text(encoding="utf-8")

    # Dropdowns default to empty placeholder, not a pre-selected scenario
    assert '<option value="" selected>Preview scenario...</option>' in html
    assert html.count('<option value="" selected>Preview scenario...</option>') == 2

    # All gait and hardware containers start with the honest empty-state message
    assert html.count(NO_DEVICE_MSG) == 5

    # boot() must never auto-load a simulated replay scenario (only manual change listeners reference it)
    boot_body = js.split("async function boot()", 1)[1]
    assert "await loadScenarioReplay(" not in boot_body
    non_listener_lines = [
        line.strip()
        for line in boot_body.splitlines()
        if "loadScenarioReplay(" in line and 'addEventListener("change"' not in line
    ]
    assert non_listener_lines == []

    # selectPatient() clears previous patient view before fetching and on failure, and only renders recorded patient device data
    select_body = js.split("async function selectPatient(patientId)", 1)[1].split("/* ---------- Top Patient", 1)[0]
    clear_view_body = js.split("function clearPatientView(", 1)[1].split("async function selectPatient(", 1)[0]
    assert "clearPatientView(" in select_body
    assert "clearDeviceReadings();" in clear_view_body
    assert "overview.patient_device_data" in select_body
    assert "loadScenarioReplay(" not in select_body

    # clearDeviceReadings() resets state, selects, pills, and every gait/hardware DOM target
    clear_body = js.split("function clearDeviceReadings(", 1)[1].split("async function loadScenarioReplay", 1)[0]
    for token in (
        'state.scenarioKey = "";',
        "state.replayData = null;",
        "cockpit-scenario-select",
        "drawer-scenario-select",
        "gait-source-pill",
        "drawer-gait-source-pill",
        "drawer-hw-source-pill",
        "gait-readiness-pair",
        "gait-cadence-caption",
        "gait-waveform-wrap",
        "drawer-gait-metrics",
        "hw-gauges-grid",
        "hw-waveform-wrap",
    ):
        assert token in clear_body

    # Simulated / unknown telemetry labels gait and hardware pills via deviceSourceBadge()
    assert 'setSourcePill("gait-source-pill", gaitBadge.label, gaitBadge.isSim);' in js
    assert 'setSourcePill("drawer-gait-source-pill", gaitBadge.label, gaitBadge.isSim);' in js
    assert 'setSourcePill("drawer-hw-source-pill", hwBadge.label, hwBadge.isSim);' in js
    assert 'if (isSim) return { label: "Simulated", isSim: true };' in js
    assert 'if (!p || p === "unknown") return { label: "unknown", isSim: false };' in js

    # Motor cards read info.score directly
    assert "const sc = info.score ?? \"—\";" in js
    assert "info.health_score_pct" not in js
    assert "info.health_score" not in js

    # Initial scenario preview selects start disabled
    assert 'id="cockpit-scenario-select" class="compact-select" aria-label="Session preview scenario" disabled' in html
    assert 'id="drawer-scenario-select" class="compact-select" disabled' in html


def test_overview_omits_day1_prior_bands_and_returns_none_device_data_when_unrecorded() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())
    for pid in ("EXOSTIM_S01", "EXOSTIM_S03", "EXOSTIM_S04", "SIM_P016", "DEMO_BLOCKED", "DEMO_UNKNOWN"):
        resp = client.get(f"/api/patients/{pid}/overview")
        assert resp.status_code == 200
        body = resp.json()
        assert "day1_prior_bands" not in body
        assert body["telemetry_status"] == "not recorded"
        assert body["patient_device_data"] is None


def test_overview_labels_recorded_simulated_telemetry_as_simulated(tmp_path: Path) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    # 1. Existing isolated demo fixture with 1 simulated telemetry row (< 20 samples -> insufficient_data)
    client = TestClient(create_app())
    demo_resp = client.get("/api/patients/DEMO_CLEAR/overview")
    assert demo_resp.status_code == 200
    demo_body = demo_resp.json()
    assert "day1_prior_bands" not in demo_body
    dev = demo_body["patient_device_data"]
    assert dev is not None
    assert dev["insufficient_data"] is True
    assert dev["sample_count"] == 1
    assert dev["provenance"] == "simulated"
    assert dev["gait_provenance"] == "simulated"
    assert dev["source_tag"] == "patient_telemetry_simulated"
    assert dev["frames"] == []
    assert dev["joint_health"] == {}
    assert dev["gait_summary"] == {}

    # 2. Temporary DB copy with 19 samples (< 20) -> still insufficient_data, no health score
    tmp_db_short = tmp_path / "sim_telem_19.db"
    shutil.copyfile(DEFAULT_DB_PATH, tmp_db_short)
    con = sqlite3.connect(tmp_db_short)
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        con.execute(
            """
            INSERT INTO rehabilitation_sessions (session_id, patient_id, session_number, source_dataset, provenance)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("TEST_SIM_19", "EXOSTIM_S01", 998, "unit_test", "simulated"),
        )
        rows_19 = [
            (
                f"TEST_TEL19_{i:03d}",
                "TEST_SIM_19",
                "EXOSTIM_S01",
                round(i * 0.02, 3),
                10.0,
                10.0,
                30.0 if i % 2 == 0 else 5.0,
                5.0 if i % 2 == 0 else 30.0,
                4.5,
                40.0,
                "NONE",
                "unit_test",
                "simulated",
            )
            for i in range(19)
        ]
        con.executemany(
            """
            INSERT INTO exoskeleton_telemetry (
                telemetry_id, session_id, patient_id, timestamp_sec,
                robot_hip_angle_l_deg, robot_hip_angle_r_deg,
                robot_knee_angle_l_deg, robot_knee_angle_r_deg,
                motor_current_a, motor_temp_c, error_code, source_dataset, provenance
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows_19,
        )
        con.commit()
    finally:
        con.close()

    short_client = TestClient(create_app(db_path=tmp_db_short))
    short_dev = short_client.get("/api/patients/EXOSTIM_S01/overview").json()["patient_device_data"]
    assert short_dev["insufficient_data"] is True
    assert short_dev["sample_count"] == 19
    assert short_dev["frames"] == []
    assert short_dev["joint_health"] == {}

    # 3. Temporary DB copy with 50 Hz simulated telemetry (25 >= 20 samples)
    tmp_db = tmp_path / "sim_telem_test.db"
    shutil.copyfile(DEFAULT_DB_PATH, tmp_db)
    con = sqlite3.connect(tmp_db)
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        con.execute(
            """
            INSERT INTO rehabilitation_sessions (session_id, patient_id, session_number, source_dataset, provenance)
            VALUES (?, ?, ?, ?, ?)
            """,
            ("TEST_SIM_S01", "EXOSTIM_S01", 999, "unit_test", "simulated"),
        )
        rows = [
            (
                f"TEST_TEL_{i:03d}",
                "TEST_SIM_S01",
                "EXOSTIM_S01",
                round(i * 0.02, 3),
                10.0,
                10.0,
                30.0 if i % 2 == 0 else 5.0,
                5.0 if i % 2 == 0 else 30.0,
                4.5,
                40.0,
                "NONE",
                "unit_test",
                "simulated",
            )
            for i in range(25)
        ]
        con.executemany(
            """
            INSERT INTO exoskeleton_telemetry (
                telemetry_id, session_id, patient_id, timestamp_sec,
                robot_hip_angle_l_deg, robot_hip_angle_r_deg,
                robot_knee_angle_l_deg, robot_knee_angle_r_deg,
                motor_current_a, motor_temp_c, error_code, source_dataset, provenance
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        con.commit()
    finally:
        con.close()

    tmp_client = TestClient(create_app(db_path=tmp_db))
    resp = tmp_client.get("/api/patients/EXOSTIM_S01/overview")
    assert resp.status_code == 200
    body = resp.json()
    pdd = body["patient_device_data"]
    assert pdd is not None
    assert pdd["insufficient_data"] is False
    assert pdd["sample_count"] == 25
    assert pdd["provenance"] == "simulated"
    assert pdd["gait_provenance"] == "simulated"
    assert pdd["source_tag"] == "patient_telemetry_simulated"
    assert len(pdd["frames"]) == 25
    assert "score" in pdd["joint_health"]["hip_l"]


def test_app_js_runtime_clears_previous_patient_and_labels_simulated() -> None:
    if shutil.which("node") is None:
        pytest.skip("node not installed")

    js_path = (STATIC_DIR / "app.js").resolve()
    harness = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
function makeEl(id) {
  return {
    id,
    value: id.endsWith("scenario-select") ? "normal" : "",
    checked: false,
    textContent: "",
    innerHTML: "",
    className: "",
    dataset: {},
    options: [{ value: "" }, { value: "normal" }, { value: "thermal" }],
    classList: {
      add() {},
      remove() {},
      toggle() {},
      contains() { return false; },
    },
    addEventListener() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    setAttribute() {},
    getAttribute() { return ""; },
  };
}
function getEl(id) {
  if (!els.has(id)) els.set(id, makeEl(id));
  return els.get(id);
}

const fetched = [];
let mockResponses = {};
const mockStorage = { getItem: () => null, setItem() {} };
const sandbox = {
  console,
  localStorage: mockStorage,
  window: { localStorage: mockStorage },
  document: {
    documentElement: { getAttribute: () => "daylight", setAttribute() {} },
    getElementById: getEl,
    querySelectorAll: () => [],
    addEventListener() {},
  },
  fetch: async (url) => {
    fetched.push(url);
    const data = mockResponses[url];
    if (!data) return { ok: false, status: 404, text: async () => "missing" };
    return { ok: true, status: 200, json: async () => data };
  },
  setTimeout: () => 0,
  encodeURIComponent,
};
vm.runInNewContext(src, sandbox);

(async () => {
  mockResponses = {
    "/api/patients": { patients: [{ patient_id: "EXOSTIM_S01", provenance: "measured" }], demo_patients: [] },
    "/api/patients/DEMO_CLEAR/overview": {
      patient_id: "DEMO_CLEAR",
      is_demo: true,
      profile: { patient_id: "DEMO_CLEAR", provenance: "simulated" },
      assessments: [{ assessment_stage: "baseline", lems: 32 }],
      mcid_deltas: [],
      alerts: [],
      t6_vigil: false,
      clearance: { level: "clear", label: "CLEAR FOR EXOSKELETON" },
      plan_gate: { allowed_plans: [], blocked_plans: [] },
      doctor_reports: [],
      patient_device_data: {
        insufficient_data: true,
        sample_count: 1,
        provenance: "simulated",
        gait_provenance: "simulated",
        source_tag: "patient_telemetry_simulated",
        gait_summary: {},
        frames: [],
        joint_health: {},
      },
    },
    "/api/patients/DEMO_CLEAR/diagnosis?k=2": { findings: [] },
    "/api/patients/DEMO_CLEAR/report": { report_markdown: "", citations: [] },
    "/api/patients/DEMO_SIM25/overview": {
      patient_id: "DEMO_SIM25",
      is_demo: true,
      profile: { patient_id: "DEMO_SIM25", provenance: "simulated" },
      assessments: [{ assessment_stage: "baseline", lems: 32 }],
      mcid_deltas: [],
      alerts: [],
      t6_vigil: false,
      clearance: { level: "clear", label: "CLEAR FOR EXOSKELETON" },
      plan_gate: { allowed_plans: [], blocked_plans: [] },
      doctor_reports: [],
      patient_device_data: {
        insufficient_data: false,
        sample_count: 25,
        provenance: "simulated",
        gait_provenance: "simulated",
        source_tag: "patient_telemetry_simulated",
        gait_summary: { cadence_steps_min: 64, symmetry_index: 7, hip_rom_deg: 32, knee_rom_deg: 50, fatigue_drop_pct: 5 },
        frames: Array.from({ length: 25 }, (_, i) => ({ timestamp_sec: i * 0.02, motor_temp_c: 42, motor_current_a: 4.8, knee_l: null, knee_r: null })),
        joint_health: { hip_l: { score: 90.69 }, hip_r: { score: 90.69 }, knee_l: { score: 90.69 }, knee_r: { score: 90.69 } },
      },
    },
    "/api/patients/DEMO_SIM25/diagnosis?k=2": { findings: [] },
    "/api/patients/DEMO_SIM25/report": { report_markdown: "", citations: [] },
    "/api/patients/SIM_P016/overview": {
      patient_id: "SIM_P016",
      profile: { patient_id: "SIM_P016", provenance: "simulated" },
      assessments: [{ assessment_stage: "baseline", lems: 22 }],
      mcid_deltas: [],
      alerts: [{ id: "SCREENING_INCOMPLETE", blocks_exoskeleton: true, title: "Incomplete", reason: "Missing" }],
      t6_vigil: false,
      clearance: { level: "screening_incomplete", label: "Screening incomplete, exo not cleared" },
      plan_gate: { allowed_plans: [], blocked_plans: [] },
      doctor_reports: [],
      patient_device_data: null,
    },
    "/api/patients/SIM_P016/diagnosis?k=2": { findings: [] },
    "/api/patients/SIM_P016/report": { report_markdown: "", citations: [] },
    "/api/patients/EXOSTIM_S01/overview": {
      patient_id: "EXOSTIM_S01",
      profile: { patient_id: "EXOSTIM_S01", provenance: "measured" },
      assessments: [{ assessment_stage: "baseline", lems: 20 }],
      mcid_deltas: [],
      alerts: [{ id: "SCREENING_INCOMPLETE", blocks_exoskeleton: true, title: "Incomplete", reason: "Missing" }],
      t6_vigil: false,
      clearance: { level: "screening_incomplete", label: "Screening incomplete, exo not cleared" },
      plan_gate: { allowed_plans: [], blocked_plans: [] },
      doctor_reports: [],
      patient_device_data: null,
    },
    "/api/patients/EXOSTIM_S01/diagnosis?k=2": { findings: [] },
    "/api/patients/EXOSTIM_S01/report": { report_markdown: "", citations: [] },
    "/api/telemetry/replay/normal": {
      scenario_id: "normal",
      source_tag: "m5_1_scenario_simulated",
      gait_summary: { cadence_steps_min: 60, symmetry_index: 2, hip_rom_deg: 30, knee_rom_deg: 50 },
      frames: [{ timestamp_sec: 0, motor_temp_c: 39, motor_current_a: 4.5, knee_l: 10, knee_r: 20 }],
      joint_health: { hip_l: { score: 93 }, hip_r: { score: 93 }, knee_l: { score: 93 }, knee_r: { score: 93 } },
    },
  };

  // 1. boot() selects EXOSTIM_S01: no replay loaded, preview disabled & cleared
  await sandbox.boot();
  assert(!fetched.some((u) => u.includes("/api/telemetry/replay/")), "boot must not auto-load replay");
  const msg = "No device data recorded for this patient";
  for (const id of ["gait-readiness-pair", "gait-waveform-wrap", "drawer-gait-metrics", "hw-gauges-grid", "hw-waveform-wrap"]) {
    assert(getEl(id).innerHTML.includes(msg), `${id} should show empty message after boot`);
  }
  assert.strictEqual(getEl("cockpit-scenario-select").disabled, true);
  assert.strictEqual(getEl("drawer-scenario-select").disabled, true);
  assert.strictEqual(getEl("cockpit-scenario-select").value, "");
  assert.strictEqual(getEl("drawer-scenario-select").value, "");
  assert.strictEqual(getEl("gait-source-pill").className, "pill pill-soft hidden");
  assert.strictEqual(getEl("drawer-gait-source-pill").className, "pill pill-soft hidden");
  assert.strictEqual(getEl("drawer-hw-source-pill").className, "pill pill-soft hidden");

  // 1b. Attempting to load a scenario preview on EXOSTIM_S01 or SIM_P016 is blocked and makes no fetch
  await sandbox.loadScenarioReplay("normal");
  assert(!fetched.some((u) => u.includes("/api/telemetry/replay/")), "EXOSTIM_S01 must block scenario replay");
  await sandbox.selectPatient("SIM_P016");
  assert.strictEqual(getEl("cockpit-scenario-select").disabled, true);
  assert.strictEqual(getEl("drawer-scenario-select").disabled, true);
  assert.strictEqual(getEl("cockpit-scenario-select").value, "");
  assert.strictEqual(getEl("drawer-scenario-select").value, "");
  await sandbox.loadScenarioReplay("normal");
  assert(!fetched.some((u) => u.includes("/api/telemetry/replay/")), "SIM_P016 must block scenario replay");

  // 2. Selecting DEMO_CLEAR (< 20 samples) shows "Not enough data" instead of charts/scores, labels "Simulated", and enables preview
  await sandbox.selectPatient("DEMO_CLEAR");
  assert.strictEqual(getEl("cockpit-scenario-select").disabled, false);
  assert.strictEqual(getEl("drawer-scenario-select").disabled, false);
  assert.strictEqual(getEl("gait-source-pill").textContent, "Simulated");
  assert.strictEqual(getEl("drawer-gait-source-pill").textContent, "Simulated");
  assert.strictEqual(getEl("drawer-hw-source-pill").textContent, "Simulated");
  for (const id of ["gait-readiness-pair", "gait-waveform-wrap", "drawer-gait-metrics", "hw-gauges-grid", "hw-waveform-wrap"]) {
    assert(getEl(id).innerHTML.includes("Not enough data"), `${id} must show Not enough data for <20 samples`);
    assert(!getEl(id).innerHTML.includes("<svg"), `${id} must not render chart for <20 samples`);
  }

  // 3. Selecting DEMO_SIM25 (>= 20 samples) reads info.score (91%) and labels "Simulated"
  await sandbox.selectPatient("DEMO_SIM25");
  assert.strictEqual(getEl("gait-source-pill").textContent, "Simulated");
  assert.strictEqual(getEl("drawer-gait-source-pill").textContent, "Simulated");
  assert.strictEqual(getEl("drawer-hw-source-pill").textContent, "Simulated");
  assert(getEl("hw-gauges-grid").innerHTML.includes("91%"), "motor cards must read info.score");
  assert(getEl("gait-waveform-wrap").innerHTML.includes("No stepping curve recorded."));
  assert(getEl("drawer-gait-metrics").innerHTML.includes("64.0"));
  assert(getEl("hw-waveform-wrap").innerHTML.includes("Motor Temperature"));

  // 4. Switching back to EXOSTIM_S01 clears every previous reading, hides pills, and disables/clears preview
  await sandbox.selectPatient("EXOSTIM_S01");
  for (const id of ["gait-readiness-pair", "gait-waveform-wrap", "drawer-gait-metrics", "hw-gauges-grid", "hw-waveform-wrap"]) {
    assert(getEl(id).innerHTML.includes(msg), `${id} must be cleared when switching to unrecorded patient`);
    assert(!getEl(id).innerHTML.includes("91%"), `${id} retained stale motor score`);
    assert(!getEl(id).innerHTML.includes("64"), `${id} retained stale DEMO_SIM25 reading`);
    assert(!getEl(id).innerHTML.includes("Motor Temperature"), `${id} retained stale SVG`);
  }
  assert.strictEqual(getEl("gait-cadence-caption").textContent, "—");
  assert.strictEqual(getEl("gait-source-pill").textContent, "");
  assert.strictEqual(getEl("drawer-gait-source-pill").textContent, "");
  assert.strictEqual(getEl("drawer-hw-source-pill").textContent, "");
  assert.strictEqual(getEl("cockpit-scenario-select").value, "");
  assert.strictEqual(getEl("drawer-scenario-select").value, "");
  assert.strictEqual(getEl("cockpit-scenario-select").disabled, true);
  assert.strictEqual(getEl("drawer-scenario-select").disabled, true);
  console.log("JS_HARNESS_OK");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    proc = subprocess.run(["node", "-e", harness, str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "JS_HARNESS_OK" in proc.stdout


def test_missing_provenance_shows_unknown_never_measured() -> None:
    from src.web.app import _build_patient_device_payload

    # < 20 rows with empty provenance
    short_bundle = {
        "patient_id": "TEST_UNK_1",
        "patient_telemetry": [{"session_id": "S1", "timestamp_sec": 0.0, "motor_temp_c": 40.0, "provenance": ""}],
        "gait_measurements": [{"symmetry_index": 5.0, "provenance": None}],
    }
    res_short = _build_patient_device_payload(short_bundle)
    assert res_short is not None
    assert res_short["provenance"] == "unknown"
    assert res_short["gait_provenance"] == "unknown"
    assert res_short["source_tag"] == "patient_telemetry_unknown"

    # >= 20 rows with missing provenance key
    rows_25 = [
        {
            "session_id": "S2",
            "timestamp_sec": round(i * 0.02, 3),
            "motor_temp_c": 40.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
        }
        for i in range(25)
    ]
    res_long = _build_patient_device_payload(
        {"patient_id": "TEST_UNK_2", "patient_telemetry": rows_25, "gait_measurements": []}
    )
    assert res_long is not None
    assert res_long["provenance"] == "unknown"
    assert res_long["gait_provenance"] == "unknown"
    assert res_long["source_tag"] == "patient_telemetry_unknown"

    if shutil.which("node") is not None:
        js_path = (STATIC_DIR / "app.js").resolve()
        code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, { id, innerHTML: "", textContent: "", className: "", value: "" });
  return els.get(id);
};
const sandbox = { console, document: { getElementById: getEl } };
vm.runInNewContext(src, sandbox);
assert.strictEqual(sandbox.humanProvenance(""), "unknown");
assert.strictEqual(sandbox.humanProvenance(null), "unknown");
assert.strictEqual(sandbox.humanProvenance("unknown"), "unknown");
sandbox.renderGaitOverview({
  provenance: "unknown",
  gait_provenance: "unknown",
  source_tag: "patient_telemetry_unknown",
  insufficient_data: true,
  gait_summary: {},
  frames: [],
  joint_health: {},
});
assert.strictEqual(getEl("gait-source-pill").textContent, "unknown");
console.log("PROV_OK");
"""
        proc = subprocess.run(["node", "-e", code, str(js_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
        assert "PROV_OK" in proc.stdout


def test_missing_motor_temp_sets_alert_level_unknown_and_ui_handles_it() -> None:
    from src.web.app import _build_patient_device_payload

    # 1. Non-angle >= 20 rows path with missing motor_temp_c
    no_angle_rows = [
        {
            "session_id": "S_NO_TEMP_1",
            "timestamp_sec": round(i * 0.02, 3),
            "motor_temp_c": None,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res1 = _build_patient_device_payload(
        {"patient_id": "TEST_TEMP_1", "patient_telemetry": no_angle_rows, "gait_measurements": []}
    )
    assert res1 is not None
    assert all(f["motor_temp_c"] is None for f in res1["frames"])
    assert all(f["alert_level"] == "unknown" for f in res1["frames"])

    # 2. Angle-column >= 20 rows path (goes through build_unity_payload) with missing motor_temp_c
    angle_rows = [
        {
            "session_id": "S_NO_TEMP_2",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": 10.0,
            "robot_hip_angle_r_deg": 10.0,
            "robot_knee_angle_l_deg": 30.0 if i % 2 == 0 else 5.0,
            "robot_knee_angle_r_deg": 5.0 if i % 2 == 0 else 30.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res2 = _build_patient_device_payload(
        {"patient_id": "TEST_TEMP_2", "patient_telemetry": angle_rows, "gait_measurements": []}
    )
    assert res2 is not None
    assert all(f["motor_temp_c"] is None for f in res2["frames"])
    assert all(f["alert_level"] == "unknown" for f in res2["frames"])

    # 3. Frontend handles unknown alert_level / missing motor_temp_c honestly
    if shutil.which("node") is not None:
        js_path = (STATIC_DIR / "app.js").resolve()
        code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, { id, innerHTML: "", textContent: "", className: "", value: "" });
  return els.get(id);
};
const sandbox = { console, document: { getElementById: getEl } };
vm.runInNewContext(src, sandbox);
const data = {
  provenance: "simulated",
  gait_provenance: "simulated",
  source_tag: "patient_telemetry_simulated",
  insufficient_data: false,
  gait_summary: { cadence_steps_min: 60, symmetry_index: 5, hip_rom_deg: 25, knee_rom_deg: 45 },
  frames: [{ timestamp_sec: 0, motor_temp_c: null, motor_current_a: 4.5, alert_level: "unknown", knee_l: 10, knee_r: 20 }],
  joint_health: { hip_l: { score: 88, peak_temp_c: null, vibration_imputed: false } },
};
sandbox.renderGaitOverview(data);
assert(getEl("gait-readiness-pair").innerHTML.includes("Motor Status Unknown"));
assert(!getEl("gait-readiness-pair").innerHTML.includes("Equipment Ready"));
sandbox.renderGaitDrawer(data);
assert(getEl("hw-waveform-wrap").innerHTML.includes("Motor temperature not recorded"));
assert(!getEl("hw-waveform-wrap").innerHTML.includes("<svg"));
console.log("TEMP_OK");
"""
        proc = subprocess.run(["node", "-e", code, str(js_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
        assert "TEMP_OK" in proc.stdout


def test_missing_gait_values_show_not_available_not_zero_in_web_payload() -> None:
    from src.web.app import GAIT_SUMMARY_NUMERIC_KEYS, _build_patient_device_payload

    # 1. Constant-angle 25-row signal where gait metrics cannot be segmented (None -> "not available")
    angle_rows = [
        {
            "session_id": "S_FLAT",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": 0.0,
            "robot_hip_angle_r_deg": 0.0,
            "robot_knee_angle_l_deg": 0.0,
            "robot_knee_angle_r_deg": 0.0,
            "motor_temp_c": 40.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res1 = _build_patient_device_payload(
        {"patient_id": "TEST_GAIT_1", "patient_telemetry": angle_rows, "gait_measurements": []}
    )
    assert res1 is not None
    # On the flat signal, analyze_session returns None for cadence/stance/symmetry; web payload must show "not available", not 0.0
    gs1 = res1["gait_summary"]
    assert gs1["cadence_steps_min"] == "not available"
    assert gs1["stance_pct_l"] == "not available"
    assert gs1["stance_pct_r"] == "not available"
    assert gs1["symmetry_index"] == "not available"

    # 2. Non-angle >= 20 rows path with missing gait_measurements
    no_angle_rows = [
        {
            "session_id": "S_NO_GAIT",
            "timestamp_sec": round(i * 0.02, 3),
            "motor_temp_c": 40.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res2 = _build_patient_device_payload(
        {"patient_id": "TEST_GAIT_2", "patient_telemetry": no_angle_rows, "gait_measurements": []}
    )
    assert res2 is not None
    for k in GAIT_SUMMARY_NUMERIC_KEYS:
        assert res2["gait_summary"][k] == "not available"

    # 3. Frontend displays "not available" instead of 0.0 or "Balanced Stepping"
    if shutil.which("node") is not None:
        js_path = (STATIC_DIR / "app.js").resolve()
        code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, { id, innerHTML: "", textContent: "", className: "", value: "" });
  return els.get(id);
};
const sandbox = { console, document: { getElementById: getEl } };
vm.runInNewContext(src, sandbox);
const data = {
  provenance: "simulated",
  gait_provenance: "simulated",
  source_tag: "patient_telemetry_simulated",
  insufficient_data: false,
  gait_summary: {
    cadence_steps_min: "not available",
    symmetry_index: "not available",
    hip_rom_deg: "not available",
    knee_rom_deg: "not available",
    fatigue_drop_pct: "not available",
  },
  frames: [{ timestamp_sec: 0, motor_temp_c: 40, motor_current_a: 4.5, alert_level: "nominal", knee_l: null, knee_r: null }],
  joint_health: { hip_l: { score: 90, peak_temp_c: 40, vibration_imputed: false } },
};
sandbox.renderGaitOverview(data);
assert(getEl("gait-readiness-pair").innerHTML.includes("not available"));
assert(!getEl("gait-readiness-pair").innerHTML.includes("Balanced Stepping"));
assert(getEl("gait-cadence-caption").textContent.includes("not available"));
sandbox.renderGaitDrawer(data);
assert(getEl("drawer-gait-metrics").innerHTML.includes("not available"));
assert(!getEl("drawer-gait-metrics").innerHTML.includes("0.0%"));
assert(!getEl("drawer-gait-metrics").innerHTML.includes("Within 15% balanced threshold"));
console.log("GAIT_NA_OK");
"""
        proc = subprocess.run(["node", "-e", code, str(js_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
        assert "GAIT_NA_OK" in proc.stdout


def test_vibration_imputed_shows_assumption_note_by_health_score() -> None:
    if shutil.which("node") is None:
        pytest.skip("node not installed")

    js_path = (STATIC_DIR / "app.js").resolve()
    code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, { id, innerHTML: "", textContent: "", className: "", value: "" });
  return els.get(id);
};
const sandbox = { console, document: { getElementById: getEl } };
vm.runInNewContext(src, sandbox);

sandbox.renderGaitDrawer({
  provenance: "simulated",
  gait_provenance: "simulated",
  source_tag: "patient_telemetry_simulated",
  insufficient_data: false,
  gait_summary: { cadence_steps_min: 60, symmetry_index: 5, hip_rom_deg: 30, knee_rom_deg: 50 },
  frames: [{ timestamp_sec: 0, motor_temp_c: 40, motor_current_a: 4.5, alert_level: "nominal" }],
  joint_health: {
    hip_l: { score: 90.5, peak_temp_c: 40, vibration_imputed: true },
    hip_r: { score: 90.5, peak_temp_c: 40, vibration_imputed: false },
    knee_l: { score: 90.5, peak_temp_c: 40, vibration_imputed: true },
    knee_r: { score: 90.5, peak_temp_c: 40, vibration_imputed: false },
  },
});
const html = getEl("hw-gauges-grid").innerHTML;
const matches = html.match(/vibration not recorded, typical value assumed/g) || [];
assert.strictEqual(matches.length, 2, "expected note on exactly the 2 joints with vibration_imputed=true");
console.log("VIB_OK");
"""
    proc = subprocess.run(["node", "-e", code, str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "VIB_OK" in proc.stdout


@pytest.mark.parametrize(
    ("demo_id", "expected_level", "expected_label"),
    [
        ("DEMO_CLEAR", "clear", "CLEAR FOR EXOSKELETON"),
        ("DEMO_BLOCKED", "hold", "CLINICAL HOLD · EXO BLOCKED"),
        ("DEMO_UNKNOWN", "screening_incomplete", "Screening incomplete, exo not cleared"),
    ],
)
def test_all_screen_endpoints_for_demo_patients(
    demo_id: str,
    expected_level: str,
    expected_label: str,
) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    client = TestClient(create_app())

    # 1. /api/patients lists the demo patient without counting it in DB count
    pts = client.get("/api/patients").json()
    demo_ids = {p["patient_id"] for p in pts["demo_patients"]}
    assert {"DEMO_CLEAR", "DEMO_BLOCKED", "DEMO_UNKNOWN"}.issubset(demo_ids)
    assert demo_id not in {p["patient_id"] for p in pts["patients"]}

    # 2. /overview
    ov = client.get(f"/api/patients/{demo_id}/overview")
    assert ov.status_code == 200
    ov_body = ov.json()
    assert ov_body["patient_id"] == demo_id
    assert ov_body["is_demo"] is True
    assert ov_body["clearance"]["level"] == expected_level
    assert ov_body["clearance"]["label"] == expected_label

    # 3. /diagnosis?k=2
    diag = client.get(f"/api/patients/{demo_id}/diagnosis?k=2")
    assert diag.status_code == 200
    diag_body = diag.json()
    assert diag_body["patient_id"] == demo_id
    assert "findings" in diag_body
    assert "safety_alerts" in diag_body

    # 4. /report (with use_cache=True)
    rep = client.post(f"/api/patients/{demo_id}/report", json={"use_cache": True})
    assert rep.status_code == 200
    rep_body = rep.json()
    assert rep_body["patient_id"] == demo_id
    assert rep_body["report_markdown"]

    # 5. /copilot (drawer Q&A)
    cop = client.post(
        f"/api/patients/{demo_id}/copilot",
        json={"question": "What walking cadence fits this patient?", "use_cache": True},
    )
    assert cop.status_code == 200
    cop_body = cop.json()
    assert cop_body["patient_id"] == demo_id
    assert cop_body["answer_markdown"]

    # 6. Confirm demo patient was never added to exo_digital_twin.db
    con = sqlite3.connect(f"file:{DEFAULT_DB_PATH}?mode=ro", uri=True)
    try:
        row = con.execute("SELECT 1 FROM patient_profiles WHERE patient_id = ?", (demo_id,)).fetchone()
        assert row is None
    finally:
        con.close()


def test_failed_patient_load_clears_all_previous_patient_information() -> None:
    if shutil.which("node") is None:
        pytest.skip("node not installed")

    js_path = (STATIC_DIR / "app.js").resolve()
    harness = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");

const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
function makeEl(id) {
  const classes = new Set();
  return {
    id,
    value: "",
    checked: false,
    disabled: false,
    textContent: "",
    innerHTML: "",
    className: "",
    dataset: {},
    options: [{ value: "" }, { value: "normal" }],
    classList: {
      add(c) { classes.add(c); },
      remove(c) { classes.delete(c); },
      toggle(c, force) {
        if (force === undefined) {
          if (classes.has(c)) classes.delete(c); else classes.add(c);
        } else if (force) classes.add(c); else classes.delete(c);
      },
      contains(c) { return classes.has(c); },
    },
    addEventListener() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    setAttribute() {},
    getAttribute() { return ""; },
  };
}
const getEl = (id) => {
  if (!els.has(id)) els.set(id, makeEl(id));
  return els.get(id);
};

let mockResponses = {};
const mockStorage = { getItem: () => null, setItem() {} };
const sandbox = {
  console,
  localStorage: mockStorage,
  window: { localStorage: mockStorage },
  document: {
    documentElement: { getAttribute: () => "daylight", setAttribute() {} },
    getElementById: getEl,
    querySelectorAll: () => [],
    addEventListener() {},
  },
  fetch: async (url) => {
    const data = mockResponses[url];
    if (!data) return { ok: false, status: 404, text: async () => '{"detail":"Not found"}' };
    return { ok: true, status: 200, json: async () => data };
  },
  setTimeout: () => 0,
  encodeURIComponent,
};
vm.runInNewContext(src, sandbox);

(async () => {
  mockResponses = {
    "/api/patients/GOOD_P1/overview": {
      patient_id: "GOOD_P1",
      profile: { patient_id: "GOOD_P1", injury_level: "T4", ais_grade: "C", age: 35, provenance: "measured" },
      assessments: [{ assessment_stage: "baseline", session_number: 1, lems: 28, walk_10m_speed_ms: 0.4, wisci_ii: 12, scim_iii: 60, mas_score: 1 }],
      mcid_deltas: [],
      alerts: [],
      t6_vigil: true,
      clearance: { level: "caution", label: "PROCEED WITH PRECAUTIONS" },
      plan_gate: {
        allowed_plans: [{ name: "PLAN_ALPHA", fitt: "3x/wk" }],
        blocked_plans: [],
      },
      doctor_reports: [{ recommended_plan: "PLAN_ALPHA", clinician_status: "approved", clinician_notes: "Previous note", created_at: "2026-01-01T00:00" }],
      patient_device_data: null,
    },
    "/api/patients/GOOD_P1/diagnosis?k=2": {
      findings: [{ title: "Finding One", threshold_reference: "T1", clinical_hypotheses: ["H1"], physiotherapy_focus_options: ["F1"], supporting_evidence: [] }],
    },
    "/api/patients/GOOD_P1/report": {
      report_markdown: "### 1. Summary\n- GOOD_P1 report text",
      citations: [{ doi: "10.1000/test", title: "Test Paper", year: 2024 }],
    },
  };

  // 1. Load GOOD_P1 so every section is populated (wait a microtask tick for fire-and-forget loadClinicalReport)
  await sandbox.selectPatient("GOOD_P1");
  await new Promise((resolve) => setImmediate(resolve));
  assert.strictEqual(getEl("hero-patient-id").textContent, "GOOD_P1");
  assert.strictEqual(getEl("hero-clearance-text").textContent, "Proceed with Precautions");
  assert.strictEqual(getEl("hero-t6-pill").classList.contains("hidden"), false);
  assert(getEl("headline-metrics").innerHTML.includes("28"));
  assert(getEl("plan-gate-box").innerHTML.includes("PLAN_ALPHA"));
  assert.strictEqual(getEl("signoff-plan").value, "PLAN_ALPHA");
  assert(getEl("signoff-history").innerHTML.includes("Previous note"));
  assert(getEl("clinical-findings-box").innerHTML.includes("Finding One"));
  assert(getEl("drawer-citations-detail").innerHTML.includes("Test Paper"));

  // 2. Select FAIL_P2 (404): ALL previous patient info must be cleared
  await sandbox.selectPatient("FAIL_P2");
  assert.strictEqual(getEl("hero-patient-id").textContent, "FAIL_P2");
  assert.strictEqual(getEl("hero-provenance-pill").textContent, "—");
  assert.strictEqual(getEl("hero-t6-pill").classList.contains("hidden"), true);
  assert.strictEqual(getEl("hero-clearance").className, "clearance-badge clearance-pending");
  assert.strictEqual(getEl("hero-clearance-text").textContent, "Unavailable");
  assert(getEl("hero-meta").textContent.includes("Unable to load patient record"));

  for (const id of [
    "headline-metrics",
    "overview-trajectory-chart",
    "drawer-metric-pills",
    "drawer-trajectory-chart",
    "all-scales-grid",
    "visits-table-wrap",
    "safety-alerts-box",
    "plan-gate-box",
    "ai5-report-body",
    "ai5-citations-strip",
    "drawer-citations-detail",
    "signoff-history",
    "clinical-findings-box",
  ]) {
    assert(!getEl(id).innerHTML.includes("GOOD_P1"), `${id} retained stale patient id`);
    assert(!getEl(id).innerHTML.includes("PLAN_ALPHA"), `${id} retained stale plan`);
    assert(!getEl(id).innerHTML.includes("Previous note"), `${id} retained stale note`);
    assert(!getEl(id).innerHTML.includes("Finding One"), `${id} retained stale finding`);
    assert(!getEl(id).innerHTML.includes("Test Paper"), `${id} retained stale citation`);
  }
  assert.strictEqual(getEl("signoff-plan").value, "");
  assert.strictEqual(getEl("headline-metrics").innerHTML, "");
  assert.strictEqual(getEl("plan-gate-box").innerHTML, "");
  console.log("CLEAR_ON_FAIL_OK");
})().catch((err) => {
  console.error(err);
  process.exit(1);
});
"""
    proc = subprocess.run(["node", "-e", harness, str(js_path)], capture_output=True, text=True)
    assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
    assert "CLEAR_ON_FAIL_OK" in proc.stdout


def test_missing_temp_or_current_in_any_row_returns_health_score_not_available() -> None:
    from src.web.app import _build_patient_device_payload

    # 1. 25 rows where only row 12 has missing motor_temp_c
    rows_missing_temp = [
        {
            "session_id": "S_MISS_T",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": 10.0,
            "robot_hip_angle_r_deg": 10.0,
            "robot_knee_angle_l_deg": 30.0 if i % 2 == 0 else 5.0,
            "robot_knee_angle_r_deg": 5.0 if i % 2 == 0 else 30.0,
            "motor_temp_c": None if i == 12 else 40.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res_t = _build_patient_device_payload(
        {"patient_id": "TEST_MISS_T", "patient_telemetry": rows_missing_temp, "gait_measurements": []}
    )
    assert res_t is not None
    assert res_t["joint_health"] == {"unavailable_reason": "Health score not available"}
    assert "hip_l" not in res_t["joint_health"]

    # 2. 25 rows where only row 5 has missing motor_current_a
    rows_missing_curr = [
        {
            "session_id": "S_MISS_C",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": 10.0,
            "robot_hip_angle_r_deg": 10.0,
            "robot_knee_angle_l_deg": 30.0 if i % 2 == 0 else 5.0,
            "robot_knee_angle_r_deg": 5.0 if i % 2 == 0 else 30.0,
            "motor_temp_c": 40.0,
            "motor_current_a": None if i == 5 else 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res_c = _build_patient_device_payload(
        {"patient_id": "TEST_MISS_C", "patient_telemetry": rows_missing_curr, "gait_measurements": []}
    )
    assert res_c is not None
    assert res_c["joint_health"] == {"unavailable_reason": "Health score not available"}
    assert "hip_l" not in res_c["joint_health"]

    # 3. Frontend renders "Health score not available" instead of joint cards
    if shutil.which("node") is not None:
        js_path = (STATIC_DIR / "app.js").resolve()
        code = r"""
const fs = require("fs");
const vm = require("vm");
const assert = require("assert");
const src = fs.readFileSync(process.argv[1], "utf8").replace(/\nboot\(\);\s*$/, "\n");
const els = new Map();
const getEl = (id) => {
  if (!els.has(id)) els.set(id, { id, innerHTML: "", textContent: "", className: "", value: "" });
  return els.get(id);
};
const sandbox = { console, document: { getElementById: getEl } };
vm.runInNewContext(src, sandbox);
const data = {
  provenance: "simulated",
  gait_provenance: "simulated",
  source_tag: "patient_telemetry_simulated",
  insufficient_data: false,
  gait_summary: { cadence_steps_min: 60, symmetry_index: 5, hip_rom_deg: 25, knee_rom_deg: 45 },
  frames: [{ timestamp_sec: 0, motor_temp_c: 40, motor_current_a: null, alert_level: "unknown", knee_l: 10, knee_r: 20 }],
  joint_health: { unavailable_reason: "Health score not available" },
};
sandbox.renderGaitOverview(data);
assert(getEl("gait-readiness-pair").innerHTML.includes("Motor Status Unknown"));
sandbox.renderGaitDrawer(data);
assert(getEl("hw-gauges-grid").innerHTML.includes("Health score not available"));
assert(!getEl("hw-gauges-grid").innerHTML.includes("Left Hip Motor"));
console.log("HEALTH_UNAVAIL_OK");
"""
        proc = subprocess.run(["node", "-e", code, str(js_path)], capture_output=True, text=True)
        assert proc.returncode == 0, f"stdout={proc.stdout}\nstderr={proc.stderr}"
        assert "HEALTH_UNAVAIL_OK" in proc.stdout


def test_unity_bridge_defaults_for_current_and_angles_kept_missing_in_web_payload() -> None:
    from src.web.app import _build_patient_device_payload

    # 1. motor_current_a column completely absent (unity_bridge.py would fill 5.0)
    rows_no_curr_col = [
        {
            "session_id": "S_NO_CURR",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": 10.0,
            "robot_hip_angle_r_deg": 10.0,
            "robot_knee_angle_l_deg": 30.0 if i % 2 == 0 else 5.0,
            "robot_knee_angle_r_deg": 5.0 if i % 2 == 0 else 30.0,
            "motor_temp_c": 40.0,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res1 = _build_patient_device_payload(
        {"patient_id": "TEST_CURR_MISS", "patient_telemetry": rows_no_curr_col, "gait_measurements": []}
    )
    assert res1 is not None
    assert all(f["motor_current_a"] is None for f in res1["frames"])
    assert all(f["alert_level"] == "unknown" for f in res1["frames"])
    assert res1["joint_health"] == {"unavailable_reason": "Health score not available"}

    # 2. Missing joint angles in rows (butter_lowpass_filter in unity_bridge.py would produce NaN)
    rows_missing_angles = [
        {
            "session_id": "S_MISS_ANG",
            "timestamp_sec": round(i * 0.02, 3),
            "robot_hip_angle_l_deg": None if i == 3 else 10.0,
            "robot_hip_angle_r_deg": 10.0,
            "robot_knee_angle_l_deg": None if i == 3 else (30.0 if i % 2 == 0 else 5.0),
            "robot_knee_angle_r_deg": 5.0 if i % 2 == 0 else 30.0,
            "motor_temp_c": 40.0,
            "motor_current_a": 4.5,
            "error_code": "NONE",
            "provenance": "simulated",
        }
        for i in range(25)
    ]
    res2 = _build_patient_device_payload(
        {"patient_id": "TEST_ANG_MISS", "patient_telemetry": rows_missing_angles, "gait_measurements": []}
    )
    assert res2 is not None
    # No NaN values anywhere in frames; missing angles stay None
    assert res2["frames"][3]["hip_l"] is None
    assert res2["frames"][3]["knee_l"] is None
    assert all(
        f[k] is None or isinstance(f[k], (int, float))
        for f in res2["frames"]
        for k in ("hip_l", "hip_r", "knee_l", "knee_r")
    )
