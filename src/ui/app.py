"""
M4-2 · 4-Tab Streamlit Clinical Cockpit for Cosmos Bionics Digital Twin (Phase 1: SCI-First).

Tabs:
  1. Overview & Safety
  2. 3D Gait & Biomechanics
  3. Recovery Forecast & Therapy Plans
  4. Exoskeleton Hardware Health

Enforces all 6 CEO rules:
  - Clinical decision-support copilot only (requires_clinician_signoff = True)
  - 0.000% cross-patient learning (single-patient isolated SQLite queries)
  - 80% credible uncertainty bands + MCID thresholds (never point predictions)
  - Phase-1 SCI focus (v_sci_* views only; Phase-2 Stroke preserved untouched)
  - Explicit provenance badges (MEASURED / SIMULATED / CALCULATED / PUBLISHED_AGGREGATE)
    and biomechanical separation (robot_* vs anatomical_* joint angles)
  - 100% offline execution (zero CDN links)
"""




from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repo root
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

    
import html
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.ui.data_access import (
    SHOWCASE_PATIENT_LABELS,
    compute_day1_prior_bands,
    compute_mcid_deltas,
    list_active_sci_patients,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
    load_sci_priors,
    load_single_sci_patient_bundle,
)

PROVENANCE_STYLES: dict[str, tuple[str, str, str]] = {
    "measured": ("MEASURED", "#065F46", "#D1FAE5"),
    "simulated": ("SIMULATED", "#92400E", "#FEF3C7"),
    "calculated": ("CALCULATED", "#1E40AF", "#DBEAFE"),
    "published_aggregate": ("PUBLISHED AGGREGATE", "#5B21B6", "#EDE9FE"),
    "simulated_demo_threshold": ("SIMULATED DEMO THRESHOLD", "#92400E", "#FEF3C7"),
    "simulated_hw_limit": ("SIMULATED HW LIMIT", "#991B1B", "#FEE2E2"),
    "clinical_rule": ("CLINICAL RULE", "#1E40AF", "#DBEAFE"),
}


def provenance_badge_html(provenance: str, custom_label: str | None = None) -> str:
    """Return an inline HTML provenance pill with zero external CSS/font links."""
    key = (provenance or "measured").strip().lower()
    label, fg, bg = PROVENANCE_STYLES.get(key, (key.upper(), "#1F2937", "#E5E7EB"))
    if custom_label:
        label = custom_label
    return (
        f"<span style='display:inline-block;padding:2px 10px;border-radius:999px;"
        f"font-size:0.75rem;font-weight:700;letter-spacing:0.04em;"
        f"color:{fg};background-color:{bg};border:1px solid {fg}33;'>"
        f"{html.escape(label)}</span>"
    )


