"""Headless Streamlit AppTest checks for M5-4 Tab 4 Hardware Health UI."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.maintenance.simulate_scenarios import (
    make_asymmetry,
    make_fatigue,
    make_normal_walk,
    make_thermal,
)


def _all_rendered_text(at: AppTest) -> str:
    """Collect visible text across Streamlit markdown, caption, metric, info, and warning blocks."""
    parts = []
    for elem in at.markdown:
        parts.append(str(elem.value))
    for elem in at.caption:
        parts.append(str(elem.value))
    for elem in at.info:
        parts.append(str(elem.value))
    for elem in at.warning:
        parts.append(str(elem.value))
    for elem in at.metric:
        parts.append(f"{elem.label}: {elem.value} {elem.delta}")
    return "\n".join(parts)


def test_gauges_render_four_gauges_for_each_scenario():
    # Verify render_joint_health_gauges renders 4 Plotly gauges without error for every scenario
    for builder_name in ("make_normal_walk", "make_asymmetry", "make_fatigue", "make_thermal"):
        script = f"""
from src.maintenance.simulate_scenarios import {builder_name}
from src.ui.tab_hardware import render_joint_health_gauges

df = {builder_name}()
render_joint_health_gauges(df, source_label="{builder_name}")
"""
        at = AppTest.from_string(script, default_timeout=30).run()
        assert not at.exception
        plotly_charts = at.get("plotly_chart")
        assert len(plotly_charts) == 4


def test_thermal_scenario_shows_critical_and_normal_shows_healthy():
    # Verify thermal scenario displays Critical and normal scenario displays Healthy
    normal_script = """
from src.maintenance.simulate_scenarios import make_normal_walk
from src.ui.tab_hardware import render_joint_health_gauges

render_joint_health_gauges(make_normal_walk(), source_label="normal")
"""
    at_norm = AppTest.from_string(normal_script, default_timeout=30).run()
    assert not at_norm.exception
    assert "Healthy" in _all_rendered_text(at_norm)
    assert "All four joints share one device-level telemetry stream" in _all_rendered_text(at_norm)
    assert "Vibration is not measured in gait telemetry" in _all_rendered_text(at_norm)
    assert "not clinically validated" in _all_rendered_text(at_norm)

    thermal_script = """
from src.maintenance.simulate_scenarios import make_thermal
from src.ui.tab_hardware import render_joint_health_gauges

render_joint_health_gauges(make_thermal(), source_label="thermal")
"""
    at_therm = AppTest.from_string(thermal_script, default_timeout=30).run()
    assert not at_therm.exception
    therm_text = _all_rendered_text(at_therm)
    assert "Critical" in therm_text
    assert "Safety ceiling applied" in therm_text


def test_cwru_card_shows_both_macro_f1_numbers_and_all_three_caveats():
    # Verify render_cwru_card shows Split (a) & (b) Macro-F1 read from JSON, badge, and all 3 caveats
    import json
    from src.maintenance.bearing_classifier import METRICS_OUT_PATH

    metrics = json.loads(METRICS_OUT_PATH.read_text(encoding="utf-8"))
    script = """
from src.ui.tab_hardware import render_cwru_card

render_cwru_card()
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception
    text = _all_rendered_text(at)
    assert "OFFLINE INDUSTRIAL BENCHMARK - NOT COSMOS OEM VALIDATION" in text
    assert f"{metrics['split_a']['macro_f1']:.4f}" in text
    assert f"{metrics['split_b']['macro_f1']:.4f}" in text
    assert "Normal class has only 4 files" in text
    assert "0.014 in" in text
    assert f"{metrics['split_b']['per_class']['IR']['f1']:.4f}" in text
    assert "public bearing test rig, not COSMOS hardware" in text


def test_cwru_card_handles_missing_metrics_file_without_crashing(tmp_path: Path):
    # Verify a missing cwru_metrics.json shows a clear notice and does not raise an exception
    missing = tmp_path / "does_not_exist.json"
    script = f"""
from pathlib import Path
from src.ui.tab_hardware import render_cwru_card

render_cwru_card(Path(r"{missing}"))
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception
    assert "metrics not found" in _all_rendered_text(at).lower()


def test_tab_hardware_no_patient_telemetry_shows_notice_and_simulated_badge():
    # Verify empty patient_telemetry shows the notice, SIMULATED PROTOTYPE BENCH badges, and no crash on None hours
    script = """
from src.maintenance.simulate_scenarios import make_normal_walk
from src.ui.tab_hardware import render_tab_hardware

bundle = {
    "patient_id": "EXOSTIM_S01",
    "profile": {"provenance": "measured"},
    "patient_telemetry": [],
}
proto_telem = {
    "provenance": "simulated",
    "by_session": {
        "SIM_P001_S01": make_normal_walk().to_dict(orient="records"),
    },
}
maint_events = [
    {"operating_hours": None, "motor_temp_c": None},
    {"operating_hours": 0.0, "motor_temp_c": 41.2},
    {"operating_hours": 100.0, "motor_temp_c": 42.5},
]
render_tab_hardware(bundle=bundle, proto_telem=proto_telem, maint_events=maint_events)
"""
    at = AppTest.from_string(script, default_timeout=30).run()
    assert not at.exception
    text = _all_rendered_text(at)
    assert "No 50 Hz actuator log is recorded for this patient." in text
    assert "not patient-recorded data" in text
    assert text.count("SIMULATED PROTOTYPE BENCH") >= 2

    # Check both Prototype sessions and M5-1 scenarios appear in the selectbox
    assert len(at.selectbox) == 1
    assert len(at.selectbox[0].options) == 5

    # Preview script should also execute cleanly end-to-end
    preview_path = Path(__file__).resolve().parent.parent / "scripts" / "preview_tab_hardware.py"
    at_preview = AppTest.from_file(preview_path, default_timeout=30).run()
    assert not at_preview.exception


def test_gauges_error_code_caption_and_normal_caption_unchanged():
    # Verify active error code replaces Curr 0% with explanatory caption while normal keeps Curr 100%
    err_script = """
from src.maintenance.simulate_scenarios import make_normal_walk
from src.ui.tab_hardware import render_joint_health_gauges

df = make_normal_walk().copy()
df.loc[df.index[-1], "error_code"] = "WARN_THERMAL_DRIFT"
render_joint_health_gauges(df, source_label="warn_test")
"""
    at_err = AppTest.from_string(err_script, default_timeout=30).run()
    assert not at_err.exception
    err_text = _all_rendered_text(at_err)
    assert "Current: not scored (error code active: WARN_THERMAL_DRIFT)" in err_text
    assert "An active hardware error code caps the joint health score." in err_text
    assert "Curr 0%" not in err_text

    # Normal scenario must keep the exact existing caption
    norm_script = """
from src.maintenance.simulate_scenarios import make_normal_walk
from src.ui.tab_hardware import render_joint_health_gauges

render_joint_health_gauges(make_normal_walk(), source_label="norm_test")
"""
    at_norm = AppTest.from_string(norm_script, default_timeout=30).run()
    assert not at_norm.exception
    norm_text = _all_rendered_text(at_norm)
    assert "Curr 100%" in norm_text
    assert "Current: not scored" not in norm_text
    assert "An active hardware error code caps the joint health score." not in norm_text
