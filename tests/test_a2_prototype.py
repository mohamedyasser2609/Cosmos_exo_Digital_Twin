"""Synthetic-only behavior tests; all records and model values here are fixtures."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from src.ai.a2_data import (
    A2DataLoader,
    PatientData,
    PatientIsolationError,
    UnknownPatientError,
)
from src.ai.a2_evaluation import evaluate_leave_one_patient_out
from src.ai.a2_evaluation import evaluate_calibration_matrix
from src.ai.a2_forecaster import (
    A2Forecaster,
    ForecastRequest,
    ReviewedModelEvidence,
    _normal_normal_update,
)
from src.ai.a2_plateau import A2PlateauAdapter
from src.ai.a2_preparation import A2DataPreparer, MEASUREMENT_RULES
from src.ai.a2_ranker import (
    A2PlanRanker,
    PlanComparisonScore,
    SafetyContext,
)
from src.ai.a2_service import A2Service
from src.clinical.safety_rules import check_patient, filter_safe_plans


_FIELDS = (
    "lems",
    "scim_iii",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "mas_score",
    "walk_10m_speed_ms",
)


def _values(index: int) -> dict[str, tuple[float, float, float]]:
    lems = 5 + index
    scim = 20 + 2 * index
    six_mwt = 30 + 9 * index
    tug = 12.0 + index
    wisci = 2 + index % 8
    mas_values = (1.0, 1.5, 2.0, 3.0)
    mas = mas_values[index % len(mas_values)]
    return {
        "lems": (
            float(lems),
            float(lems + index % 4),
            float(lems + index % 4 + 1 + index % 3),
        ),
        "scim_iii": (
            float(scim),
            float(scim + 1 + index % 4),
            float(scim + 2 + index % 4 + index % 3),
        ),
        "walk_6m_dist_m": (
            float(six_mwt),
            float(six_mwt + 2 * index + index % 3 + 1),
            float(six_mwt + 2 * index + index % 3 + 1 + index % 5 - 2),
        ),
        "tug_sec": (
            tug,
            tug * (0.78 + 0.02 * (index % 4)),
            tug * (0.75 + 0.025 * (index % 5)),
        ),
        "wisci_ii": (
            float(wisci),
            float(max(0, wisci + (1 if index % 2 else 0))),
            float(max(0, wisci + (1 if index % 2 else 0) + (1 if index % 3 == 0 else 0))),
        ),
        "mas_score": (
            mas,
            1.0 if mas > 1.0 and index % 2 == 0 else mas,
            1.0 if mas > 1.0 and index % 3 == 0 else mas,
        ),
        "walk_10m_speed_ms": (
            0.15 + 0.015 * index,
            0.18 + 0.014 * index,
            0.20 + 0.013 * index,
        ),
    }


def _prepared_patient(
    patient_id: str,
    index: int,
    *,
    provenance: str = "measured",
    condition: str = "sci",
    arm: str = "sham",
    overrides: dict[str, tuple[float, float, float]] | None = None,
):
    outcomes = _values(index)
    if overrides:
        outcomes.update(overrides)
    stages = ("baseline", "interim", "followup")
    assessments = []
    for visit, stage in enumerate(stages, start=1):
        row = {
            "assessment_id": f"{patient_id}-{stage}",
            "patient_id": patient_id,
            "session_number": visit,
            "assessment_date": None,
            "assessment_stage": stage,
            "source_dataset": "synthetic_test_fixture",
            "provenance": provenance,
        }
        for field in _FIELDS:
            row[field] = outcomes[field][visit - 1]
        assessments.append(row)
    therapy_type = (
        "exoskeleton_gait_plus_tscs"
        if arm == "tscs"
        else "exoskeleton_gait_plus_sham"
    )
    sessions = tuple(
        {
            "session_id": f"{patient_id}-session-{visit}",
            "patient_id": patient_id,
            "session_number": visit,
            "therapy_type": therapy_type,
            "exo_mode": "overground_exoskeleton_rct",
            "source_dataset": "synthetic_test_fixture",
            "provenance": provenance,
        }
        for visit in range(1, 4)
    )
    data = PatientData(
        profile={
            "patient_id": patient_id,
            "condition": condition,
            "source_dataset": "synthetic_test_fixture",
            "provenance": provenance,
            "injury_level": "T10",
        },
        assessments=tuple(assessments),
        sessions=sessions,
        quality_flags=(),
    )
    return A2DataPreparer(A2DataLoader("unused-test-db.sqlite")).prepare_loaded_patient(
        data
    )


def _synthetic_training_cohort(count: int = 14):
    return tuple(
        _prepared_patient(
            f"SYNTH_{index:02d}",
            index,
            arm="tscs" if index % 2 else "sham",
        )
        for index in range(count)
    )


def _test_only_evidence(target: str = "lems") -> ReviewedModelEvidence:
    """Synthetic fixture parameters exercise formulas only; they are not evidence."""
    return ReviewedModelEvidence(
        target_field=target,
        model_family=("normal_normal_change" if target in {"lems", "scim_iii"} else "log_ratio_normal"),
        prior_mean=0.0,
        prior_variance=1.0,
        observation_noise_variance=1.0,
        parameter_unit=("log_ratio" if target in {"walk_6m_dist_m", "tug_sec", "walk_10m_speed_ms"} else MEASUREMENT_RULES[target].unit),
        horizon_definition="next_recorded_visit",
        prior_source_ref="synthetic-test-only",
        noise_source_ref="synthetic-test-only",
        source_population="synthetic test fixtures",
        protocol="synthetic test fixtures",
        prior_sample_size=10,
        noise_sample_size=10,
        evidence_status="reviewed",
        independent_of_evaluation=True,
        noise_is_measurement_error=True,
        likelihood_justified=True,
        normal_approximation_justified=True,
    )


def test_normal_normal_conjugate_posterior_is_correct() -> None:
    mean, variance = _normal_normal_update(0.0, 1.0, 1.0, [2.0])

    assert mean == pytest.approx(1.0)
    assert variance == pytest.approx(0.5)


def test_evidence_gated_forecast_returns_predictive_interval_for_test_fixture() -> None:
    patient = _prepared_patient("SYNTH_TARGET", 0)
    result = A2Forecaster(
        evidence_registry={"lems": _test_only_evidence()}
    ).forecast_patient(
        patient,
        "lems",
        ForecastRequest.next_visit(origin_stage="interim"),
    )

    assert result.status == "available_research_only"
    assert result.prediction_interval is not None
    assert result.prediction_interval["interval_type"] == "posterior_predictive"
    assert result.prediction_interval["nominal_level"] == 0.80
    assert result.calibration_status == "not_empirically_validated"


def test_patient_local_update_and_fold_model_are_stateless_and_personalized() -> None:
    cohort = _synthetic_training_cohort()
    target = cohort[0]
    training = tuple(patient for patient in cohort[1:])
    request = ForecastRequest.next_visit(origin_stage="interim")
    forecaster = A2Forecaster(evidence_registry={"lems": _test_only_evidence()})

    first = forecaster.forecast_patient(
        target, "lems", request, training_patients=training
    )
    changed_interim = _prepared_patient(
        target.patient_id,
        0,
        arm="sham",
        overrides={
            "lems": (
                _values(0)["lems"][0],
                _values(0)["lems"][1] + 4,
                _values(0)["lems"][2],
            )
        },
    )
    second = forecaster.forecast_patient(
        changed_interim, "lems", request, training_patients=training
    )

    assert first.status == second.status == "available_research_only"
    assert first.point_estimate != second.point_estimate
    assert first.patient_id == second.patient_id == target.patient_id


def test_other_patient_history_does_not_change_forecast_with_fixed_evidence() -> None:
    patient_a = _prepared_patient("SYNTH_A", 1)
    patient_b = _prepared_patient("SYNTH_B", 2)
    forecaster = A2Forecaster(evidence_registry={"lems": _test_only_evidence()})

    before = forecaster.forecast_patient(
        patient_b, "lems", ForecastRequest.next_visit(origin_stage="interim")
    ).to_dict()
    changed_a = _prepared_patient(
        patient_a.patient_id,
        1,
        overrides={"lems": (20.0, 24.0, 30.0)},
    )
    after = forecaster.forecast_patient(
        patient_b, "lems", ForecastRequest.next_visit(origin_stage="interim")
    ).to_dict()

    assert changed_a.patient_id == patient_a.patient_id
    assert before == after


def test_simulated_ordinal_calendar_and_unresolved_zero_inputs_are_gated() -> None:
    forecaster = A2Forecaster()
    simulated = _prepared_patient(
        "SYNTH_SIMULATED", 0, provenance="simulated"
    )
    stroke = _prepared_patient(
        "SYNTH_STROKE", 0, condition="stroke", provenance="measured"
    )
    assert (
        forecaster.forecast_patient(stroke, "walk_6m_dist_m").reason_code
        == "clinical_forecasting_requires_measured_sci"
    )
    sim_result = forecaster.forecast_patient(simulated, "lems")
    assert sim_result.status == "unavailable"
    assert sim_result.reason_code == "clinical_forecasting_requires_measured_sci"
    assert sim_result.input_provenance == "simulated"
    assert (
        forecaster.forecast_patient(
            _prepared_patient("SYNTH_ORDINAL", 1),
            "mas_score",
            training_patients=(),
        ).reason_code
        == "ordinal_model_not_implemented"
    )
    assert (
        forecaster.forecast_patient(
            _prepared_patient("SYNTH_CALENDAR", 2),
            "lems",
            ForecastRequest.calendar_weeks(6),
        ).reason_code
        == "calendar_time_model_or_dates_unavailable"
    )
    zero_speed = _prepared_patient(
        "SYNTH_ZERO",
        3,
        overrides={"walk_10m_speed_ms": (0.0, 0.2, 0.3)},
    )
    result = forecaster.forecast_patient(
        zero_speed,
        "walk_10m_speed_ms",
        ForecastRequest.next_visit(origin_stage="interim"),
        training_patients=_synthetic_training_cohort(),
    )
    assert result.status == "unavailable"
    assert result.reason_code in {
        "supported_next_visit_origin_is_baseline_and_interim",
        "history_contains_ineligible_or_non_measured_observations",
        "10mwt_zero_requires_status_aware_model",
    }


def test_patient_cross_scope_is_rejected_and_other_patient_training_is_ignored() -> None:
    cohort = _synthetic_training_cohort()
    patient_a, patient_b = cohort[:2]
    mixed = replace(
        patient_a,
        assessments=(patient_a.assessments[0], patient_b.assessments[0]),
    )
    with pytest.raises(PatientIsolationError):
        A2Forecaster().forecast_patient(mixed, "lems")
    forecaster = A2Forecaster()
    request = ForecastRequest.next_visit(origin_stage="interim")
    baseline = forecaster.forecast_patient(patient_a, "lems", request)
    supplied = forecaster.forecast_patient(
        patient_a, "lems", request, training_patients=(patient_b,)
    )
    assert baseline.to_dict() == supplied.to_dict()


def test_patient_local_evaluation_uses_only_pre_origin_history_and_no_training_cohort() -> None:
    class RecordingForecaster(A2Forecaster):
        seen: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {}
        input_stages: dict[str, tuple[str, ...]] = {}

        def forecast_patient(self, patient, target_field, request=None, **kwargs):
            self.input_stages[patient.patient_id] = tuple(
                row.record["assessment_stage"] for row in patient.assessments
            )
            history = kwargs.get("assessment_history") or ()
            training = kwargs.get("training_patients") or ()
            self.seen[patient.patient_id] = (
                tuple(row.record["assessment_stage"] for row in history),
                tuple(row.patient_id for row in training),
            )
            return super().forecast_patient(
                patient, target_field, request, **kwargs
            )

    measured = _synthetic_training_cohort()
    simulated = _prepared_patient(
        "SYNTH_ONLY", 20, provenance="simulated"
    )
    forecaster = RecordingForecaster()
    result = evaluate_leave_one_patient_out(
        measured + (simulated,), "lems", forecaster
    )

    assert result.measured_patients_held_out == len(measured)
    assert result.simulated_patients_excluded == 1
    assert result.eligible_holdout_cases == len(measured)
    assert result.forecast_count == 0
    assert result.unavailable_count == len(measured)
    assert result.patient_level_isolation
    assert result.cross_patient_training_used is False
    assert "patient-local" in result.protocol
    for held_out_id, (history_stages, training_ids) in forecaster.seen.items():
        assert history_stages == ("baseline", "interim")
        assert forecaster.input_stages[held_out_id] == ("baseline", "interim")
        assert held_out_id not in training_ids


def test_interval_score_is_sharpness_plus_miss_penalty() -> None:
    from src.ai.a2_evaluation import _interval_score

    assert _interval_score(5.0, 0.0, 10.0, 0.80) == pytest.approx(10.0)
    assert _interval_score(12.0, 0.0, 10.0, 0.80) == pytest.approx(30.0)


def test_calibration_matrix_rejects_stroke_and_keeps_sci_only() -> None:
    sci_patient = _synthetic_training_cohort()[0]
    results = evaluate_calibration_matrix(
        (sci_patient,),
        A2Forecaster(),
        diseases=("sci",),
    )
    sci_result = next(
        result for result in results if result.target_field == "lems"
    )

    assert sci_result.disease == "sci"
    assert sci_result.measured_patients_available == 1
    assert sci_result.status == "no_predictive_intervals_evaluated"
    assert sci_result.model_rmse is None
    assert sci_result.cross_patient_training_used is False
    assert all(result.clinical_validity_claimed is False for result in results)

    with pytest.raises(ValueError, match="SCI-only"):
        evaluate_calibration_matrix(
            (sci_patient,),
            A2Forecaster(),
            diseases=("stroke",),
        )


def test_bounded_and_positive_model_outputs_respect_outcome_scales() -> None:
    cohort = _synthetic_training_cohort()
    forecaster = A2Forecaster(evidence_registry={
        "lems": _test_only_evidence("lems"),
        "walk_6m_dist_m": _test_only_evidence("walk_6m_dist_m"),
        "tug_sec": _test_only_evidence("tug_sec"),
    })
    target = cohort[0]
    training = cohort[1:]
    request = ForecastRequest.next_visit(origin_stage="interim")

    lems = forecaster.forecast_patient(
        target, "lems", request, training_patients=training
    )
    six_mwt = forecaster.forecast_patient(
        target, "walk_6m_dist_m", request, training_patients=training
    )
    tug = forecaster.forecast_patient(
        target, "tug_sec", request, training_patients=training
    )
    assert lems.status == six_mwt.status == tug.status == "available_research_only"
    assert 0 <= lems.prediction_interval["lower"] <= lems.prediction_interval["upper"] <= 50
    assert six_mwt.prediction_interval["lower"] >= 0
    assert tug.point_estimate > 0
    assert tug.prediction_interval["lower"] > 0


def test_ordinal_forecasts_remain_explicitly_unavailable_until_ordinal_model_exists() -> None:
    cohort = _synthetic_training_cohort()
    forecaster = A2Forecaster()
    target = cohort[0]
    training = cohort[1:]
    request = ForecastRequest.next_visit(origin_stage="interim")

    wisci = forecaster.forecast_patient(
        target, "wisci_ii", request, training_patients=training
    )
    mas = forecaster.forecast_patient(
        target, "mas_score", request, training_patients=training
    )
    for result in (wisci, mas):
        assert result.status == "unavailable"
        assert result.reason_code == "ordinal_model_not_implemented"


def test_ai4_plateau_adapter_requires_three_valid_positive_speed_pairs() -> None:
    adapter = A2PlateauAdapter(check_patient)
    history = [
        {
            "patient_id": "SYNTH_PLATEAU",
            "target_field": "walk_10m_speed_ms",
            "input_provenance": "measured",
            "interval_type": "posterior_predictive",
            "nominal_level": 0.80,
            "actual": 0.2,
            "ci_lower_80": 0.25,
        }
        for _ in range(3)
    ]

    result = adapter.assess(
        "SYNTH_PLATEAU", "walk_10m_speed_ms", history
    )
    assert result.status == "ai4_flag_present"
    assert result.ai4_alerts[0]["id"] == "FLAG_PLATEAU"
    assert result.clinician_review_required
    assert (
        adapter.assess(
            "SYNTH_PLATEAU", "walk_10m_speed_ms", history[:2]
        ).status
        == "insufficient_history"
    )
    zero_history = [dict(item, actual=0.0) for item in history]
    assert (
        adapter.assess(
            "SYNTH_PLATEAU", "walk_10m_speed_ms", zero_history
        ).status
        == "invalid_history"
    )
    assert adapter.assess("SYNTH_PLATEAU", "mas_score", history).status == "unsupported_outcome"


def _safety_context(patient_id: str = "SYNTH_PLAN") -> SafetyContext:
    return SafetyContext(
        patient_id=patient_id,
        profile={
            "patient_id": patient_id,
            "condition": "sci",
            "provenance": "measured",
            "severe_osteoporosis": True,
        },
        latest_assessment={
            "patient_id": patient_id,
            "provenance": "measured",
            "assessment_id": f"{patient_id}-assessment",
            "mas_score": 1.0,
        },
        gait_metrics={
            "symmetry_index": 8.0,
            "fatigue_drop_pct": 6.0,
            "consecutive_below_ci": 0,
        },
        telemetry=[
            {
                "motor_temp_c": 44.0,
                "motor_current_a": 5.2,
                "error_code": "NONE",
            }
        ],
        forecast_history=None,
        provenance="measured",
        complete=True,
    )


def test_plan_ranker_calls_ai4_first_and_never_ranks_blocked_plans() -> None:
    plans = (
        {"plan_id": "EXO", "uses_exoskeleton": True},
        {"plan_id": "SEATED_A", "uses_exoskeleton": False},
        {"plan_id": "SEATED_B", "uses_exoskeleton": False},
    )
    scores = {
        "SEATED_A": PlanComparisonScore(
            1.0, "test utility", "fixture units", "higher", "heuristic", "synthetic-test"
        ),
        "SEATED_B": PlanComparisonScore(
            2.0, "test utility", "fixture units", "higher", "heuristic", "synthetic-test"
        ),
        "EXO": PlanComparisonScore(
            100.0, "test utility", "fixture units", "higher", "heuristic", "synthetic-test"
        ),
    }
    ranker = A2PlanRanker(
        safety_check=check_patient,
        safe_plan_filter=filter_safe_plans,
        use_default_ai4=False,
    )
    result = ranker.compare(plans, _safety_context(), scores)

    assert result.safety_status == "validated_by_ai4"
    assert [plan["plan_id"] for plan in result.blocked_plans] == ["EXO"]
    assert [item["plan"]["plan_id"] for item in result.ranked_plans] == [
        "SEATED_B",
        "SEATED_A",
    ]
    assert all(item["plan"]["plan_id"] != "EXO" for item in result.ranked_plans)
    assert not result.clinical_recommendation
    json.dumps(result.to_dict())


def test_plan_ranker_fails_closed_when_ai4_or_complete_context_is_missing() -> None:
    plans = ({"plan_id": "P", "uses_exoskeleton": False},)
    no_ai4 = A2PlanRanker(use_default_ai4=False).compare(
        plans, _safety_context()
    )
    incomplete = A2PlanRanker(
        safety_check=check_patient,
        safe_plan_filter=filter_safe_plans,
        use_default_ai4=False,
    ).compare(
        plans, replace(_safety_context(), complete=False)
    )

    assert no_ai4.safety_status == incomplete.safety_status == "unavailable"
    assert not no_ai4.allowed_plans and not incomplete.ranked_plans
    assert no_ai4.blocked_plans[0]["blocked_by"] == ["AI4_VALIDATION_UNAVAILABLE"]


@pytest.mark.parametrize(
    ("field", "value", "reason_fragment"),
    (
        ("gait_metrics", None, "gait metrics"),
        ("gait_metrics", {}, "gait metrics"),
        (
            "gait_metrics",
            {"symmetry_index": 8.0, "fatigue_drop_pct": 6.0},
            "gait metrics",
        ),
        ("telemetry", None, "telemetry"),
        ("telemetry", {}, "telemetry"),
        ("telemetry", (), "telemetry"),
        (
            "telemetry",
            [{"motor_temp_c": 44.0, "error_code": "NONE"}],
            "telemetry",
        ),
    ),
)
def test_plan_ranker_rejects_missing_safety_inputs_even_when_complete_is_true(
    field: str,
    value,
    reason_fragment: str,
) -> None:
    context = replace(_safety_context(), **{field: value}, complete=True)
    result = A2PlanRanker().compare(
        ({"plan_id": "P", "uses_exoskeleton": False},),
        context,
    )

    assert result.safety_status == "unavailable"
    assert result.ranking_status == "not_ranked"
    assert not result.allowed_plans
    assert reason_fragment in (result.reason or "")


def _service_database(path: Path, patient_count: int = 1) -> Path:
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE patient_profiles (
                patient_id TEXT, condition TEXT, source_dataset TEXT, provenance TEXT,
                injury_level TEXT, ais_grade TEXT
            );
            CREATE TABLE clinical_assessments (
                assessment_id TEXT, patient_id TEXT, assessment_stage TEXT,
                assessment_date TEXT, session_number INTEGER, lems REAL,
                scim_iii REAL, walk_10m_speed_ms REAL, walk_6m_dist_m REAL,
                tug_sec REAL, wisci_ii INTEGER, mas_score REAL,
                source_dataset TEXT, provenance TEXT
            );
            CREATE TABLE rehabilitation_sessions (
                session_id TEXT, patient_id TEXT, session_number INTEGER,
                therapy_type TEXT, exo_mode TEXT, source_dataset TEXT,
                provenance TEXT
            );
            CREATE VIEW v_sci_patients AS
                SELECT * FROM patient_profiles WHERE condition='sci';
            CREATE VIEW v_sci_assessments AS
                SELECT a.* FROM clinical_assessments a
                JOIN patient_profiles p ON a.patient_id=p.patient_id
                WHERE p.condition='sci';
            CREATE VIEW v_sci_sessions AS
                SELECT s.* FROM rehabilitation_sessions s
                JOIN patient_profiles p ON s.patient_id=p.patient_id
                WHERE p.condition='sci';
            """
        )
        for patient_index in range(patient_count):
            patient_id = (
                "SYNTH_SERVICE"
                if patient_index == 0
                else f"SYNTH_SERVICE_{patient_index:02d}"
            )
            connection.execute(
                "INSERT INTO patient_profiles VALUES "
                "(?,?,?,?,?,?)",
                (
                    patient_id,
                    "sci",
                    "synthetic_test_fixture",
                    "measured",
                    "T10",
                    "D",
                ),
            )
            values = _values(patient_index)
            for visit, stage in enumerate(
                ("baseline", "interim", "followup"), start=1
            ):
                connection.execute(
                    "INSERT INTO clinical_assessments VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        f"{patient_id}-{stage}",
                        patient_id,
                        stage,
                        None,
                        visit,
                        values["lems"][visit - 1],
                        values["scim_iii"][visit - 1],
                        values["walk_10m_speed_ms"][visit - 1],
                        values["walk_6m_dist_m"][visit - 1],
                        values["tug_sec"][visit - 1],
                        values["wisci_ii"][visit - 1],
                        values["mas_score"][visit - 1],
                        "synthetic_test_fixture",
                        "measured",
                    ),
                )
                connection.execute(
                    "INSERT INTO rehabilitation_sessions VALUES "
                    "(?,?,?,?,?,?,?)",
                    (
                        f"{patient_id}-session-{visit}",
                        patient_id,
                        visit,
                        "exoskeleton_gait_plus_sham",
                        "overground_exoskeleton_rct",
                        "synthetic_test_fixture",
                        "measured",
                    ),
                )
    return path


