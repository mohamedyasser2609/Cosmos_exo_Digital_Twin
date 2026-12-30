"""
M5-4 · Tab 4 Hardware Health & Predictive Maintenance UI (`AI 3`).

Self-contained Streamlit module that renders:
  1. Four 0-100% joint health gauges (hip_l, hip_r, knee_l, knee_r) via motor_health.py
  2. 50 Hz motor temperature & current traces with SIMULATED DEMO THRESHOLD limit lines
  3. Optional 0-600 h bench degradation trace (ignoring rows with operating_hours=None)
  4. CWRU bearing benchmark card from models/cwru_metrics.json

Never imports src/ui/app.py or src/ui/data_access.py so it stays decoupled and safe
to develop and test before branch integration.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Mapping

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yaml

from src.maintenance.motor_health import JOINT_NAMES, score_joint_health

# Project paths for config, simulated scenarios, and CWRU benchmark metrics
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_LIMITS_PATH = PROJECT_ROOT / "config" / "device_limits.yaml"
DEFAULT_SCENARIOS_DIR = PROJECT_ROOT / "data" / "simulated" / "scenarios"
DEFAULT_CWRU_METRICS_PATH = PROJECT_ROOT / "models" / "cwru_metrics.json"

SCENARIO_NAMES = ("normal", "asymmetry", "fatigue", "thermal")
JOINT_DISPLAY_NAMES = {
    "hip_l": "Left Hip",
    "hip_r": "Right Hip",
    "knee_l": "Left Knee",
    "knee_r": "Right Knee",
}

# Local provenance pill colors matching the UI style guide (no import from app.py)
PROVENANCE_STYLES: dict[str, tuple[str, str, str]] = {
    "measured": ("MEASURED", "#065F46", "#D1FAE5"),
    "simulated": ("SIMULATED", "#92400E", "#FEF3C7"),
    "calculated": ("CALCULATED", "#1E40AF", "#DBEAFE"),
    "published_aggregate": ("PUBLISHED AGGREGATE", "#5B21B6", "#EDE9FE"),
    "simulated_demo_threshold": ("SIMULATED DEMO THRESHOLD", "#92400E", "#FEF3C7"),
    "simulated_hw_limit": ("SIMULATED HW LIMIT", "#991B1B", "#FEE2E2"),
}


def provenance_badge_html(provenance: str, custom_label: str | None = None) -> str:
    """Return an inline HTML pill badge for data/threshold provenance."""
    # Map the provenance key to label + colors with a safe neutral fallback
    key = (provenance or "simulated").strip().lower()
    label, fg, bg = PROVENANCE_STYLES.get(key, (key.upper(), "#1F2937", "#E5E7EB"))
    if custom_label:
        label = custom_label
    return (
        f"<span style='display:inline-block;padding:2px 10px;border-radius:999px;"
        f"font-size:0.75rem;font-weight:700;letter-spacing:0.04em;"
        f"color:{fg};background-color:{bg};border:1px solid {fg}33;'>"
        f"{html.escape(label)}</span>"
    )


def _load_limits(limits: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return limits dict if given, otherwise load config/device_limits.yaml."""
    # Avoid hardcoding limits when caller omits the limits dictionary
    if limits is not None:
        return dict(limits)
    return yaml.safe_load(DEFAULT_LIMITS_PATH.read_text(encoding="utf-8"))


def _load_scenario_csvs(scenarios_dir: Path = DEFAULT_SCENARIOS_DIR) -> dict[str, pd.DataFrame]:
    """Load the four M5-1 scenario CSVs if present on disk."""
    # Read each scenario CSV cleanly in fixed order
    loaded: dict[str, pd.DataFrame] = {}
    for name in SCENARIO_NAMES:
        csv_path = scenarios_dir / f"{name}.csv"
        if csv_path.is_file():
            loaded[name] = pd.read_csv(csv_path)
    return loaded


def _tier_bar_color(status: str) -> str:
    """Map joint health status tier to a bar color matching 0-40/40-75/75-100 bands."""
    if status == "Healthy":
        return "#16A34A"
    if status == "Inspect":
        return "#D97706"
    return "#DC2626"


