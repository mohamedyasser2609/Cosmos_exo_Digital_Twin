"""Patient-local forecasting checks. Use the read-only demo data and private journals."""
import pytest

from src.ai.history import forecast_speed
from src.db import PatientIsolatedRepository


@pytest.fixture
def history():
    repo = PatientIsolatedRepository()
    return repo.get_patient("SIM_P016"), repo.get_sessions("SIM_P016")


def test_future_mutation_and_target_leakage(history):
    profile, rows = history
    expected = forecast_speed(profile, rows, 8)
    changed = [r.model_copy(update={"mean_speed_ms":10.0}) if r.session_number>8 else
               r.model_copy(update={"step_count":99999,"clinician_notes":"future outcome"})
               for r in rows]
    assert forecast_speed(profile, changed, 8) == expected
    assert expected.target_visit == 9 and len(expected.used_sessions) == 8
    f = expected.forecast
    assert f.status == "available_simulated_demo_only"
    assert 0 < f.ci_lower_80 < f.predicted_mean < f.ci_upper_80
    assert not expected.clinical_recommendation


def test_measured_gate():
    repo = PatientIsolatedRepository()
    for patient in repo.list_patients():
        if patient.provenance == "measured":
            f = forecast_speed(patient,repo.get_sessions(patient.patient_id),3).forecast
            assert f.reason_code == "no_validated_measured_model" and f.predicted_mean is None


@pytest.mark.parametrize("change", [{"patient_id":"SIM_P017"},{"provenance":"measured"},
                                     {"session_number":2},{"session_id":"SIM_P016_S02"}])
def test_corrupted_history(history,change):
    profile,rows = history
    rows[0] = rows[0].model_copy(update=change)
    with pytest.raises(ValueError):
        forecast_speed(profile,rows,8)


def test_context_changes_prediction_only_when_enabled(history):
    profile, rows = history
    changed = rows.copy()
    changed[7] = rows[7].model_copy(update={"exo_assist_pct":0.0})
    a = forecast_speed(profile,rows,8)
    b = forecast_speed(profile,changed,8)
    assert "assistance_setting_pct" in a.active_factors
    assert a.forecast.predicted_mean != b.forecast.predicted_mean
    assert forecast_speed(profile,rows,8,contextual=False) == forecast_speed(profile,changed,8,contextual=False)
    changed[7] = rows[7].model_copy(update={"exo_assist_pct":None})
    assert "assistance_setting_pct" in forecast_speed(profile,changed,8).omitted_factors


def test_short_and_missing(history):
    profile,rows = history
    assert forecast_speed(profile,rows,5).forecast.predicted_mean is None
    rows[3] = rows[3].model_copy(update={"mean_speed_ms":None})
    assert forecast_speed(profile,rows,8).forecast.reason_code=="missing_session_speed"
    with pytest.raises(ValueError):
        forecast_speed(profile,rows,8,horizon=9)


def test_recording_scope_and_replay(tmp_path):
    Grant = pytest.importorskip("src.api.access").Grant
    contracts_mod = pytest.importorskip("src.sessions.contracts")
    Create, Event, profiles = contracts_mod.Create, contracts_mod.Event, contracts_mod.profiles
    Recorder = pytest.importorskip("src.sessions.store").Recorder
    repo = PatientIsolatedRepository()
    r = Recorder(tmp_path/"journal.db",profiles(),repo)
    pid = "SIM_P016"
    grant = Grant(actor="demo", patients=frozenset({pid}), devices=frozenset(profiles()),
                  digest="0"*64, expires=4102444800)

    def record(n, actor=grant, event=False):
        spec = Create(device_id="DEMO_BILATERAL",exercise="walking",
                      intake={"fatigue":n,"pain":0,"heart_rate_bpm":70+n,"respiratory_rate_bpm":15+n},requested_pct=40+n)
        sid = r.create(actor,pid,spec)["session_id"]
        for action in ("prepare","start"):
            r.event(actor,pid,sid,Event(action=action))
        r.record(actor,pid,sid,seconds=5)
        if event:
            r.event(actor,pid,sid,Event(action="observe",observation={"adverse_event":"test"}))
        r.event(actor,pid,sid,Event(action="complete"))
        return sid

    visits = [record(i) for i in range(6)]
    def prediction(sid, actor=grant):
        return r.analyze(actor,pid,sid).cadence_projection
    assert prediction(visits[4]).forecast.predicted_mean is None
    result = prediction(visits[5])
    assert result.used_sessions == tuple(visits)
    assert {"delivered_pct","fatigue","heart_rate_bpm_x_delivered_pct"} <= set(result.active_factors)
    assert "pain" in result.omitted_factors
    for changes in ({"actor":"new"}, {"organization_id":"new"}):
        actor = grant.model_copy(update=changes)
        assert prediction(record(6,actor),actor).forecast.predicted_mean is None
    assert prediction(record(7,event=True)).forecast.status == "blocked"
    assert prediction(visits[5]) == result


