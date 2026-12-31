"""Executable examples for the interfaces shared by Tracks 1–6."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.clinical.safety_rules import check_patient
from src.contracts import schemas
from src.ui.data_access import WEEK1_SAMPLE_FITT_PLANS

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((ROOT / "docs/track6_examples.json").read_text(encoding="utf-8"))
MODELS = (
    schemas.PatientProfile, schemas.ClinicalAssessment, schemas.GaitSummary,
    schemas.SafetyAlert, schemas.ForecastResult, schemas.TherapyPlanOption,
    schemas.HardwareHealth, schemas.EvidenceChunk, schemas.CopilotAnswer,
    schemas.DoctorReportCreate,
    schemas.RehabilitationSession, schemas.TelemetryFrame,
)


@pytest.mark.parametrize("model", MODELS)
def test_documented_examples_round_trip_and_reject_unannounced_keys(model):
    payload = EXAMPLES[model.__name__]
    obj = model.model_validate(payload)
    assert model.model_validate_json(obj.model_dump_json()) == obj
    with pytest.raises(ValidationError):
        model.model_validate({**payload, "typo": 1})


def test_patient_data_keeps_zero_missing_and_provenance_distinct():
    record = schemas.ClinicalAssessment.model_validate(EXAMPLES["ClinicalAssessment"])
    assert record.walk_10m_speed_ms == 0.0
    assert record.walk_6m_dist_m is None
    assert record.provenance == schemas.Provenance.SIMULATED
    with pytest.raises(ValidationError):
        record.lems = 30


@pytest.mark.parametrize("name,changes", [
    ("ClinicalAssessment", {"walk_10m_speed_ms": "0.2"}),
    ("ClinicalAssessment", {"walk_10m_speed_ms": -1}),
    ("ClinicalAssessment", {"walk_6m_dist_m": float("inf")}),
    ("ClinicalAssessment", {"lems": 51}),
    ("ClinicalAssessment", {"mas_score": 5}),
    ("RehabilitationSession", {"session_date": "2026-02-30"}),
    ("TelemetryFrame", {"motor_current_a": "1.5 A"}),
    ("TelemetryFrame", {"timestamp_sec": -1}),
    ("PatientProfile", {"provenance": "generic"}),
    ("GaitSummary", {"anatomical_knee_rom_deg": 54}),
    ("GaitSummary", {"stance_pct_l": 101}),
    ("SafetyAlert", {"requires_clinician_signoff": False}),
    ("ForecastResult", {"unit": "m/s"}),
    ("ForecastResult", {"status": "available"}),
    ("ForecastResult", {"predicted_median": 26}),
    ("ForecastResult", {"ci_upper_80": 25}),
    ("ForecastResult", {"ci_lower_80": None}),
    ("ForecastResult", {"status": "blocked", "reason_code": "no_data"}),
    ("TherapyPlanOption", {"requires_clinician_signoff": False}),
    ("HardwareHealth", {"hip_r": {**EXAMPLES["HardwareHealth"]["hip_r"], "score": -1}}),
    ("EvidenceChunk", {"journal_quartile": "Q4"}),
    ("CopilotAnswer", {"decision_support_only": False}),
    ("CopilotAnswer", {"generated_at_utc": "2026-12-22T12:00:00"}),
    ("CopilotAnswer", {"patient_id": "A", "patient_chart": {"patient_id": "A", "profile": {"patient_id": "B"}}}),
    ("CopilotAnswer", {"patient_id": "DEMO_01", "patient_chart": {"patient_id": "DEMO_02"}}),
    ("DoctorReportCreate", {"clinician_status": "automatic"}),
])
def test_invalid_payloads(name, changes):
    with pytest.raises(ValidationError):
        getattr(schemas, name).model_validate({**EXAMPLES[name], **changes})


def test_forecast_requires_a_reason_when_unavailable():
    payload = dict(patient_id="DEMO_01", status="unavailable", target_metric="lems",
                   unit="pts", provenance="calculated")
    with pytest.raises(ValidationError):
        schemas.ForecastResult(**payload)
    assert schemas.ForecastResult(**payload, reason_code="no_history").predicted_mean is None


def test_real_safety_rules_and_ui_candidates():
    alerts = check_patient(EXAMPLES["PatientProfile"], EXAMPLES["ClinicalAssessment"])
    assert alerts
    for alert in alerts:
        assert schemas.SafetyAlert.model_validate(alert).requires_clinician_signoff
    for plan in WEEK1_SAMPLE_FITT_PLANS:
        assert schemas.TherapyPlanOption.model_validate(plan).requires_clinician_signoff


def test_copilot_cache_matches_wire_contract():
    cache = json.loads((ROOT / "data/processed/rag/answer_cache.json").read_text(encoding="utf-8"))
    assert cache
    for answer in cache.values():
        schemas.CopilotAnswer.model_validate(answer)


def test_simulated_gait_and_hardware_producers(tmp_path):
    pytest.importorskip("pandas")
    pytest.importorskip("scipy")
    pytest.importorskip("sklearn")
    pytest.importorskip("matplotlib")
    from src.gait.telemetry_features import analyze_session
    from src.maintenance.motor_health import fit_and_save_motor_model, score_joint_health
    from src.maintenance.simulate_scenarios import make_normal_walk

    frames = make_normal_walk()
    gait = schemas.GaitSummary.model_validate(analyze_session(frames))
    assert gait.sampling_hz == pytest.approx(50)
    model = fit_and_save_motor_model(model_path=tmp_path / "health.joblib")
    scores = score_joint_health(frames, model_bundle=model)
    assert schemas.HardwareHealth.model_validate(scores).hip_l.basis == "shared_device_telemetry"


def test_evidence_search_result_when_local_index_is_available():
    pytest.importorskip("rank_bm25")
    pytest.importorskip("lxml")
    from src.rag.retriever import DEFAULT_CHUNKS_PATH, ClinicalBM25Retriever

    if not DEFAULT_CHUNKS_PATH.is_file():
        pytest.skip("Optional RAG index has not been built")
    hits = ClinicalBM25Retriever(cache_path=None).search("spinal cord injury gait", k=5)
    assert len(hits) == 5
    for hit in hits:
        assert schemas.EvidenceChunk.model_validate(hit).doi


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -0.1])
def test_measurement_python_boundary_rejects_invalid_values(value):
    from src.contracts.measurements import Measurement

    with pytest.raises(ValidationError, match="value"):
        Measurement(source="demo", provenance="simulated", protocol="10MWT",
                    feature="speed_10m", unit="km/h", value=value)


def test_normalized_speed_can_populate_a_clinical_record():
    from src.contracts.measurements import Measurement, normalize_measurement

    speed = normalize_measurement(Measurement(
        source="demo", provenance="simulated", protocol="10MWT",
        feature="10mwt_speed", unit="km/h", value=4.32,
    ))
    assessment = schemas.ClinicalAssessment.model_validate({
        **EXAMPLES["ClinicalAssessment"], speed.feature: speed.value,
    })
    assert assessment.walk_10m_speed_ms == pytest.approx(1.2)
    with pytest.raises(ValidationError, match="expected m/s"):
        schemas.ForecastResult(**{**EXAMPLES["ForecastResult"],
                                  "target_metric": speed.feature, "unit": "km/h"})