def _inject_local_css() -> None:
    st.markdown(
        """
        <style>
        .cosmos-banner {
            padding: 14px 18px;
            border-radius: 10px;
            border: 1px solid #CBD5E1;
            background: linear-gradient(135deg, #F8FAFC 0%, #EFF6FF 100%);
            margin-bottom: 14px;
        }
        .cosmos-card {
            padding: 12px 16px;
            border-radius: 8px;
            border: 1px solid #E2E8F0;
            background-color: #FFFFFF;
            margin-bottom: 10px;
        }
        .cosmos-disclaimer {
            padding: 10px 14px;
            border-radius: 8px;
            border-left: 4px solid #0284C7;
            background-color: #F0F9FF;
            font-size: 0.9rem;
            margin-bottom: 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def _fmt(val: Any, decimals: int = 2) -> str:
    if val is None or val == "":
        return "—"
    try:
        f = float(val)
        if decimals == 0:
            return f"{int(round(f))}"
        return f"{f:.{decimals}f}"
    except (TypeError, ValueError):
        return str(val)


def _render_sidebar(patients: list[dict[str, Any]]) -> str:
    st.sidebar.title("Cosmos Bionics Digital Twin")
    st.sidebar.markdown(
        f"{provenance_badge_html('published_aggregate', 'PHASE 1 · SCI-FIRST')} "
        f"{provenance_badge_html('measured', '100% OFFLINE')}",
        unsafe_allow_html=True,
    )
    st.sidebar.caption(
        "Phase-2 Stroke datasets remain preserved untouched on disk and excluded from Phase-1 runtime."
    )
    st.sidebar.divider()

    st.sidebar.subheader("Patient Selector (Isolated N=1)")
    showcase_only = st.sidebar.checkbox("Prioritize 4 Showcase SCI Cases", value=True)
    if showcase_only:
        filtered = [p for p in patients if p["patient_id"] in SHOWCASE_PATIENT_LABELS]
        if not filtered:
            filtered = patients
    else:
        filtered = patients

    options = [p["patient_id"] for p in filtered]

    def _format_option(pid: str) -> str:
        if pid in SHOWCASE_PATIENT_LABELS:
            return SHOWCASE_PATIENT_LABELS[pid]
        match = next((p for p in filtered if p["patient_id"] == pid), {})
        prov = str(match.get("provenance", "")).upper()
        lvl = match.get("injury_level") or "—"
        ais = match.get("ais_grade") or "—"
        return f"{pid} · {lvl} AIS {ais} ({prov})"

    selected_id = st.sidebar.selectbox(
        "Active SCI Patient",
        options=options,
        index=0,
        format_func=_format_option,
    )

    st.sidebar.info(
        "**Strict Isolation Active (`0.000%` Leakage):** Every query filters `WHERE patient_id = ?` "
        "against `v_sci_*` views. No cross-patient pooling."
    )
    st.sidebar.warning(
        "**Decision-Support Only:** All AI alerts, forecasts, and FITT options carry "
        "`requires_clinician_signoff = True`."
    )
    return selected_id


def _render_patient_header(bundle: dict[str, Any]) -> None:
    prof = bundle["profile"]
    prov = prof.get("provenance", "measured")
    t6_badge = (
        provenance_badge_html("simulated_hw_limit", "<= T6 AD VIGIL ACTIVE")
        if bundle["t6_vigil"]
        else provenance_badge_html("calculated", "BELOW T6")
    )
    st.markdown(
        f"""
        <div class="cosmos-banner">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">
                <div>
                    <h2 style="margin:0;padding:0;">{html.escape(bundle['patient_id'])} · Spinal Cord Injury (SCI)</h2>
                    <div style="color:#334155;font-size:0.92rem;margin-top:4px;">
                        Level: <strong>{html.escape(str(prof.get('injury_level') or '—'))}</strong> &nbsp;|&nbsp;
                        AIS: <strong>{html.escape(str(prof.get('ais_grade') or '—'))}</strong> &nbsp;|&nbsp;
                        Age/Sex: <strong>{html.escape(str(prof.get('age') or '—'))} / {html.escape(str(prof.get('sex') or '—'))}</strong> &nbsp;|&nbsp;
                        Onset: <strong>{html.escape(str(prof.get('time_since_onset_days') or '—'))} days</strong> &nbsp;|&nbsp;
                        Dataset: <code>{html.escape(str(prof.get('source_dataset') or '—'))}</code>
                    </div>
                </div>
                <div style="display:flex;gap:6px;align-items:center;">
                    {provenance_badge_html(prov)}
                    {t6_badge}
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_tab_overview_safety(bundle: dict[str, Any]) -> None:
    prof = bundle["profile"]
    assessments = bundle["assessments"]
    sessions = bundle["sessions"]
    alerts = bundle["alerts"]
    latest = assessments[-1] if assessments else {}
    baseline = assessments[0] if assessments else {}

    st.markdown(
        f"""
        <div class="cosmos-disclaimer">
            <strong>Clinical Decision-Support Copilot Only:</strong> Automated safety flags and outcome summaries
            require licensed physiotherapist review (<code>requires_clinician_signoff = True</code>).
            Data Provenance: {provenance_badge_html(prof.get('provenance', 'measured'))}
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Latest LEMS (0–50)", _fmt(latest.get("lems"), 0), _fmt((latest.get("lems") - baseline.get("lems")) if latest.get("lems") is not None and baseline.get("lems") is not None else None, 0))
    c2.metric("10MWT Speed (m/s)", _fmt(latest.get("walk_10m_speed_ms"), 3))
    c3.metric("6MWT Distance (m)", _fmt(latest.get("walk_6m_dist_m"), 1))
    c4.metric("WISCI-II (0–20)", _fmt(latest.get("wisci_ii"), 0))
    c5.metric("SCIM-III (0–100)", _fmt(latest.get("scim_iii"), 0))
    c6.metric("Latest MAS (0–4)", _fmt(latest.get("mas_score"), 1))

    st.subheader("Active Safety Contraindications & Clinical Flags (`AI 4`)")
    if bundle["t6_vigil"]:
        st.info(
            f"**Upper-Thoracic / Cervical Vigil (`{prof.get('injury_level')}` <= T6):** "
            "Monitor closely for Autonomic Dysreflexia (`CONTRA_05`: immediate stop if SBP rises >= 20 mmHg above baseline)."
        )

    if not alerts:
        st.success(
            "No active `CONTRA_01..05` contraindications or `FLAG_*` precautions triggered from current profile and assessments. "
            "Clinician sign-off still required before initiating exoskeleton gait training."
        )
    else:
        for alert in alerts:
            sev = str(alert.get("severity", "warning")).lower()
            box_fn = st.error if sev in ("block", "critical") else st.warning
            box_fn(
                f"**{alert['id']} — {alert['title']}** (`severity={sev.upper()}`, "
                f"`blocks_exoskeleton={alert['blocks_exoskeleton']}`, "
                f"`source={alert['source']}`, `requires_clinician_signoff={alert['requires_clinician_signoff']}`)\n\n"
                f"- **Reason:** {alert['reason']}\n"
                f"- **Recommended Action:** {alert['recommendation']}"
            )

    col_left, col_right = st.columns(2)
    with col_left:
        st.subheader(f"Clinical Assessments ({len(assessments)} rows)")
        if assessments:
            df_a = pd.DataFrame(assessments)[
                [
                    "assessment_id",
                    "session_number",
                    "assessment_stage",
                    "lems",
                    "mas_score",
                    "walk_10m_speed_ms",
                    "walk_6m_dist_m",
                    "tug_sec",
                    "wisci_ii",
                    "scim_iii",
                    "provenance",
                ]
            ]
            st.dataframe(df_a, use_container_width=True, hide_index=True)
        else:
            st.caption("No clinical assessments recorded for this patient.")

    with col_right:
        st.subheader(f"Rehabilitation Sessions ({len(sessions)} rows)")
        if sessions:
            df_s = pd.DataFrame(sessions)[
                [
                    "session_id",
                    "session_number",
                    "duration_min",
                    "therapy_type",
                    "exo_assist_pct",
                    "mean_speed_ms",
                    "adverse_events",
                    "provenance",
                ]
            ]
            st.dataframe(df_s, use_container_width=True, hide_index=True)
        else:
            st.caption("No rehabilitation sessions recorded for this patient.")

    st.subheader("Clinician Sign-Off Ledger (`doctor_reports`)")
    if bundle["doctor_reports"]:
        st.dataframe(pd.DataFrame(bundle["doctor_reports"]), use_container_width=True, hide_index=True)
    else:
        st.caption(
            "0 clinician sign-off records saved yet for this patient. "
            "Interactive Approve / Modify / Reject sign-off form connects in Week 2 (`M4-4`)."
        )


def _render_tab_gait_3d(bundle: dict[str, Any], proto_telem: dict[str, Any]) -> None:
    st.subheader("3D Exoskeleton Twin & 50 Hz Biomechanics (`AI 1`)")
    st.info(
        "**Biomechanical Honesty Rule:** Actuator angles (`robot_hip_angle_*_deg`, `robot_knee_angle_*_deg`) and "
        "`measured_motor_torque_nm` represent **exoskeleton telemetry** — never conflated with "
        "`anatomical_joint_angle` or `estimated_human_joint_torque`."
    )

    patient_telem = bundle["patient_telemetry"]
    if patient_telem:
        st.markdown(
            f"Showing patient-linked 50 Hz telemetry {provenance_badge_html(patient_telem[0].get('provenance', 'simulated'))}",
            unsafe_allow_html=True,
        )
        df_t = pd.DataFrame(patient_telem)
    else:
        st.warning(
            f"**No 50 Hz exoskeleton sensor log is attached directly to `{bundle['patient_id']}` yet.** "
            "(Real `EXOSTIM` RCT subjects record clinical Pre/Post/FU scales only; dedicated SCI 50 Hz bouts for "
            "`SIM_P016` arrive in Track 5 `M5-1`.) Below is a **Simulated Prototype Bench Preview** from "
            "`cosmos_telemetry.csv` for Week-1 UI verification."
        )
        sessions_meta = proto_telem["sessions_meta"]
        if not sessions_meta:
            st.caption("No 50 Hz prototype telemetry found in database.")
            return
        sess_ids = [m["session_id"] for m in sessions_meta]

        def _fmt_bench_sess(sid: str) -> str:
            m = next(x for x in sessions_meta if x["session_id"] == sid)
            fault = m["fault_codes"] or "Normal"
            return f"{sid} ({m['n_samples']} samples @ 50 Hz · max {m['max_temp_c']} °C · {fault})"

        chosen_sid = st.selectbox(
            "Select 50 Hz Prototype Bench Bout (SIMULATED)",
            options=sess_ids,
            format_func=_fmt_bench_sess,
            key="tab2_bench_session",
        )
        st.markdown(
            f"Provenance: {provenance_badge_html('simulated', 'SIMULATED PROTOTYPE BENCH')}",
            unsafe_allow_html=True,
        )
        df_t = pd.DataFrame(proto_telem["by_session"][chosen_sid])

    # Plot robot joint angles (distinct from anatomical angles)
    fig_angles = go.Figure()
    for col, label, color in [
        ("robot_hip_angle_l_deg", "Robot Hip L (deg)", "#0284C7"),
        ("robot_hip_angle_r_deg", "Robot Hip R (deg)", "#38BDF8"),
        ("robot_knee_angle_l_deg", "Robot Knee L (deg)", "#0D9488"),
        ("robot_knee_angle_r_deg", "Robot Knee R (deg)", "#5EEAD4"),
    ]:
        if col in df_t.columns:
            fig_angles.add_trace(
                go.Scatter(x=df_t["timestamp_sec"], y=df_t[col], mode="lines", name=label, line={"color": color})
            )
    fig_angles.update_layout(
        title="50 Hz Exoskeleton Robot Joint Angles (deg) — Actuator Frame Only",
        xaxis_title="Time (s)",
        yaxis_title="Robot Joint Angle (deg)",
        height=340,
        margin={"l": 40, "r": 20, "t": 45, "b": 40},
    )
    st.plotly_chart(fig_angles, use_container_width=True)

    col_fp, col_3d = st.columns([3, 2])
    with col_fp:
        fig_fp = go.Figure()
        fig_fp.add_trace(
            go.Scatter(
                x=df_t["timestamp_sec"],
                y=df_t["foot_pressure_l_n"],
                mode="lines",
                name="Foot Pressure L (N)",
                line={"color": "#2563EB"},
            )
        )
        fig_fp.add_trace(
            go.Scatter(
                x=df_t["timestamp_sec"],
                y=df_t["foot_pressure_r_n"],
                mode="lines",
                name="Foot Pressure R (N)",
                line={"color": "#F59E0B"},
            )
        )
        fig_fp.update_layout(
            title="Bilateral Foot-Switch Contact Force (N)",
            xaxis_title="Time (s)",
            yaxis_title="Force (N)",
            height=290,
            margin={"l": 40, "r": 20, "t": 45, "b": 40},
        )
        st.plotly_chart(fig_fp, use_container_width=True)

    with col_3d:
        try:
            from src.gait.unity_bridge import build_unity_payload
            from src.gait.mqtt_bridge import LocalLoopbackBroker, stream_payload_over_mqtt
            import threading

            unity_payload = build_unity_payload(df_t)
            jh = unity_payload.get("joint_health") or {}
            alerts = unity_payload.get("alerts") or []
            gait_s = unity_payload.get("gait_summary") or {}

            st.markdown("#### Shared Unity 3D Twin Stream (AI 1 + AI 3 + AI 4)")
            st.caption(
                f"Session `{unity_payload['session_id']}` · Provenance: `{unity_payload['provenance']}` · "
                f"Cadence: {gait_s.get('cadence_steps_min', 0):.1f} spm · Symmetry: {gait_s.get('symmetry_index', 0):.1f}%"
            )
            if jh:
                basis = jh.get("basis", "shared_device_telemetry")
                st.caption(
                    f"AI 3 Health ({basis}): Hip L {jh['hip_l']['score']:.0f}% | "
                    f"Hip R {jh['hip_r']['score']:.0f}% | Knee L {jh['knee_l']['score']:.0f}% | Knee R {jh['knee_r']['score']:.0f}%"
                )
            if alerts:
                for a in alerts[:3]:
                    st.warning(f"AI 4 [{a['severity'].upper()}] {a['id']}: {a['reason']}")
            else:
                st.success("AI 4 Safety: All parameters within demo bounds.")

            col_s1, col_s2 = st.columns(2)
            with col_s1:
                if st.button("Stream to Unity (50 Hz MQTT)", key="btn_stream_unity_mqtt"):
                    prev_stop = st.session_state.get("unity_mqtt_stop")
                    if prev_stop is not None:
                        prev_stop.set()
                    broker = st.session_state.get("unity_mqtt_broker")
                    if broker is None:
                        broker = LocalLoopbackBroker(host="127.0.0.1", port=1883)
                        try:
                            broker.start()
                        except Exception:
                            pass
                        st.session_state["unity_mqtt_broker"] = broker
                    stop_ev = threading.Event()
                    st.session_state["unity_mqtt_stop"] = stop_ev
                    threading.Thread(
                        target=stream_payload_over_mqtt,
                        args=(unity_payload,),
                        kwargs={"loop": True, "stop_event": stop_ev},
                        daemon=True,
                    ).start()
                    st.info(f"Streaming `{unity_payload['session_id']}` at 50 Hz to `127.0.0.1:1883`.")
            with col_s2:
                if st.button("Stop Unity Stream", key="btn_stop_unity_mqtt"):
                    prev_stop = st.session_state.get("unity_mqtt_stop")
                    if prev_stop is not None:
                        prev_stop.set()
                        st.session_state["unity_mqtt_stop"] = None
                    st.caption("Stream stopped.")
        except Exception as exc:
            st.warning(f"Unity shared stream unavailable: {exc}")


def _render_tab_forecast_plans(bundle: dict[str, Any], priors: dict[str, Any]) -> None:
    st.subheader("Per-Patient Recovery Trajectory, 80% Literature Ranges & Safe FITT Plans (`AI 2`)")
    st.info(
        "**Strict `N = 1` Isolation & Uncertainty Rule:** Forecasts initialize strictly from published/RCT literature priors "
        "(never other patients' trajectories) and output **80% credible intervals** + published **SCI MCID** thresholds — "
        "never single-point predictions."
    )

    assessments = bundle["assessments"]
    mcid_rows = compute_mcid_deltas(assessments)

    st.markdown("### 1. Observed Baseline → Latest Progress vs. Published SCI MCID")
    if mcid_rows:
        df_mcid = pd.DataFrame(mcid_rows)[
            ["metric", "unit", "baseline", "latest", "delta", "mcid_threshold", "meets_mcid", "provenance"]
        ]
        st.dataframe(df_mcid, use_container_width=True, hide_index=True)
    else:
        st.caption("No longitudinal assessments available for MCID comparison.")

    st.markdown("### 2. Single-Patient Longitudinal Trajectory & Day-1 80% Prior Band")
    col_ctrl1, col_ctrl2 = st.columns(2)
    with col_ctrl1:
        metric_options = {
            "lems": ("LEMS (0–50 pts)", 4.0, "pts"),
            "walk_10m_speed_ms": ("10MWT Speed (m/s)", 0.10, "m/s"),
            "walk_6m_dist_m": ("6MWT Distance (m)", 45.8, "m"),
            "wisci_ii": ("WISCI-II (0–20)", 2.0, "levels"),
            "scim_iii": ("SCIM-III (0–100)", 4.0, "pts"),
        }
        chosen_col = st.selectbox(
            "Outcome Metric",
            options=list(metric_options.keys()),
            format_func=lambda k: metric_options[k][0],
        )
    with col_ctrl2:
        chosen_arm = st.radio(
            "EXOSTIM RCT Literature Prior Arm (`PUBLISHED_AGGREGATE`)",
            options=["tscs", "sham"],
            format_func=lambda a: "Exoskeleton + tSCS (n=14)" if a == "tscs" else "Exoskeleton + Sham (n=13)",
            horizontal=True,
        )

    if assessments:
        df_a = pd.DataFrame(assessments)
        valid = df_a[df_a[chosen_col].notna()].copy()
        if not valid.empty:
            label, mcid_val, unit = metric_options[chosen_col]
            y0 = float(valid.iloc[0][chosen_col])
            x_vals = valid["session_number"].tolist()
            y_vals = valid[chosen_col].astype(float).tolist()

            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=x_vals,
                    y=y_vals,
                    mode="lines+markers",
                    name=f"{bundle['patient_id']} Observed ({bundle['profile']['provenance']})",
                    line={"color": "#0284C7", "width": 3},
                    marker={"size": 9},
                )
            )
            fig.add_hline(
                y=y0 + mcid_val,
                line_dash="dash",
                line_color="#059669",
                annotation_text=f"SCI MCID Target (+{mcid_val} {unit})",
            )
            fig.update_layout(
                title=f"{bundle['patient_id']} — {label} (Single-Patient Data Only)",
                xaxis_title="Session / Assessment Index",
                yaxis_title=label,
                height=340,
                margin={"l": 40, "r": 20, "t": 45, "b": 40},
            )
            st.plotly_chart(fig, use_container_width=True)

    prior_bands = compute_day1_prior_bands(assessments, priors, arm=chosen_arm)
    if prior_bands:
        st.markdown(
            f"**Day-1 Literature-Prior 80% Credible Ranges (`mean ± 1.28·SD`)** "
            f"{provenance_badge_html('published_aggregate')}",
            unsafe_allow_html=True,
        )
        st.dataframe(pd.DataFrame(prior_bands), use_container_width=True, hide_index=True)
        st.caption(
            "Week-2 Integration: Salma's closed-form Normal-Normal Conjugate Bayesian updater (`M2-3`) "
            "and Hany's shaded 80% fan charts (`M4-3`) will update these bands as this patient completes sessions."
        )

    st.markdown("### 3. Safety-Filtered Candidate FITT Plans (`filter_safe_plans` · `requires_clinician_signoff = True`)")
    gate = bundle["plan_gate"]
    col_allow, col_block = st.columns(2)
    with col_allow:
        st.markdown("**Allowed Plans (Pending Clinician Sign-Off)**")
        for p in gate["allowed_plans"]:
            st.success(f"**{p['name']}**\n\n{p['evidence_note']} (`requires_clinician_signoff = True`)")
    with col_block:
        st.markdown("**Blocked Plans (Safety Rule Triggered)**")
        if not gate["blocked_plans"]:
            st.caption("No candidate therapy plans are currently blocked by active safety rules.")
        else:
            for p in gate["blocked_plans"]:
                st.error(f"**{p['name']}** — Blocked by `{', '.join(p['blocked_by'])}`")


def _render_tab_hardware_health(
    bundle: dict[str, Any],
    limits: dict[str, Any],
    proto_telem: dict[str, Any],
    maint_events: list[dict[str, Any]],
) -> None:
    hw_cfg = limits.get("hardware_limits", {})
    hw_prov = limits.get("metadata", {}).get("hardware_threshold_provenance", "simulated_demo_threshold")
    temp_limit = float(hw_cfg.get("motor_temp_max_c", 65.0))
    curr_limit = float(hw_cfg.get("motor_current_peak_a", 12.0))

    st.subheader("Exoskeleton Actuator Health & Predictive Maintenance (`AI 3`)")
    st.markdown(
        f"Threshold Configuration (`config/device_limits.yaml`): "
        f"`motor_temp_max_c = {temp_limit:.1f} °C` · `motor_current_peak_a = {curr_limit:.1f} A` "
        f"{provenance_badge_html(hw_prov)}",
        unsafe_allow_html=True,
    )
    st.caption(
        "Hardware limits are explicitly tagged `simulated_demo_threshold` until Cosmos Bionics supplies official OEM actuator datasheets."
    )

    sessions_meta = proto_telem["sessions_meta"]
    if sessions_meta:
        sess_ids = [m["session_id"] for m in sessions_meta]
        # Default to a thermal/fault session when available so clinicians can inspect fault alerting immediately
        default_idx = next((i for i, m in enumerate(sessions_meta) if m["fault_codes"]), 0)
        chosen_sid = st.selectbox(
            "Inspect 50 Hz Actuator Telemetry Bout (SIMULATED)",
            options=sess_ids,
            index=default_idx,
            format_func=lambda s: (
                f"{s} · max {next(m for m in sessions_meta if m['session_id'] == s)['max_temp_c']} °C · "
                f"{next(m for m in sessions_meta if m['session_id'] == s)['fault_codes'] or 'Normal'}"
            ),
            key="tab4_hw_session",
        )
        df_hw = pd.DataFrame(proto_telem["by_session"][chosen_sid])

        m1, m2, m3, m4 = st.columns(4)
        peak_t = float(df_hw["motor_temp_c"].max())
        peak_i = float(df_hw["motor_current_a"].max())
        faults = sorted({str(c) for c in df_hw["error_code"] if str(c).upper() not in ("NONE", "")})
        m1.metric("Peak Motor Temp", f"{peak_t:.1f} °C", f"Limit {temp_limit:.1f} °C", delta_color="inverse")
        m2.metric("Peak Motor Current", f"{peak_i:.2f} A", f"Limit {curr_limit:.1f} A", delta_color="inverse")
        m3.metric("Battery Voltage (min)", f"{df_hw['battery_voltage_v'].min():.2f} V")
        m4.metric("Active Error Codes", ", ".join(faults) if faults else "NONE")

        col_t, col_i = st.columns(2)
        with col_t:
            fig_t = go.Figure()
            fig_t.add_trace(
                go.Scatter(x=df_hw["timestamp_sec"], y=df_hw["motor_temp_c"], mode="lines", name="Motor Temp (°C)", line={"color": "#DC2626"})
            )
            fig_t.add_hline(y=temp_limit, line_dash="dash", line_color="#991B1B", annotation_text=f"Simulated Demo Limit ({temp_limit:.1f} °C)")
            fig_t.update_layout(title="Motor Temperature Trace (50 Hz · SIMULATED)", xaxis_title="Time (s)", yaxis_title="Temp (°C)", height=300, margin={"l": 40, "r": 20, "t": 45, "b": 40})
            st.plotly_chart(fig_t, use_container_width=True)

        with col_i:
            fig_i = go.Figure()
            fig_i.add_trace(
                go.Scatter(x=df_hw["timestamp_sec"], y=df_hw["motor_current_a"], mode="lines", name="Motor Current (A)", line={"color": "#D97706"})
            )
            fig_i.add_hline(y=curr_limit, line_dash="dash", line_color="#92400E", annotation_text=f"Simulated Peak Limit ({curr_limit:.1f} A)")
            fig_i.update_layout(title="Motor Current Trace (50 Hz · SIMULATED)", xaxis_title="Time (s)", yaxis_title="Current (A)", height=300, margin={"l": 40, "r": 20, "t": 45, "b": 40})
            st.plotly_chart(fig_i, use_container_width=True)

    st.markdown("### Long-Horizon Actuator Degradation Bench (`0–600 Operating Hours` · `SIMULATED`)")
    if maint_events:
        df_m = pd.DataFrame(maint_events)
        fig_deg = go.Figure()
        fig_deg.add_trace(go.Scatter(x=df_m["operating_hours"], y=df_m["motor_temp_c"], mode="lines", name="Motor Temp (°C)", line={"color": "#EF4444"}))
        fig_deg.add_trace(go.Scatter(x=df_m["operating_hours"], y=df_m["vibration_rms"] * 40.0, mode="lines", name="Vibration RMS (scaled ×40)", line={"color": "#0284C7"}))
        fig_deg.add_hline(y=temp_limit, line_dash="dash", line_color="#991B1B", annotation_text=f"{temp_limit:.1f} °C Limit")
        fig_deg.update_layout(
            title="Simulated Actuator Degradation Curve (actuator_degradation.csv)",
            xaxis_title="Operating Hours",
            yaxis_title="Temp (°C) / Scaled Vibration",
            height=300,
            margin={"l": 40, "r": 20, "t": 45, "b": 40},
        )
        st.plotly_chart(fig_deg, use_container_width=True)

    st.markdown(
        f"""
        <div class="cosmos-card">
            <div style="display:flex;justify-content:space-between;align-items:center;">
                <strong>CWRU Bearing Vibration Fault-Detection Benchmark (161 <code>.mat</code> Files)</strong>
                {provenance_badge_html('measured', 'TRANSFERABLE BENCHMARK · NOT COSMOS OEM')}
            </div>
            <p style="font-size:0.9rem;color:#334155;margin-top:8px;margin-bottom:0;">
                The CWRU bearing Random Forest classifier (Track 5 <code>M5-2</code>, strict file-level 80/20 split)
                and Isolation Forest joint health gauges (<code>M5-3</code>, <code>M5-4</code>) plug into this tab as a
                <strong>transferable bearing vibration benchmark</strong> — never represented as OEM validation of Cosmos Bionics actuators.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title="Cosmos Bionics · Phase-1 SCI Clinical Cockpit",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    _inject_local_css()

    patients = list_active_sci_patients()
    if not patients:
        st.error("No active Phase-1 SCI patients found in `v_sci_patients`. Check `data/exo_digital_twin.db`.")
        return

    selected_id = _render_sidebar(patients)
    bundle = load_single_sci_patient_bundle(selected_id)
    limits = load_device_limits()
    priors = load_sci_priors()
    proto_telem = load_prototype_telemetry_sessions()
    maint_events = load_maintenance_events()

    _render_patient_header(bundle)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Overview & Safety",
            "2. 3D Gait & Biomechanics",
            "3. Recovery Forecast & Therapy Plans",
            "4. Exoskeleton Hardware Health",
        ]
    )

    with tab1:
        _render_tab_overview_safety(bundle)
    with tab2:
        _render_tab_gait_3d(bundle, proto_telem)
    with tab3:
        _render_tab_forecast_plans(bundle, priors)
    with tab4:
        _render_tab_hardware_health(bundle, limits, proto_telem, maint_events)


if __name__ == "__main__":
    main()
