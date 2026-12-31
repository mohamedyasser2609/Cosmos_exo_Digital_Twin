"""M6-5 mutation checks. All edits are confined to a disposable database."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from src.ai.a2_ranker import A2PlanRanker, PlanComparisonScore, SafetyContext
from src.ai.history import forecast_speed, speed_feedback
from src.clinical.safety_rules import SCREENING_ITEMS
from src.db import DEFAULT_DB_PATH, PatientIsolatedRepository

CATALOG = Path(__file__).resolve().parents[1] / "knowledge" / "fitt_plans_sci.json"


def snapshot(repo, pid):
    profile = repo.get_patient(pid)
    sessions = repo.get_sessions(pid)
    assert profile.provenance == "simulated" and len(sessions) == 16
    last = sessions[-1]
    forecasts = tuple(forecast_speed(profile, sessions, last.session_number,
                                     horizon=h, contextual=with_context)
                      for with_context in (False, True) for h in range(1, 9))
    assert all(f.forecast.predicted_mean is not None for f in forecasts)
    feedback = speed_feedback(profile, sessions, last.session_number, contextual=True)

    # Exercise the real comparator with controlled synthetic bench inputs.
    # Duration distance is a test stimulus only. It cannot rank clinical benefit.
    plans = json.loads(CATALOG.read_text())["plans"]
    context = SafetyContext(
        patient_id=pid,
        profile={
            **profile.model_dump(mode="json"),
            "screening": {item: "cleared" for item in SCREENING_ITEMS},
        },
        latest_assessment=repo.get_assessments(pid)[-1].model_dump(mode="json"),
        gait_metrics=dict(provenance="simulated", symmetry_index=5.,
                          fatigue_drop_pct=2., consecutive_below_ci=0),
        telemetry=[dict(provenance="simulated", motor_temp_c=39.,
                        motor_current_a=4., error_code="NONE")],
        forecast_history=None, provenance="simulated", complete=True)
    scores = {
        p["plan_id"]: PlanComparisonScore(
            abs(p["session_duration_min"] - last.duration_min),
            "test_duration_difference", "min", "lower", "heuristic", last.session_id)
        for p in plans
    }
    ranking = A2PlanRanker().compare(plans, context, scores)
    assert ranking.ranking_status == "ranked_experimental"
    assert len(ranking.ranked_plans) > 1 and not ranking.clinical_recommendation
    return forecasts, feedback, ranking


@pytest.mark.parametrize("changed, untouched", [
    ("SIM_P016", "SIM_P017"), ("SIM_P017", "SIM_P016"), ("SIM_P018", "SIM_P017")
])
def test_patient_mutation_has_zero_effect(tmp_path, changed, untouched):
    path = tmp_path / "isolation.sqlite"
    with closing(sqlite3.connect(DEFAULT_DB_PATH.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(path)) as target:
            source.backup(target)
    repo = PatientIsolatedRepository(path)
    before = snapshot(repo, untouched)
    control = snapshot(repo, changed)

    with closing(sqlite3.connect(path)) as db, db:
        count = db.execute("""UPDATE rehabilitation_sessions
            SET mean_speed_ms=1.5+session_number*0.02, duration_min=120,
                exo_assist_pct=99, step_count=99999, clinician_notes='isolation sentinel'
            WHERE patient_id=? AND provenance='simulated'""", (changed,)).rowcount
        assert count == 16

    # A positive control prevents vacuous success from a stale cache or the
    # wrong database. Both the numerical forecast and the ordering must move.
    after_control = snapshot(repo, changed)
    assert control[0][0].forecast.predicted_mean != after_control[0][0].forecast.predicted_mean
    assert control[2].ranked_plans[0]["plan"]["plan_id"] != after_control[2].ranked_plans[0]["plan"]["plan_id"]
    for reader in (repo, PatientIsolatedRepository(path)):
        after = snapshot(reader, untouched)
        assert max(abs(a.forecast.predicted_mean - b.forecast.predicted_mean)
                   for a, b in zip(before[0], after[0], strict=True)) == 0.0
        # Also compare intervals, provenance, backtests, every score and safety decision.
        assert after == before