def render_joint_health_gauges(
    telemetry_df: pd.DataFrame,
    limits: Mapping[str, Any] | None = None,
    source_label: str = "",
) -> dict[str, dict[str, Any]]:
    """Render 4 Plotly joint health gauges (hip_l, hip_r, knee_l, knee_r) and return scores."""
    # Score all four joints using M5-3 motor_health.py (loads defaults if needed)
    _ = _load_limits(limits)
    scores = score_joint_health(telemetry_df)

    # Show section heading and optional source label
    st.markdown("#### Joint Health Gauges (`0–100%` · `M5-3`)")
    if source_label:
        st.caption(f"Telemetry source: {source_label}")

    # Render four side-by-side Plotly Indicator gauges with 0-40 red, 40-75 amber, 75-100 green
    cols = st.columns(4)
    for idx, joint in enumerate(JOINT_NAMES):
        j_info = scores[joint]
        score_val = float(j_info["score"])
        status = str(j_info["status"])
        title_label = f"{JOINT_DISPLAY_NAMES[joint]} ({status})"

        fig = go.Figure(
            go.Indicator(
                mode="gauge+number",
                value=score_val,
                number={"suffix": "%", "valueformat": ".1f", "font": {"color": "#E6EFEA"}},
                title={"text": title_label, "font": {"size": 14, "color": "#CFE0D7"}},
                gauge={
                    "axis": {"range": [0, 100], "tickwidth": 1, "tickcolor": "#6D8377"},
                    "bar": {"color": _tier_bar_color(status)},
                    "steps": [
                        {"range": [0, 40], "color": "rgba(239, 68, 68, 0.22)"},
                        {"range": [40, 75], "color": "rgba(245, 158, 11, 0.22)"},
                        {"range": [75, 100], "color": "rgba(16, 185, 129, 0.22)"},
                    ],
                    "threshold": {
                        "line": {"color": "#EF4444", "width": 2},
                        "thickness": 0.75,
                        "value": 40,
                    },
                },
            )
        )
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=225,
            margin={"l": 18, "r": 18, "t": 48, "b": 10},
        )
        with cols[idx]:
            st.plotly_chart(fig, width="stretch", key=f"gauge_{joint}_{source_label}")
            err_codes = j_info.get("unsafe_error_codes") or []
            if err_codes:
                curr_text = f"Current: not scored (error code active: {', '.join(err_codes)})"
            else:
                curr_text = f"Curr {j_info['current_pct']:.0f}%"
            st.caption(
                f"{joint}: **{status}** · Wear {j_info['wear_pct']:.0f}% | "
                f"Temp {j_info['thermal_pct']:.0f}% | {curr_text}"
            )

    # Display clear honesty captions about shared telemetry, vibration imputation, and ceiling
    first_joint = scores[JOINT_NAMES[0]]
    any_error_codes = any(bool(scores[j].get("unsafe_error_codes")) for j in JOINT_NAMES)
    st.caption("All four joints share one device-level telemetry stream, so the scores are identical.")
    if any_error_codes:
        st.caption("An active hardware error code caps the joint health score.")
    if first_joint.get("vibration_imputed"):
        st.caption(
            "Vibration is not measured in gait telemetry; the wear estimate uses temperature and current only."
        )
    if first_joint.get("safety_ceiling_applied"):
        st.warning(
            "Safety ceiling applied: peak temperature, peak current, or an active error code exceeded "
            "the configured hardware limit, capping the joint health score in Critical."
        )
    st.caption(
        "Note: This joint health score is a demo heuristic, calibrated on simulated bench data and not clinically validated."
    )

    return scores


