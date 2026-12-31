"""Unit tests for M5-1 simulated exoskeleton telemetry scenarios."""

import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from src.clinical.safety_rules import check_patient
from src.maintenance.load_scenarios import evaluate_scenario_from_db, load_scenarios
from src.maintenance.simulate_scenarios import (
    compute_asymmetry_pct,
    compute_fatigue_drop_pct,
    make_asymmetry,
    make_fatigue,
    make_normal_walk,
    make_thermal,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_CSV = PROJECT_ROOT / "data" / "simulated" / "cosmos_telemetry.csv"
SCHEMA_PATH = PROJECT_ROOT / "schema" / "schema.sql"

SCENARIO_BUILDERS = [
    make_normal_walk,
    make_asymmetry,
    make_fatigue,
    make_thermal,
]


@pytest.mark.parametrize("builder", SCENARIO_BUILDERS)
def test_scenario_shape_and_columns(builder):
    # Verify each scenario has 500 rows and the exact columns from cosmos_telemetry.csv
    expected_cols = list(pd.read_csv(REFERENCE_CSV, nrows=0).columns)
    df = builder()
    assert len(df) == 500
    assert list(df.columns) == expected_cols


@pytest.mark.parametrize("builder", SCENARIO_BUILDERS)
def test_scenario_provenance_is_simulated(builder):
    # Verify every row in every scenario has provenance set to "simulated"
    df = builder()
    assert (df["provenance"] == "simulated").all()


def test_four_session_ids_are_unique():
    # Verify the four scenarios each produce a distinct single session_id
    session_ids = []
    for builder in SCENARIO_BUILDERS:
        df = builder()
        unique_ids = df["session_id"].unique().tolist()
        assert len(unique_ids) == 1
        session_ids.append(unique_ids[0])
    assert len(set(session_ids)) == 4


def test_normal_walk_has_no_alerts_and_low_metrics():
    # Verify normal walk triggers zero non-screening safety alerts and stays below 15% asymmetry and fatigue drop
    df = make_normal_walk()
    alerts = [
        a for a in check_patient(telemetry=df.to_dict(orient="records"))
        if a["id"] != "SCREENING_INCOMPLETE"
    ]
    assert alerts == []
    assert compute_asymmetry_pct(df) < 15.0
    assert compute_fatigue_drop_pct(df) < 15.0


def test_asymmetry_exceeds_limit_and_is_near_22_pct():
    # Verify asymmetry scenario exceeds 15% and is close to 22%
    df = make_asymmetry()
    asym_pct = compute_asymmetry_pct(df)
    assert asym_pct > 15.0
    assert abs(asym_pct - 22.0) < 1.0


def test_fatigue_exceeds_limit():
    # Verify fatigue scenario has a start-to-end ROM drop above 15%
    df = make_fatigue()
    assert compute_fatigue_drop_pct(df) > 15.0


def test_thermal_triggers_actuator_fault_flag():
    # Verify thermal scenario triggers FLAG_ACTUATOR_THERMAL_CURRENT in check_patient
    df = make_thermal()
    alerts = check_patient(telemetry=df.to_dict(orient="records"))
    alert_ids = [a["id"] for a in alerts]
    assert "FLAG_ACTUATOR_THERMAL_CURRENT" in alert_ids


@pytest.mark.parametrize("builder", SCENARIO_BUILDERS)
def test_generators_are_deterministic(builder):
    # Verify calling each generator twice produces identical DataFrames (no randomness)
    df1 = builder()
    df2 = builder()
    pd.testing.assert_frame_equal(df1, df2)


def _create_temp_db(tmp_path: Path) -> Path:
    # Build a fresh temporary SQLite database from schema.sql so the real DB stays untouched
    db_path = tmp_path / "test_exo.db"
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    con.close()
    return db_path


def test_load_scenarios_inserts_2000_telemetry_rows(tmp_path):
    # Verify loading all four scenarios inserts 2000 rows (4 x 500) into exoskeleton_telemetry
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    con = sqlite3.connect(db_path)
    count = con.execute("SELECT COUNT(*) FROM exoskeleton_telemetry").fetchone()[0]
    con.close()
    assert count == 2000


def test_load_scenarios_is_idempotent_when_run_twice(tmp_path):
    # Verify running load_scenarios twice does not duplicate telemetry rows
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    load_scenarios(db_path)
    con = sqlite3.connect(db_path)
    count = con.execute("SELECT COUNT(*) FROM exoskeleton_telemetry").fetchone()[0]
    con.close()
    assert count == 2000


def test_load_scenarios_creates_four_rehabilitation_sessions(tmp_path):
    # Verify all four scenario session_ids exist in rehabilitation_sessions
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    con = sqlite3.connect(db_path)
    rows = con.execute("SELECT session_id FROM rehabilitation_sessions").fetchall()
    con.close()
    found_ids = {r[0] for r in rows}
    assert {"SIM_NORM_S01", "SIM_ASYM_S01", "SIM_FATIGUE_S01", "SIM_THERMAL_S01"} <= found_ids


def test_load_scenarios_passes_foreign_key_check(tmp_path):
    # Verify PRAGMA foreign_key_check returns no errors after loading scenarios
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    con = sqlite3.connect(db_path)
    fk_errors = con.execute("PRAGMA foreign_key_check").fetchall()
    con.close()
    assert fk_errors == []


def test_load_scenarios_stores_expected_gait_measurements(tmp_path):
    # Verify gait_measurements stores 4 simulated rows (22.0% for asymmetry, < 15% for others) idempotently
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    load_scenarios(db_path)
    con = sqlite3.connect(db_path)
    rows = con.execute(
        "SELECT session_id, symmetry_index, provenance FROM gait_measurements"
    ).fetchall()
    con.close()
    assert len(rows) == 4
    by_session = {sid: (sym, prov) for sid, sym, prov in rows}
    assert by_session["SIM_ASYM_S01"] == (22.0, "simulated")
    for clean_sid in ("SIM_NORM_S01", "SIM_FATIGUE_S01", "SIM_THERMAL_S01"):
        sym, prov = by_session[clean_sid]
        assert sym < 15.0
        assert prov == "simulated"


def test_db_normal_scenario_returns_no_flags(tmp_path):
    # Verify normal session loaded from SQLite triggers zero non-screening safety flags
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    alerts = [
        a for a in evaluate_scenario_from_db(db_path, "SIM_NORM_S01")
        if a["id"] != "SCREENING_INCOMPLETE"
    ]
    assert [a["id"] for a in alerts] == []


def test_db_asymmetry_scenario_returns_only_flag_asymmetry(tmp_path):
    # Verify asymmetry session loaded from SQLite triggers ONLY FLAG_ASYMMETRY (excluding screening gate)
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    alerts = [
        a for a in evaluate_scenario_from_db(db_path, "SIM_ASYM_S01")
        if a["id"] != "SCREENING_INCOMPLETE"
    ]
    assert [a["id"] for a in alerts] == ["FLAG_ASYMMETRY"]


def test_db_fatigue_scenario_returns_only_flag_fatigue(tmp_path):
    # Verify fatigue session loaded from SQLite triggers ONLY FLAG_FATIGUE (excluding screening gate)
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    alerts = [
        a for a in evaluate_scenario_from_db(db_path, "SIM_FATIGUE_S01")
        if a["id"] != "SCREENING_INCOMPLETE"
    ]
    assert [a["id"] for a in alerts] == ["FLAG_FATIGUE"]


def test_db_thermal_scenario_returns_only_flag_actuator_thermal_current(tmp_path):
    # Verify thermal session loaded from SQLite triggers ONLY FLAG_ACTUATOR_THERMAL_CURRENT (excluding screening gate)
    db_path = _create_temp_db(tmp_path)
    load_scenarios(db_path)
    alerts = [
        a for a in evaluate_scenario_from_db(db_path, "SIM_THERMAL_S01")
        if a["id"] != "SCREENING_INCOMPLETE"
    ]
    assert [a["id"] for a in alerts] == ["FLAG_ACTUATOR_THERMAL_CURRENT"]


def test_load_scenarios_existing_custom_patient_no_fk_error_and_idempotent(tmp_path):
    # Verify loading with an existing custom patient_id and create_patient=False works and is idempotent
    db_path = _create_temp_db(tmp_path)
    con = sqlite3.connect(db_path)
    con.execute(
        """
        INSERT INTO patient_profiles (patient_id, condition, source_dataset, provenance)
        VALUES ('SIM_CUSTOM', 'sci', 'test_seed', 'simulated')
        """
    )
    con.commit()
    con.close()

    load_scenarios(db_path, patient_id="SIM_CUSTOM", create_patient=False)
    load_scenarios(db_path, patient_id="SIM_CUSTOM", create_patient=False)

    con = sqlite3.connect(db_path)
    fk_errors = con.execute("PRAGMA foreign_key_check").fetchall()
    norm_prof = con.execute("SELECT * FROM patient_profiles WHERE patient_id = 'SIM_NORM'").fetchone()
    sess_pids = {r[0] for r in con.execute("SELECT DISTINCT patient_id FROM rehabilitation_sessions").fetchall()}
    gait_pids = {r[0] for r in con.execute("SELECT DISTINCT patient_id FROM gait_measurements").fetchall()}
    telem_pids = {r[0] for r in con.execute("SELECT DISTINCT patient_id FROM exoskeleton_telemetry").fetchall()}
    telem_count = con.execute("SELECT COUNT(*) FROM exoskeleton_telemetry").fetchone()[0]
    con.close()

    assert fk_errors == []
    assert norm_prof is None
    assert sess_pids == {"SIM_CUSTOM"}
    assert gait_pids == {"SIM_CUSTOM"}
    assert telem_pids == {"SIM_CUSTOM"}
    assert telem_count == 2000