def test_visit_horizon_and_feedback(history):
    from src.ai.history import speed_feedback
    profile, rows = history
    projected = forecast_speed(profile, rows, 8, horizon=8)
    assert projected.target_visit == 16 and projected.forecast.horizon_visits == 8
    results = speed_feedback(profile, rows, 8, contextual=True)
    assert [r["visit"] for r in results] == [7,8]
    rows[7] = rows[7].model_copy(update={"mean_speed_ms":1.1})
    new = speed_feedback(profile, rows, 8, contextual=True)
    assert results[0] == new[0]
    assert results[1]["predicted"] == new[1]["predicted"]
    assert results[1]["error"] != new[1]["error"]


@pytest.mark.parametrize("field", ["heart_rate_bpm", "respiratory_rate_bpm"])
def test_optional_vitals(field):
    Observation = pytest.importorskip("src.sessions.contracts").Observation
    assert getattr(Observation(), field) is None
    for bad in (0, -1, True, "90", float("inf"), 999):
        with pytest.raises(ValueError):
            Observation(**{field: bad})


def test_interactions_and_legacy_journals():
    simulate = pytest.importorskip("scripts.evaluate_cadence").simulate
    from src.ai.history import forecast_cadence
    history = simulate(101, True)[:24]
    result = forecast_cadence(history)
    for key in ("heart_rate_bpm", "respiratory_rate_bpm", "fatigue"):
        assert key + "_x_delivered_pct" in result.active_factors
    original = forecast_cadence(history, extended=False)
    history[-1]["intake"]["heart_rate_bpm"] += 15
    assert forecast_cadence(history, extended=False) == original
    assert forecast_cadence(history).forecast.predicted_mean != result.forecast.predicted_mean
    del history[0]["intake"]["heart_rate_bpm"]
    legacy = forecast_cadence(history)
    assert "heart_rate_bpm_x_delivered_pct" in legacy.omitted_factors
    assert "heart_rate_bpm" in legacy.omitted_factors


def test_calibration_respects_horizon_and_cutoff(history):
    profile, records = history
    result = forecast_speed(profile, records, 14)
    assert result.calibration_count == 8
    assert result.forecast.calibration_status == "rolling_simulation"
    farther = forecast_speed(profile, records, 14, horizon=2)
    assert farther.calibration_count == 7
    assert farther.forecast.calibration_status == "uncalibrated_simulation"
    records[14] = records[14].model_copy(update={"mean_speed_ms": 5.})
    assert forecast_speed(profile, records, 14) == result


def test_calibration_matches_past_errors_and_skips_gaps():
    simulate = pytest.importorskip("scripts.evaluate_cadence").simulate
    from src.ai.history import forecast_cadence
    history = simulate(101, True)
    ratios = []
    for end in range(6, 14):
        f = forecast_cadence(history[:end]).forecast
        actual = history[end]["exercise_summary"]["walking"]["latest_cadence"]
        ratios.append(abs(actual-f.predicted_mean)/(f.ci_upper_80-f.predicted_mean))
    projected = forecast_cadence(history[:14])
    assert projected.interval_multiplier == pytest.approx(max(1., max(ratios)))
    history[9]["gaps"] = 1
    # No one-step comparison can cross the missing ninth-to-eleventh bridge.
    assert forecast_cadence(history[:14]).calibration_count == 6
