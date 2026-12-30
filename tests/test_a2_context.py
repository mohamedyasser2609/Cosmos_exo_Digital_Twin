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
VALID_VERIFICATION_STATUSES = {
    "repo_sourced_not_independently_verified",
    "no_citation_in_repo",
}
REQUIRED_INSIGHT_KEYS = {
    "insight_id",
    "domain",
    "severity",
    "values",
    "provenance",
    "rule_source",
    "code",
    "verification_status",
    "unverified",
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

    overlay = _workbook_overlay()
    base = analyze_patient_context(profile, assessments)
    with_overlay = analyze_patient_context(profile, assessments, source_status=overlay)
    assert base == with_overlay
    assert other_profile["patient_id"] == "EXOSTIM_S01"


def test_exostim_s01_separate_windows_and_became_able_to_complete() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S01")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    # Window 1 (first_vs_last): non-completion -> valid emits BECAME_ABLE_TO_COMPLETE
    became_able = [i for i in result["insights"] if i["code"] == "BECAME_ABLE_TO_COMPLETE"]
    assert {i["values"]["measure"] for i in became_able} == {
        "walk_10m_speed_ms",
        "walk_6m_dist_m",
        "tug_sec",
    }
    assert all(i["values"]["window"] == "first_vs_last" for i in became_able)
    assert all(i["values"]["status"] == "became able to complete" for i in became_able)

    # Window 2 (interim_vs_last): separately labelled interim -> followup trends
    interim_trends = {
        i["values"]["measure"]: i["values"]
        for i in result["insights"]
        if i["code"].startswith("TREND_") and i["values"].get("window") == "interim_vs_last"
    }
    assert interim_trends["walk_10m_speed_ms"]["before"] == pytest.approx(0.323)
    assert interim_trends["walk_6m_dist_m"]["before"] == pytest.approx(83.5)
    assert interim_trends["tug_sec"]["before"] == pytest.approx(38.0)

    # Discordance only evaluated within the same window:
    # first_vs_last has all walking tests became able to complete (no disagree);
    # interim_vs_last has 10MWT meaningful vs 6MWT not_meaningful.
    disc = [i for i in result["insights"] if i["domain"] == "discordance"]
    assert len(disc) == 1
    assert disc[0]["code"] == "WALKING_MEASURES_DISAGREE"
    assert disc[0]["values"]["window"] == "interim_vs_last"


def test_exostim_s04_rounding_0_4_to_0_5_meets_0_10_threshold() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S04")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    s04_interim_10m = result["measure_summaries"]["walk_10m_speed_ms"]["windows"]["interim_vs_last"]
    assert s04_interim_10m["trend_status"] == "meaningful_improvement"
    assert s04_interim_10m["values"]["delta"] == pytest.approx(0.1)
    assert s04_interim_10m["values"]["meaningful_change"] is True


def test_exostim_s15_still_unable_to_complete_and_discordant() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S15")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    still_unable = [i for i in result["insights"] if i["code"] == "STILL_UNABLE_TO_COMPLETE"]
    assert len(still_unable) == 6  # 3 measures x 2 windows
    assert all(i["values"]["status"] == "still unable to complete" for i in still_unable)

    disc_codes = {
        (i["code"], i["values"]["window"])
        for i in result["insights"]
        if i["domain"] == "discordance"
    }
    assert ("STRENGTH_WALKING_DISCORDANT", "first_vs_last") in disc_codes
    assert ("STRENGTH_WALKING_DISCORDANT", "interim_vs_last") in disc_codes


def test_missing_source_status_flags_zero_walking_without_delta() -> None:
    profile, assessments = _load_patient_ro("EXOSTIM_S01")
    result = analyze_patient_context(profile, assessments, source_status=None)

    unknown = [i for i in result["insights"] if i["code"] == "INTERPRETATION_UNKNOWN"]
    assert {"walk_10m_speed_ms", "walk_6m_dist_m"}.issubset(
        {i["values"]["measure"] for i in unknown}
    )

    for ins in result["insights"]:
        if ins["code"].startswith("TREND_") and ins["values"]["measure"] in {
            "walk_10m_speed_ms",
            "walk_6m_dist_m",
        }:
            assert ins["values"]["before"] > 0.0


def test_exostim_s03_carry_forward_not_counted_as_real_assessment() -> None:
    overlay = _workbook_overlay()
    if overlay is None:
        pytest.skip("EXOSTIM workbook not present")

    profile, assessments = _load_patient_ro("EXOSTIM_S03")
    result = analyze_patient_context(profile, assessments, source_status=overlay)

    lrcf = [i for i in result["insights"] if i["code"] == "CARRY_FORWARD_EXCLUDED"]
    assert len(lrcf) >= 4
    # Follow-up is carry-forward, so interim_vs_last must not be emitted.
    assert "interim_vs_last" not in result["measure_summaries"]["lems"]["windows"]
    assert result["measure_summaries"]["lems"]["windows"]["first_vs_last"]["to_checkpoint"] == (
        "interim after the stimulation phase"
    )


def test_walking_not_assessable_when_no_walking_data() -> None:
    profile = {"patient_id": "TEST_NO_WALK", "provenance": "simulated"}
    assessments = [
        {"patient_id": "TEST_NO_WALK", "assessment_id": "A1", "assessment_stage": "baseline", "lems": 20.0},
        {"patient_id": "TEST_NO_WALK", "assessment_id": "A2", "assessment_stage": "followup", "lems": 28.0},
    ]
    result = analyze_patient_context(profile, assessments)
    codes = {i["code"] for i in result["insights"]}
    assert "WALKING_NOT_ASSESSABLE" in codes
    assert "STRENGTH_WALKING_DISCORDANT" not in codes


def test_checkpoint_labels_protocol_and_sim_p016_below_threshold_note() -> None:
    overlay = _workbook_overlay()
    s01_p, s01_a = _load_patient_ro("EXOSTIM_S01")
    s01_res = analyze_patient_context(s01_p, s01_a, source_status=overlay)
    assert s01_res["checkpoints"]["baseline"] == "baseline"
    assert s01_res["checkpoints"]["interim"] == "interim after the stimulation phase"
    assert s01_res["checkpoints"]["followup"] == "follow-up 1 to 3 days after session 40"

    sim_p, sim_a = _load_patient_ro("SIM_P016")
    sim_res = analyze_patient_context(sim_p, sim_a)
    assert "session 40" not in json.dumps(sim_res).lower()
    assert sim_res["checkpoints"]["baseline"] == "first assessment (session 1)"
    assert sim_res["checkpoints"]["interim"] == "second assessment (session 8)"
    assert sim_res["checkpoints"]["followup"] == "last assessment (session 16)"

    disc_codes = {i["code"] for i in sim_res["insights"] if i["domain"] == "discordance"}
    assert "STRENGTH_MEETS_THRESHOLD_WALKING_BELOW_OR_UNTHRESHOLDED" in disc_codes
    assert "STRENGTH_WALKING_DISCORDANT" not in disc_codes


def test_telemetry_three_states_with_synthetic_profiles() -> None:
    assessments = [
        {"patient_id": "TEST_TELEM_01", "assessment_id": "A1", "assessment_stage": "baseline", "lems": 25.0},
        {"patient_id": "TEST_TELEM_01", "assessment_id": "A2", "assessment_stage": "followup", "lems": 30.0},
    ]

    res_no = analyze_patient_context(
        {"patient_id": "TEST_TELEM_01", "provenance": "simulated", "has_device_telemetry": False},
        assessments,
    )
    telem_no = [i for i in res_no["insights"] if i["domain"] == "telemetry"][0]
    assert telem_no["code"] == "NO_DEVICE_TELEMETRY"
    assert telem_no["provenance"] == "calculated"

    res_yes = analyze_patient_context(
        {"patient_id": "TEST_TELEM_01", "provenance": "simulated", "telemetry_count": 5},
        assessments,
    )
    telem_yes = [i for i in res_yes["insights"] if i["domain"] == "telemetry"][0]
    assert telem_yes["code"] == "HAS_DEVICE_TELEMETRY"
    assert telem_yes["provenance"] == "calculated"

    res_unset = analyze_patient_context(
        {"patient_id": "TEST_TELEM_01", "provenance": "simulated"},
        assessments,
    )
    telem_unset = [i for i in res_unset["insights"] if i["domain"] == "telemetry"][0]
    assert telem_unset["code"] == "TELEMETRY_STATUS_NOT_PROVIDED"
    assert telem_unset["provenance"] == "calculated"


def test_real_patients_provenance_schema_and_verification_status() -> None:
    overlay = _workbook_overlay()
    rules = json.loads(DEFAULT_CONTEXT_RULES_PATH.read_text(encoding="utf-8"))
    assert rules["time_since_injury"]["early_window_days"] is None
    assert rules["time_since_injury"]["late_window_days"] is None
    assert rules["time_since_injury"]["verification_status"] == "no_citation_in_repo"
    assert rules["time_since_injury"]["unverified"] is True

    for pid, expected_prov in (
        ("EXOSTIM_S01", "measured"),
        ("EXOSTIM_S03", "measured"),
        ("EXOSTIM_S04", "measured"),
        ("EXOSTIM_S15", "measured"),
        ("SIM_P016", "simulated"),
    ):
        profile, assessments = _load_patient_ro(pid)
        result = analyze_patient_context(profile, assessments, source_status=overlay)

        assert result["provenance"] == expected_prov
        assert "Not validated against held-out observations." in result["limitations"]
        assert "No treatment effect estimated." in result["limitations"]
        assert "Safety filtering belongs to AI 4." in result["limitations"]

        for ins in result["insights"]:
            assert REQUIRED_INSIGHT_KEYS.issubset(ins.keys())
            assert ins["severity"] in {"info", "note", "caution"}
            assert ins["provenance"] in VALID_PROVENANCES
            assert ins["verification_status"] in VALID_VERIFICATION_STATUSES
            assert ins["unverified"] is True