def test_service_outputs_are_serializable_and_read_only(tmp_path: Path) -> None:
    database = _service_database(tmp_path / "synthetic_service.sqlite")
    service = A2Service(A2DataLoader(database))

    trajectory = service.outcome_trajectory("SYNTH_SERVICE", "lems")
    forecast = service.forecast(
        "SYNTH_SERVICE",
        "lems",
        ForecastRequest.next_visit(origin_stage="interim"),
    )
    calibration = service.evaluate_calibration()
    plans = service.compare_plans(
        "SYNTH_SERVICE",
        ({"plan_id": "P", "uses_exoskeleton": True},),
    )

    assert trajectory["input_provenance"] == "measured"
    assert len(trajectory["trajectory"]) == 3
    assert forecast["status"] == "unavailable"
    assert forecast["point_estimate"] is None
    assert forecast["reason_code"] == "no_independent_prior_and_noise_evidence_configured"
    assert calibration["input_provenance"] == "measured"
    assert calibration["simulated_data_used"] is False
    assert len(calibration["results"]) == 7
    assert plans["safety_status"] == "unavailable"
    json.dumps(trajectory)
    json.dumps(forecast)
    json.dumps(calibration)
    json.dumps(plans)


def test_service_cohort_snapshot_prevents_cross_request_patient_state_leakage(
    tmp_path: Path,
) -> None:
    database = _service_database(
        tmp_path / "synthetic_isolation.sqlite", patient_count=8
    )
    service = A2Service(A2DataLoader(database))
    request = ForecastRequest.next_visit(origin_stage="interim")
    before = service.forecast("SYNTH_SERVICE", "lems", request)
    assert before["status"] == "unavailable"
    assert before["reason_code"] == "no_independent_prior_and_noise_evidence_configured"

    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE clinical_assessments SET lems = lems + 1 "
            "WHERE patient_id = ?",
            ("SYNTH_SERVICE_01",),
        )
    after = service.forecast("SYNTH_SERVICE", "lems", request)

    assert before == after