def render_cwru_card(metrics_path: Path | str | None = None) -> None:
    """Render the CWRU bearing vibration benchmark card from models/cwru_metrics.json."""
    # Resolve default metrics JSON path when caller omits it
    path = Path(metrics_path) if metrics_path is not None else DEFAULT_CWRU_METRICS_PATH

    st.markdown("#### CWRU Bearing Vibration Benchmark (`M5-2`)")
    st.markdown(
        provenance_badge_html("measured", "TRANSFERABLE BENCHMARK - NOT COSMOS OEM VALIDATION"),
        unsafe_allow_html=True,
    )

    # Handle missing metrics file gracefully without crashing the dashboard
    if not path.is_file():
        st.warning(f"CWRU metrics not found at `{path}`. Run `src/maintenance/bearing_classifier.py` first.")
        return

    metrics = json.loads(path.read_text(encoding="utf-8"))
    split_a = metrics.get("split_a", {})
    split_b = metrics.get("split_b", {})
    f1_a = float(split_a.get("macro_f1", 0.0))
    f1_b = float(split_b.get("macro_f1", 0.0))

    # Show Split (a) and Split (b) Macro-F1 side by side
    col_a, col_b = st.columns(2)
    col_a.metric(
        "Split (a) Macro-F1 (80/20 File Split)",
        f"{f1_a:.4f}",
        f"{split_a.get('test_files_total', '—')} test files / {split_a.get('test_windows_total', '—')} windows",
    )
    col_b.metric(
        "Split (b) Macro-F1 (Unseen 0.014 in Fault)",
        f"{f1_b:.4f}",
        f"{split_b.get('test_files_total', '—')} test files / {split_b.get('test_windows_total', '—')} windows",
    )

    # List the three mandatory interpretation caveats explicitly
    st.markdown(
        "- **(i)** The Normal class has only 4 files, so it was tested on a single file.\n"
        "- **(ii)** Split (b) holds out fault size 0.014 in, and inner-race F1 there is 0.00.\n"
        "- **(iii)** The benchmark is a public bearing test rig, not COSMOS hardware."
    )


