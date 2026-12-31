"""Synthetic snapshots only. Never append to the research database."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3

from pydantic import ValidationError
import pytest

from src.context.routing import Deployment, ModelRegistry, report, route, validate_investigation
from src.context.service import ContextService
from src.context.storage import SQLiteContextStore
from src.contracts.analysis import AnalysisRequest, InvestigationRequest, ModelMetadata, ModelOutput
from src.contracts.context import AccessGrant, ContextSnapshot
from src.db import PatientIsolatedRepository


def now():
    return datetime.now(timezone.utc)


@pytest.fixture
def snapshot():
    return ContextSnapshot.model_validate_json(
        (Path(__file__).parents[1] / "docs/m6-2.5-example.json").read_text()
    )


@pytest.fixture
def grant():
    return AccessGrant(organization_id="DEMO", clinician_id="PT1", patients={"P1", "P2"},
                       devices={"D1", "D2"}, actions={"read", "append"}, expires_at=now()+timedelta(hours=1))


@pytest.fixture
def store(tmp_path):
    result = SQLiteContextStore(tmp_path / "context.sqlite")
    result.initialize()
    result.initialize()
    return result


@pytest.mark.parametrize("path,value", [
    ("patient.organization_id", "B"), ("device.organization_id", "B"),
    ("patient.patient_id", "P2"), ("device.device_id", "D2"),
    ("device.actuators.0.device_id", "D2"), ("features.1.actuator_id", "K2"),
    ("features.0.unit", "km/h"), ("features.0.protocol", "10MWT"),
    ("features.0.provenance", "measured"), ("features.0.value", None),
    ("features.0.value", float("nan")), ("features.0.source", ""),
    ("features.0.observed_at", "2026-01-09T00:00:00Z"),
    ("window.end", "2026-01-08T09:29:00"), ("patient.fatigue_0_10", 11),
    ("patient.condition", "stroke"), ("device.provenance", "measured"),
    ("therapy.delivered.assistance_pct", 101), ("therapy.delivery_source", None),
    ("schema_version", "0"), ("device.observed_at", "2026-02-08T09:00:00Z"),
])
def test_invalid_context(snapshot, path, value):
    raw = snapshot.model_dump(mode="json")
    parent = raw
    *keys, last = path.split(".")
    for key in keys:
        parent = parent[int(key) if key.isdigit() else key]
    parent[last] = value
    with pytest.raises(ValidationError):
        ContextSnapshot.model_validate(raw)


def test_duplicate_observation(snapshot):
    raw = snapshot.model_dump(mode="json")
    raw["features"].append(dict(raw["features"][0], observation_id="F3"))
    with pytest.raises(ValidationError, match="Duplicate"):
        ContextSnapshot.model_validate(raw)


@pytest.mark.parametrize("change", [
    {"organization_id": "B"}, {"clinician_id": "PT2"}, {"patients": {"P2"}},
    {"devices": {"D2"}}, {"expires_at": now() - timedelta(hours=1)},
])
def test_access_boundaries(grant, store, snapshot, change):
    denied = AccessGrant.model_validate({**grant.model_dump(), **change})
    store.append(grant, snapshot)
    with pytest.raises(PermissionError):
        store.read(denied, snapshot.session, now())
    with pytest.raises(PermissionError):
        store.append(denied, snapshot)


def test_replay_and_collision(grant, store, snapshot):
    cutoff = now()
    store.append(grant, snapshot)
    assert store.read(grant, snapshot.session, cutoff) is None
    assert store.read(grant, snapshot.session, now()) == snapshot
    with pytest.raises(sqlite3.IntegrityError):
        store.append(grant, snapshot)
    other = ContextSnapshot.model_validate_json(snapshot.model_dump_json().replace('"P1"', '"P2"'))
    with pytest.raises(PermissionError):
        store.append(grant, other)
    with pytest.raises(PermissionError):
        store.read(grant, other.session, now())
    site = ContextSnapshot.model_validate_json(snapshot.model_dump_json().replace('"DEMO"', '"SITE2"'))
    other_grant = grant.model_copy(update={"organization_id": "SITE2"})
    assert store.read(other_grant, site.session, now()) is None
    store.append(other_grant, site)
    assert store.read(other_grant, site.session, now()) == site


def test_dedicated_file(tmp_path):
    path = tmp_path / "original.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE patients (id TEXT)")
    db.close()
    before = path.read_bytes()
    with pytest.raises(ValueError):
        SQLiteContextStore(path).initialize()
    assert path.read_bytes() == before


def test_import(grant, store, snapshot):
    service = ContextService(store, ModelRegistry(()))
    repo = PatientIsolatedRepository()
    imported = ContextSnapshot.model_validate_json(
        snapshot.model_dump_json().replace('"P1"', '"SIM_P016"').replace('"S8"', '"SIM_P016_S01"'))
    scoped = grant.model_copy(update={"patients": frozenset({"SIM_P016"})})
    service.append_import(scoped, imported, repo)
    wrong = imported.model_copy(update={"session": imported.session.model_copy(
        update={"session_id": "SIM_P017_S01"})})
    with pytest.raises(ValueError, match="matching"):
        service.append_import(scoped, wrong, repo)


def test_eligibility(store, grant, snapshot):
    base = ModelMetadata(model_id="demo", version="1", task="forecast",
                         required_features=("walking_speed_ms",), requires_assistance=True)
    service = ContextService(store, ModelRegistry((base,)))
    store.append(grant, snapshot)
    req = AnalysisRequest(session=snapshot.session, as_of=now(), task="forecast")
    status, result = service.prepare(grant, req, "demo", "1")
    assert status.status == "requires_review" and result is None
    with pytest.raises(KeyError):
        service.prepare(grant, req, "demo", "2")
    for features, expected in [(("lems",), "unavailable"), (("lems","walking_speed_ms"), "partial")]:
        assert route(snapshot, req, base.model_copy(update={"required_features": features}))[0].status == expected
    raw = snapshot.model_dump()
    raw["therapy"]["delivered"]["assistance_pct"] = 0
    status, inputs = route(ContextSnapshot.model_validate(raw), req, base)
    assert status.status == "eligible" and inputs.delivered_assistance_pct == 0
    assert len(inputs.features) == 1
    output = ModelOutput(request=req, metadata=base, outcome="walking_speed_ms", unit="m/s",
                         estimate=0.4, interval=(0.2, 0.6), coverage=0.8)
    service.registry.validate_output(inputs, output)
    with pytest.raises(ValueError):
        service.registry.validate_output(inputs, output.model_copy(
            update={"metadata": base.model_copy(update={"version":"2"})}))


def test_comparisons(store, grant, snapshot):
    prior = ContextSnapshot.model_validate_json(snapshot.model_dump_json().replace(
        "2026-01-08", "2026-01-07").replace('"S8"', '"S7"').replace('"value":0.4', '"value":0.5'))
    store.append(grant, prior)
    store.append(grant, snapshot)
    result = ContextService(store, ModelRegistry(())).preliminary(grant, snapshot.session, now(), prior.session)
    assert result.comparisons[0].delta == pytest.approx(-0.1)
    assert "assistance_not_comparable" in result.limitations
    assert result.safety_alerts is None and result.features[1].actuator_id is None
    with pytest.raises(ValueError):
        report(prior, snapshot)
    method = prior.features[0].model_copy(update={"method": "different"})
    changed = prior.model_copy(update={"features": (method,)})
    assert not report(snapshot, changed).comparisons
    request = InvestigationRequest(question="Compare current", operation="compare_current", observation_ids=["F2"])
    assert validate_investigation(result, request) == request
    with pytest.raises(ValueError):
        validate_investigation(result, request.model_copy(update={"observation_ids": ("unknown",)}))


@pytest.mark.parametrize("settings", [{"provider":"cloud"}, {"external_transmission": True},
                                     {"storage":"postgres"}, {"endpoint":"remote"}])
def test_no_external_provider(settings):
    with pytest.raises(ValidationError):
        Deployment(**settings)


def test_provider_is_opt_in_and_context_is_minimized(store, grant, snapshot):
    model = ModelMetadata(model_id="fixture", version="1", task="gait",
                          required_features=("walking_speed_ms",), required_context={"pain_0_10"})
    service = ContextService(store, ModelRegistry((model,)))
    store.append(grant, snapshot)
    req = AnalysisRequest(session=snapshot.session, as_of=now(), task="gait")
    calls = []

    class LocalFixture:
        def predict(self, inputs):
            calls.append(inputs)
            return ModelOutput(request=req, metadata=model, outcome="walking_speed_ms",
                               estimate=inputs.features[0].value, unit="m/s")

    with pytest.raises(PermissionError):
        service.predict(grant, req, "fixture", "1", Deployment(), LocalFixture())
    assert not calls
    _, output = service.predict(grant, req, "fixture", "1", Deployment(provider="local"), LocalFixture())
    assert output.estimate == 0.4
    assert [(item.name, item.value) for item in calls[0].context] == [("pain_0_10", 5)]
    assert calls[0].delivered_assistance_pct is None


def test_new_missing_sample_supersedes_valid_sample(snapshot):
    raw = snapshot.model_dump(mode="json")
    raw["features"].append(dict(raw["features"][0], observation_id="F3",
                                observed_at="2026-01-08T09:29:00Z", value=None,
                                quality="missing", missing_reason="disconnected"))
    updated = ContextSnapshot.model_validate(raw)
    model = ModelMetadata(model_id="fixture", version="1", task="gait",
                          required_features=("walking_speed_ms",))
    req = AnalysisRequest(session=snapshot.session, as_of=now(), task="gait")
    status, inputs = route(updated, req, model)
    assert status.status == "unavailable" and inputs is None
    with pytest.raises(ValueError):
        route(snapshot, req.model_copy(update={"as_of": snapshot.window.start}), model)


def test_read_only_grant_and_unknown_calibration(snapshot, store, grant):
    with pytest.raises(PermissionError):
        store.append(grant.model_copy(update={"actions": frozenset({"read"})}), snapshot)
    device = snapshot.device.model_copy(update={"calibration": "unknown"})
    model = ModelMetadata(model_id="fixture", version="1", task="hardware",
                          required_features=("motor_current_a",), requires_calibration=True)
    req = AnalysisRequest(session=snapshot.session, as_of=now(), task="hardware")
    status, inputs = route(snapshot.model_copy(update={"device": device}), req, model)
    assert status.status == "requires_review" and inputs is None


def test_future_cutoff_and_unassigned_context(store, grant, snapshot):
    service = ContextService(store, ModelRegistry(()))
    with pytest.raises(ValueError, match="future"):
        service.preliminary(grant, snapshot.session, now()+timedelta(days=1))
    with pytest.raises(LookupError):
        service.preliminary(grant, snapshot.session, now())
    assert "device_level_only" in report(snapshot).limitations
