from __future__ import annotations

import copy
import json
import sqlite3
from pathlib import Path

import pytest

from src.ai.a2_context import DEFAULT_CONTEXT_RULES_PATH, analyze_patient_context
from src.ai.a2_data import PatientIsolationError
from src.ai.a2_source_status import DEFAULT_EXOSTIM_WORKBOOK, ExostimSourceStatusOverlay


DB_PATH = Path(__file__).resolve().parents[1] / "data" / "exo_digital_twin.db"
VALID_PROVENANCES = {"measured", "calculated", "simulated", "published_aggregate"}
REQUIRED_INSIGHT_KEYS = {
    "insight_id",
    "domain",
    "severity",
    "values",
    "provenance",
    "rule_source",
    "code",
}


def _load_patient_ro(patient_id: str) -> tuple[dict, list[dict]]:
    conn = sqlite3.connect(f"{DB_PATH.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        profile = dict(
            conn.execute(
                "SELECT * FROM patient_profiles WHERE patient_id = ?", (patient_id,)
            ).fetchone()
        )
        assessments = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM clinical_assessments WHERE patient_id = ? ORDER BY session_number, assessment_id",
                (patient_id,),
            ).fetchall()
        ]
    finally:
        conn.close()
    return profile, assessments


def _workbook_overlay() -> ExostimSourceStatusOverlay | None:
    if DEFAULT_EXOSTIM_WORKBOOK.is_file():
        return ExostimSourceStatusOverlay.from_workbook(DEFAULT_EXOSTIM_WORKBOOK)
    return None


def test_deterministic_and_inputs_not_mutated() -> None:
    profile, assessments = _load_patient_ro("SIM_P016")
    p_orig = copy.deepcopy(profile)
    a_orig = copy.deepcopy(assessments)

    first = analyze_patient_context(profile, assessments)
    second = analyze_patient_context(profile, assessments)

    assert first == second
    assert profile == p_orig
    assert assessments == a_orig


def test_patient_isolation_rejects_mixed_ids_and_ignores_other_patients() -> None:
    profile, assessments = _load_patient_ro("SIM_P016")
    other_profile, other_assessments = _load_patient_ro("EXOSTIM_S01")

    mixed = assessments + [other_assessments[0]]
    with pytest.raises(PatientIsolationError):
        analyze_patient_context(profile, mixed)

    # Extra source_status entries for another patient never alter SIM_P016.
    overlay = _workbook_overlay()
    base = analyze_patient_context(profile, assessments)
    with_overlay = analyze_patient_context(profile, assessments, source_status=overlay)
    assert base == with_overlay
    assert other_profile["patient_id"] == "EXOSTIM_S01"


def test_exostim_s01_newly_completed_and_no_baseline_delta() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S01")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    newly = [i for i in result["insights"] if i["code"] == "NEWLY_COMPLETED"]
    newly_measures = {i["values"]["measure"]: i["values"] for i in newly}
    assert "walk_10m_speed_ms" in newly_measures
    assert "walk_6m_dist_m" in newly_measures
    assert "tug_sec" in newly_measures
    assert newly_measures["walk_10m_speed_ms"]["first_observed_value"] == pytest.approx(0.323)
    assert newly_measures["walk_6m_dist_m"]["first_observed_value"] == pytest.approx(83.5)
    assert newly_measures["tug_sec"]["first_observed_value"] == pytest.approx(38.0)

    # Trends for 10MWT, 6MWT, and TUG must start from interim, never from baseline non-completion.
    trends = {
        i["values"]["measure"]: i["values"]
        for i in result["insights"]
        if i["code"].startswith("TREND_")
    }
    assert trends["walk_10m_speed_ms"]["from_checkpoint"] == "interim after the stimulation phase"
    assert trends["walk_10m_speed_ms"]["before"] == pytest.approx(0.323)
    assert trends["walk_6m_dist_m"]["before"] == pytest.approx(83.5)
    assert trends["tug_sec"]["before"] == pytest.approx(38.0)


def test_missing_source_status_flags_zero_walking_without_delta() -> None:
    profile, assessments = _load_patient_ro("EXOSTIM_S01")
    result = analyze_patient_context(profile, assessments, source_status=None)

    unknown = [i for i in result["insights"] if i["code"] == "INTERPRETATION_UNKNOWN"]
    unknown_measures = {i["values"]["measure"] for i in unknown}
    assert "walk_10m_speed_ms" in unknown_measures
    assert "walk_6m_dist_m" in unknown_measures

    # Without source_status, baseline 0.0 is excluded, so 10MWT/6MWT trends do not use 0.0.
    for ins in result["insights"]:
        if ins["code"].startswith("TREND_") and ins["values"]["measure"] in {
            "walk_10m_speed_ms",
            "walk_6m_dist_m",
        }:
            assert ins["values"]["before"] > 0.0