def render_tab_hardware(
    bundle: Mapping[str, Any] | None = None,
    limits: Mapping[str, Any] | None = None,
    proto_telem: Mapping[str, Any] | None = None,
    maint_events: list[Mapping[str, Any]] | None = None,
) -> None:
    """Render Tab 4 (Exoskeleton Hardware Health) compatible with Hany's app.py."""
    # Load limits dynamically from config/device_limits.yaml when not passed by caller
    cfg = _load_limits(limits)
    hw_cfg = cfg.get("hardware_limits", {})
    hw_prov = cfg.get("metadata", {}).get("hardware_threshold_provenance", "simulated_demo_threshold")
    temp_limit = float(hw_cfg.get("motor_temp_max_c", 65.0))
    curr_limit = float(hw_cfg.get("motor_current_peak_a", 12.0))

    st.subheader("Exoskeleton Hardware Health & Predictive Maintenance (`AI 3`)")
    st.markdown(
        f"Configured Limits (`config/device_limits.yaml`): "
        f"`motor_temp_max_c = {temp_limit:.1f} °C` · `motor_current_peak_a = {curr_limit:.1f} A` "
        f"{provenance_badge_html(hw_prov)}",
        unsafe_allow_html=True,
    )

    # Use the selected patient's own 50 Hz telemetry if available; otherwise offer simulated bouts
    patient_telem = list((bundle or {}).get("patient_telemetry") or [])
    if patient_telem:
        patient_id = (bundle or {}).get("patient_id", "Selected Patient")
        pat_prov = (
            (bundle or {}).get("profile", {}).get("provenance")
            or patient_telem[0].get("provenance", "simulated")
        )
        st.markdown(
            f"Showing recorded 50 Hz telemetry for **{patient_id}** {provenance_badge_html(str(pat_prov))}",
            unsafe_allow_html=True,
        )
        df_hw = pd.DataFrame(patient_telem)
        source_label = f"Patient {patient_id}"
    else:
        # Clearly state when no 50 Hz telemetry belongs to this patient
        st.info("No 50 Hz actuator log is recorded for this patient.")

        # Build grouped options: Prototype sessions first (if given), then M5-1 scenarios
        option_entries: list[tuple[str, str, pd.DataFrame]] = []
        by_session = (proto_telem or {}).get("by_session") or {}
        for sid, rows in by_session.items():
            if rows:
                df_proto = pd.DataFrame(rows)
                peak_t = float(df_proto["motor_temp_c"].max())
                label = f"Prototype sessions · {sid} ({len(df_proto)} rows, peak {peak_t:.1f} °C)"
                option_entries.append((f"proto::{sid}", label, df_proto))

        scenario_dfs = _load_scenario_csvs()
        for scen_name, df_scen in scenario_dfs.items():
            peak_t = float(df_scen["motor_temp_c"].max())
            label = f"M5-1 scenarios · {scen_name} ({len(df_scen)} rows, peak {peak_t:.1f} °C)"
            option_entries.append((f"scenario::{scen_name}", label, df_scen))

        if not option_entries:
            st.warning("No prototype sessions or M5-1 scenario CSVs are available to preview.")
            render_cwru_card()
            return

        # Display available groups and let the user pick one simulated bout
        st.markdown(
            f"Previewing simulated hardware bouts (not patient-recorded data) "
            f"{provenance_badge_html('simulated', 'SIMULATED PROTOTYPE BENCH')}",
            unsafe_allow_html=True,
        )
        keys = [item[0] for item in option_entries]
        labels_by_key = {item[0]: item[1] for item in option_entries}
        dfs_by_key = {item[0]: item[2] for item in option_entries}

        chosen_key = st.selectbox(
            "Select simulated telemetry bout (Prototype sessions / M5-1 scenarios)",
            options=keys,
            format_func=lambda k: labels_by_key[k],
            key="tab4_hw_bout_selector",
        )
        df_hw = dfs_by_key[chosen_key]
        source_label = labels_by_key[chosen_key]

    # Render the four 0-100% joint health gauges
    render_joint_health_gauges(df_hw, limits=cfg, source_label=source_label)

    # Render 50 Hz temperature and current traces with SIMULATED DEMO THRESHOLD limit lines
    if not patient_telem:
        st.markdown(
            f"50 Hz Actuator Traces (not patient-recorded data) "
            f"{provenance_badge_html('simulated', 'SIMULATED PROTOTYPE BENCH')}",
            unsafe_allow_html=True,
        )
    col_t, col_i = st.columns(2)
    with col_t:
        fig_t = go.Figure()
        fig_t.add_trace(
            go.Scatter(
                x=df_hw["timestamp_sec"],
                y=df_hw["motor_temp_c"],
                mode="lines",
                name="Motor Temp (°C)",
                line={"color": "#DC2626"},
            )
        )
        fig_t.add_hline(
            y=temp_limit,
            line_dash="dash",
            line_color="#991B1B",
            annotation_text=f"SIMULATED DEMO THRESHOLD ({temp_limit:.1f} °C)",
        )
        fig_t.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            title="Motor Temperature Trace (50 Hz)",
            xaxis_title="Time (s)",
            yaxis_title="Temp (°C)",
            height=300,
            margin={"l": 44, "r": 20, "t": 48, "b": 40},
        )
        st.plotly_chart(fig_t, width="stretch", key="tab4_temp_trace")

    with col_i:
        fig_i = go.Figure()
        fig_i.add_trace(
            go.Scatter(
                x=df_hw["timestamp_sec"],
                y=df_hw["motor_current_a"],
                mode="lines",
                name="Motor Current (A)",
                line={"color": "#D97706"},
            )
        )
        fig_i.add_hline(
            y=curr_limit,
            line_dash="dash",
            line_color="#92400E",
            annotation_text=f"SIMULATED DEMO THRESHOLD ({curr_limit:.1f} A)",
        )
        fig_i.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            title="Motor Current Trace (50 Hz)",
            xaxis_title="Time (s)",
            yaxis_title="Current (A)",
            height=300,
            margin={"l": 44, "r": 20, "t": 48, "b": 40},
        )
        st.plotly_chart(fig_i, width="stretch", key="tab4_current_trace")

    # Plot bench actuator degradation if maint_events has rows with numeric operating_hours
    if maint_events:
        df_m = pd.DataFrame(maint_events)
        if "operating_hours" in df_m.columns:
            df_m = df_m[df_m["operating_hours"].notna()].copy()
            if not df_m.empty:
                st.markdown("#### Long-Horizon Bench Degradation (`0–600 h` · `SIMULATED`)")
                fig_deg = go.Figure()
                fig_deg.add_trace(
                    go.Scatter(
                        x=df_m["operating_hours"],
                        y=df_m["motor_temp_c"],
                        mode="lines",
                        name="Motor Temp (°C)",
                        line={"color": "#EF4444"},
                    )
                )
                fig_deg.add_hline(
                    y=temp_limit,
                    line_dash="dash",
                    line_color="#991B1B",
                    annotation_text=f"SIMULATED DEMO THRESHOLD ({temp_limit:.1f} °C)",
                )
                fig_deg.update_layout(
                    template="plotly_dark",
                    paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="rgba(0,0,0,0)",
                    title="Bench Actuator Degradation Curve",
                    xaxis_title="Operating Hours (h)",
                    yaxis_title="Motor Temp (°C)",
                    height=280,
                    margin={"l": 44, "r": 20, "t": 48, "b": 40},
                )
                st.plotly_chart(fig_deg, width="stretch", key="tab4_bench_deg")

    # Render the CWRU bearing benchmark card at the bottom
    render_cwru_card()
