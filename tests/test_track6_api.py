"""Read-only integration checks against the Phase 1 snapshot and disposable copies."""

import asyncio
import shutil
import sqlite3
from contextlib import closing

import httpx
import pytest
from pydantic import ValidationError

from src.api.main import create_app as build_app
from src.api.access import Grant, digest
from src.contracts.schemas import PatientOverview
from src.db import DEFAULT_DB_PATH, PatientIsolatedRepository, PatientNotFound
from src.ui import data_access


# Existing compatibility checks run as an explicitly authorized demo client.
HEADERS = {"Authorization": "Bearer test-only"}
def create_app(path=DEFAULT_DB_PATH):
    ids = frozenset(p.patient_id for p in PatientIsolatedRepository().list_patients())
    grant = Grant(actor="fixture", digest=digest("test-only"), patients=ids, expires=4102444800)
    return build_app(path, grants=(grant,), requests_per_minute=500)

app = create_app()


def get(path, application=app):
    """Exercise the real ASGI routing and serialization without a listening port."""
    async def request():
        transport = httpx.ASGITransport(app=application)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", headers=HEADERS) as client:
            return await client.get(path)

    return asyncio.run(request())


@pytest.fixture
def database(tmp_path):
    return shutil.copyfile(DEFAULT_DB_PATH, tmp_path / "copy #1.db")


@pytest.mark.parametrize("value", [
    None, 1, "", " ", " EXOSTIM_S01", "EXOSTIM_S01\n", "*", "%", "_", "EXOSTIM_%",
    "EXOSTIM_S01,EXOSTIM_S03", "A/B", ["A", "B"], ("A",), "a" * 65,
])
def test_every_patient_read_requires_an_exact_id_before_opening_db(value, tmp_path):
    repo = PatientIsolatedRepository(tmp_path / "absent.db")
    for read in (repo.get_patient, repo.get_assessments, repo.get_sessions, repo.get_overview):
        with pytest.raises(ValueError, match="one exact"):
            read(value)
    with pytest.raises(ValueError, match="one exact"):
        repo.get_session_telemetry(value, "demo")
    with pytest.raises(ValueError, match="one exact"):
        repo.get_history_through(value, "baseline")


def test_directory_is_limited_to_selector_fields_and_sci():
    response = get("/patients")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    rows = response.json()
    assert len({r["patient_id"] for r in rows}) == len(rows) == 42
    assert {r["condition"] for r in rows} == {"sci"}
    assert all(set(row) == {"patient_id", "age", "sex", "condition", "injury_level",
                            "ais_grade", "source_dataset", "provenance"} for row in rows)


def test_serve_measured_checkpoint_history():
    response = get("/patients/EXOSTIM_S01/overview")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    overview = PatientOverview.model_validate(response.json())
    assert overview.patient_id == "EXOSTIM_S01"
    assert [row.lems for row in overview.assessments] == [24, 30, 34]
    assert overview.assessments[0].walk_10m_speed_ms == 0
    assert len(overview.sessions) == 3
    assert not overview.patient_telemetry


@pytest.mark.parametrize("path,status", [
    ("/patients/SIM_P001/overview", 404),
    ("/patients/UNKNOWN/overview", 404),
    ("/patients/*/overview", 422),
    ("/patients/%25/overview", 422),
    ("/patients/%20/overview", 422),
    ("/patients/EXOSTIM_S01,EXOSTIM_S03/overview", 422),
    ("/patients/EXOSTIM_S01/overview?patient_id=EXOSTIM_S03", 422),
    ("/patients?patient_id=A&patient_id=B", 422),
])
def test_api_rejects_unavailable_and_ambiguous_selections(path, status):
    response = get(path)
    assert response.status_code == status
    assert "profile" not in response.json()


def test_phase_two_requires_explicit_opt_in_and_still_excludes_controls():
    with pytest.raises(PatientNotFound):
        PatientIsolatedRepository().get_patient("SIM_P001")
    repo = PatientIsolatedRepository(include_phase2_stroke=True)
    directory = repo.list_patients()
    assert len(directory) == 67
    for patient in directory:
        overview = repo.get_overview(patient.patient_id)
        assert overview.profile.condition in {"sci", "stroke"}
        assert overview.profile == repo.get_patient(patient.patient_id)
        assert overview.sessions == tuple(repo.get_sessions(patient.patient_id))
        assert overview.assessments == tuple(repo.get_assessments(patient.patient_id))