def test_exostim_s03_carry_forward_not_counted_as_new_observation() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S03")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    lrcf = [i for i in result["insights"] if i["code"] == "CARRY_FORWARD_EXCLUDED"]
    assert len(lrcf) >= 4
    assert result["measure_summaries"]["lems"]["observed_checkpoints"] == 2
    assert any(
        i["code"] == "SHORT_HISTORY" and i["values"]["measure"] == "lems"
        for i in result["insights"]
    )


def test_real_patients_provenance_schema_and_time_since_injury_rules() -> None:
    overlay = _workbook_overlay()
    rules = json.loads(DEFAULT_CONTEXT_RULES_PATH.read_text(encoding="utf-8"))
    assert rules["time_since_injury"]["early_window_days"] is None
    assert rules["time_since_injury"]["late_window_days"] is None

    for pid, expected_prov in (
        ("EXOSTIM_S01", "measured"),
        ("EXOSTIM_S03", "measured"),
        ("EXOSTIM_S04", "measured"),
        ("SIM_P016", "simulated"),
    ):
        profile, assessments = _load_patient_ro(pid)
        result = analyze_patient_context(profile, assessments, source_status=overlay)

        assert result["provenance"] == expected_prov
        assert "Not validated against held-out observations." in result["limitations"]
        assert "No treatment effect estimated." in result["limitations"]
        assert "Safety filtering belongs to AI 4." in result["limitations"]
        assert any(i["code"] == "NO_DEVICE_TELEMETRY" for i in result["insights"])

        tsi = [i for i in result["insights"] if i["code"] == "TIME_SINCE_INJURY_RECORDED"]
        assert len(tsi) == 1
        assert tsi[0]["values"]["status"] == "time since injury recorded"
        serialized = json.dumps(result).lower()
        assert "early_window" not in serialized
        assert "late_window" not in serialized

        for ins in result["insights"]:
            assert REQUIRED_INSIGHT_KEYS.issubset(ins.keys())
            assert ins["severity"] in {"info", "note", "caution"}
            assert ins["provenance"] in VALID_PROVENANCES
            if ins.get("unverified"):
                assert ins["provenance"] == "calculated"


def test_ceiling_discordance_and_forecast_scale_flag() -> None:
    profile = {
        "patient_id": "SYNTH_CTX_01",
        "provenance": "simulated",
        "ais_grade": "D",
        "injury_level": "C6",
        "age": 40,
        "time_since_onset_days": 120,
    }
    assessments = [
        {
            "patient_id": "SYNTH_CTX_01",
            "assessment_id": "A1",
            "assessment_stage": "baseline",
            "lems": 38.0,
            "walk_10m_speed_ms": 0.40,
            "walk_6m_dist_m": 120.0,
            "wisci_ii": 15,
            "scim_iii": 85.0,
        },
        {
            "patient_id": "SYNTH_CTX_01",
            "assessment_id": "A2",
            "assessment_stage": "followup",
            "lems": 46.0,
            "walk_10m_speed_ms": 0.42,
            "walk_6m_dist_m": 125.0,
            "wisci_ii": 19,
            "scim_iii": 92.0,
        },
    ]
    forecast_summary = {
        "method": "prototype_assumption",
        "status": "available_simulated_demo_only",
        "provenance": "simulated",
        "outcomes": [
            {"outcome": "lems", "forecast": {"mean": 55.0, "ci_lower_80": 44.0, "ci_upper_80": 60.0}}
        ],
    }

    result = analyze_patient_context(
        profile, assessments, forecast_summary=forecast_summary
    )
    codes = {i["code"] for i in result["insights"]}
    assert "CEILING_PROXIMITY" in codes
    assert "DISCORDANT_DOMAINS" in codes
    assert "FORECAST_OUTSIDE_SCALE" in codes
    for ins in result["insights"]:
        if ins["code"] in {"CEILING_PROXIMITY", "DISCORDANT_DOMAINS", "SHORT_HISTORY"}:
            assert ins["provenance"] == "calculated"
            assert ins["unverified"] is True