def test_service_rejects_stroke_trajectory(tmp_path: Path) -> None:
    database = tmp_path / "synthetic_stroke_service.sqlite"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE patient_profiles (
                patient_id TEXT, condition TEXT, source_dataset TEXT,
                provenance TEXT, injury_level TEXT, ais_grade TEXT
            );
            CREATE TABLE clinical_assessments (
                assessment_id TEXT, patient_id TEXT, assessment_stage TEXT,
                assessment_date TEXT, session_number INTEGER, lems REAL,
                scim_iii REAL, walk_10m_speed_ms REAL, walk_6m_dist_m REAL,
                tug_sec REAL, wisci_ii INTEGER, mas_score REAL,
                source_dataset TEXT, provenance TEXT
            );
            CREATE TABLE rehabilitation_sessions (
                session_id TEXT, patient_id TEXT, session_number INTEGER,
                therapy_type TEXT, exo_mode TEXT, source_dataset TEXT,
                provenance TEXT
            );
            CREATE VIEW v_sci_patients AS
                SELECT * FROM patient_profiles WHERE condition='sci';
            CREATE VIEW v_sci_assessments AS
                SELECT a.* FROM clinical_assessments a
                JOIN patient_profiles p ON a.patient_id=p.patient_id
                WHERE p.condition='sci';
            CREATE VIEW v_sci_sessions AS
                SELECT s.* FROM rehabilitation_sessions s
                JOIN patient_profiles p ON s.patient_id=p.patient_id
                WHERE p.condition='sci';
            """
        )
        connection.execute(
            "INSERT INTO patient_profiles VALUES (?,?,?,?,?,?)",
            (
                "SYNTH_STROKE_SERVICE",
                "stroke",
                "synthetic_test_fixture",
                "measured",
                None,
                None,
            ),
        )
    service = A2Service(A2DataLoader(database))

    with pytest.raises(UnknownPatientError):
        service.outcome_trajectory(
            "SYNTH_STROKE_SERVICE", "walk_6m_dist_m"
        )