def test_bench_session_must_also_belong_to_the_requested_patient():
    repo = PatientIsolatedRepository(include_phase2_stroke=True)
    frames = repo.get_session_telemetry("SIM_P001", "SIM_P001_S01")
    assert frames and all(frame.patient_id == "SIM_P001" for frame in frames)
    assert not repo.get_session_telemetry("SIM_P016", "SIM_P001_S01")


@pytest.mark.parametrize("pid,stage,count,visit", [
    ("EXOSTIM_S01", "baseline", 1, 1),
    ("EXOSTIM_S01", "interim", 2, 2),
    ("SIM_P016", "interim", 2, 8),
    ("SIM_P016", "followup", 3, 16),
])
def test_checkpoint_limits_assessments_and_sessions(pid, stage, count, visit):
    history = PatientIsolatedRepository().get_history_through(pid, stage)
    assert len(history.assessments) == count
    assert len(history.sessions) == visit
    assert history.sessions[-1].session_number == history.assessments[-1].session_number == visit


def test_unknown_checkpoint_cannot_fall_back_to_full_history():
    with pytest.raises(ValueError, match="assessment stage"):
        PatientIsolatedRepository().get_history_through("EXOSTIM_S01", "typo")


def test_mutating_one_history_cannot_change_another_overview(database):
    local = create_app(database)
    before = get("/patients/EXOSTIM_S03/overview", local)
    assert before.status_code == 200
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("UPDATE rehabilitation_sessions SET duration_min=9999 WHERE patient_id='EXOSTIM_S01'")
    assert get("/patients/EXOSTIM_S01/overview", local).json()["sessions"][0]["duration_min"] == 9999
    assert get("/patients/EXOSTIM_S03/overview", local).content == before.content


def test_latest_gait_uses_visit_order_even_when_identifiers_sort_backwards(database):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executemany("""
            INSERT INTO gait_measurements
                (gait_id, patient_id, session_id, symmetry_index, source_dataset, provenance)
            SELECT ?, patient_id, session_id, ?, 'test', 'simulated'
            FROM rehabilitation_sessions WHERE patient_id='EXOSTIM_S01' AND session_number=?
        """, [("Z_old", 4, 1), ("A_new", 22, 2)])
    bundle = data_access.load_single_sci_patient_bundle("EXOSTIM_S01", db_path=database)
    assert bundle["gait_measurements"][-1]["gait_id"] == "A_new"
    assert any("ASYMMETRY" in alert["id"] for alert in bundle["alerts"])


def test_foreign_session_in_report_fails_closed(database):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("""
            INSERT INTO doctor_reports (report_id, patient_id, session_id, created_at, summary_text)
            SELECT 'demo', 'EXOSTIM_S01', session_id, '2026-01-01T00:00:00Z', 'private'
            FROM rehabilitation_sessions WHERE patient_id='EXOSTIM_S03' LIMIT 1
        """)
    with pytest.raises(ValidationError, match="Session does not belong"):
        PatientIsolatedRepository(database).get_overview("EXOSTIM_S01")
    response = get("/patients/EXOSTIM_S01/overview", create_app(database))
    assert response.status_code == 500
    assert response.json() == {"detail": "Invalid clinical record"}


def test_missing_database_is_never_created(tmp_path):
    path = tmp_path / "absent.db"
    assert get("/patients", create_app(path)).status_code == 503
    assert not path.exists()


def test_dashboard_round_trip_and_bench_separation(monkeypatch):
    monkeypatch.setattr(data_access, "_read_api", lambda url, path: get(path).content)
    patients = data_access.list_active_sci_patients(api_url="http://test")
    assert patients == data_access.list_active_sci_patients()
    for patient in patients:
        pid = patient["patient_id"]
        bundle = data_access.load_single_sci_patient_bundle(pid, api_url="http://test")
        assert bundle == data_access.load_single_sci_patient_bundle(pid)
        assert not bundle["patient_telemetry"]
    bench = data_access.load_prototype_telemetry_sessions()
    assert {row["patient_id"] for row in bench["sessions_meta"]} == {"SIM_P001"}


def test_dashboard_rejects_misdirected_or_mixed_responses(monkeypatch):
    wrong = get("/patients/EXOSTIM_S03/overview")
    monkeypatch.setattr(data_access, "_read_api", lambda url, path: wrong.content)
    with pytest.raises(ValueError, match="does not match"):
        data_access.load_single_sci_patient_bundle("EXOSTIM_S01", api_url="http://test")
    mixed = wrong.json()
    mixed["assessments"][0]["patient_id"] = "EXOSTIM_S01"
    with pytest.raises(ValidationError, match="Mixed patient"):
        PatientOverview.model_validate(mixed)


@pytest.mark.parametrize("route,section", [
    ("assessments", "assessments"), ("sessions", "sessions"),
    ("history/interim", None),
])
def test_focused_reads_match_repository_and_reject_ambiguous_ids(route, section):
    repo = PatientIsolatedRepository()
    for pid in ("EXOSTIM_S01", "SIM_P016"):
        response = get(f"/patients/{pid}/{route}")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        if section:
            assert response.json() == repo.get_overview(pid).model_dump(mode="json")[section]
        else:
            history = response.json()
            assert history == repo.get_history_through(pid, "interim").model_dump(mode="json")
            assert len(history["sessions"]) == (2 if pid == "EXOSTIM_S01" else 8)
            assert len(history["assessments"]) == 2
            assert history["doctor_reports"] == []
    assert get(f"/patients/SIM_P001/{route}").status_code == 404
    assert get(f"/patients/EXOSTIM_S01/{route}?patient_id=SIM_P016").status_code == 422
    assert get(f"/patients/*/{route}").status_code == 422


def test_missing_or_invalid_stage_never_returns_full_history():
    assert get("/patients/EXOSTIM_S01/history/single_visit").status_code == 404
    assert get("/patients/EXOSTIM_S01/history/typo").status_code == 422


OBSERVATION = dict(source="demo", provenance="simulated", protocol="10MWT",
                   feature="speed_10m", value=4.32, unit="km/h")


def normalize(**changes):
    async def request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1", headers=HEADERS) as client:
            return await client.post("/measurements/normalize", json={**OBSERVATION, **changes})

    return asyncio.run(request())


@pytest.mark.parametrize("protocol,alias,unit,value,field,expected,canonical", [
    ("10MWT", "speed_10m", "km/h", 4.32, "walk_10m_speed_ms", 1.2, "m/s"),
    ("gait_trial", "gait_speed", "cm/s", 120, "walking_speed_ms", 1.2, "m/s"),
    ("session_mean", "session_mean_speed", "m/s", 0, "mean_speed_ms", 0, "m/s"),
    ("6MWT", "6mwt_distance", "cm", 12345, "walk_6m_dist_m", 123.45, "m"),
    ("TUG", "tug_time", "ms", 12300, "tug_sec", 12.3, "s"),
    ("10MWT", "walk_10m_speed_ms", "m/s", None, "walk_10m_speed_ms", None, "m/s"),
])
def test_normalization_preserves_source(protocol, alias, unit, value, field, expected, canonical):
    record = dict(OBSERVATION, protocol=protocol, feature=alias, unit=unit, value=value)
    response = normalize(**record)
    assert response.status_code == 200
    assert response.json() == dict(original=record, feature=field, value=expected, unit=canonical)


@pytest.mark.parametrize("key,value", [
    ("feature", "walking_speed"), ("feature", "walking_speed_ms"),
    ("unit", "mph"), ("unit", "s"), ("value", -1), ("value", True), ("value", "4.32"),
    ("patient_id", "EXOSTIM_S01"), ("protocol", "unknown"), ("provenance", "unknown"),
])
def test_measurement_errors_identify_field_without_echoing_values(key, value):
    response = normalize(source="private-source", **{key: value})
    assert response.status_code == 422
    assert "private-source" not in response.text
    assert response.headers["cache-control"] == "no-store"
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", key]
    assert error["msg"] and "input" not in error


def test_registry_targets_real_contract_fields():
    from src.contracts.schemas import ClinicalAssessment, GaitMeasurement, RehabilitationSession

    specs = get("/measurements/features").json()
    assert len(specs) == 5
    for spec in specs:
        model = {"gait_trial": GaitMeasurement, "session_mean": RehabilitationSession}.get(
            spec["protocol"], ClinicalAssessment)
        assert spec["field"] in model.model_fields
        assert spec["unit"] in spec["accepted_units"]


def test_protocol_and_unit_conflicts_point_to_the_inconsistent_field():
    response = normalize(protocol="gait_trial")
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "feature"]
    assert "walking_speed_ms" in error["msg"]
    response = normalize(feature="walk_10m_speed_ms", unit="km/h")
    assert response.status_code == 422
    error = response.json()["detail"][0]
    assert error["loc"] == ["body", "unit"]
    assert "requires m/s" in error["msg"]
