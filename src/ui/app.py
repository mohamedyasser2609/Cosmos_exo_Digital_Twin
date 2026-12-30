"""
Minimalist Dark Forest-Emerald & Warm-Amber Streamlit Clinical Cockpit
for Cosmos Bionics Digital Twin (Phase 1: Spinal Cord Injury · SCI-First).

Design principles:
  - Calm, minimalist overview with click-to-inspect modals & popovers
  - 0.000% cross-patient learning (strict single-patient isolated SQLite queries)
  - Real AI 1..5 integration (50 Hz DSP, AI 2 Bayesian forecast, AI 3 motor health, AI 4 safety/RAG, AI 5 brief)
  - Clinician-in-the-loop sign-off persisted to `doctor_reports`
  - 100% offline execution (zero external URLs or CDN links)
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.rag.copilot import generate_clinical_report
from src.ui.clinical_sections import (
    _render_tab_copilot,
    _render_tab_diagnosis,
    _render_tab_rag_search,
)
from src.ui.cockpit_widgets import (
    METRIC_META,
    build_forecast_figure,
    build_stepping_symmetry_figure,
    fmt_num,
    inject_cockpit_css,
    open_brief_modal,
    open_evidence_modal,
    open_gait_3d_modal,
    open_scales_modal,
    pill_html,
    provenance_badge_html,
    style_dark_plotly,
)
from src.ui.data_access import (
    DEFAULT_DB_PATH,
    SHOWCASE_PATIENT_LABELS,
    compute_day1_prior_bands,
    compute_mcid_deltas,
    compute_readiness_summary,
    list_active_sci_patients,
    load_ai2_forecast,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
    load_scenario_replay,
    load_sci_priors,
    load_single_sci_patient_bundle,
    save_doctor_signoff,
)
from src.ui.tab_hardware import render_tab_hardware
from src.ui.viewer_3d import render_exo_3d


@st.cache_data(ttl=60, show_spinner=False)
def _cached_patients() -> list[dict[str, Any]]:
    return list_active_sci_patients()


@st.cache_data(ttl=60, show_spinner=False)
def _cached_limits() -> dict[str, Any]:
    return load_device_limits()


@st.cache_data(ttl=60, show_spinner=False)
def _cached_priors() -> dict[str, Any]:
    return load_sci_priors()


@st.cache_data(ttl=60, show_spinner=False)
def _cached_proto_telemetry() -> dict[str, Any]:
    return load_prototype_telemetry_sessions()


@st.cache_data(ttl=60, show_spinner=False)
def _cached_maintenance() -> list[dict[str, Any]]:
    return load_maintenance_events()


@st.cache_data(ttl=60, show_spinner=False)
def _cached_ai2(patient_id: str) -> dict[str, Any]:
    return load_ai2_forecast(patient_id)


def _get_or_load_brief(patient_id: str, use_cache: bool) -> dict[str, Any]:
    cache_key = f"cockpit_brief::{patient_id}::{use_cache}"
    if cache_key not in st.session_state:
        try:
            st.session_state[cache_key] = generate_clinical_report(
                patient_id,
                use_cache=use_cache,
                allow_extractive_fallback=True,
                db_path=DEFAULT_DB_PATH,
            )
        except Exception as exc:
            st.session_state[cache_key] = {
                "patient_id": patient_id,
                "report_markdown": f"Clinical brief unavailable: {exc}",
                "citations": [],
                "cited_dois": [],
                "generation_mode": "unavailable",
            }
    return st.session_state[cache_key]


def _set_active_patient(pid: str) -> None:
    st.session_state["active_patient_select"] = pid


def _render_sidebar(patients: list[dict[str, Any]]) -> tuple[str, bool]:
    st.sidebar.markdown(
        """
        <div style="display:flex;align-items:center;gap:10px;padding:4px 0 10px 0;">
            <div style="width:34px;height:34px;border-radius:10px;background:linear-gradient(135deg,#10B981,#059669);
                        color:#06120D;font-weight:800;font-size:0.85rem;display:flex;align-items:center;justify-content:center;">
                CB
            </div>
            <div>
                <div style="font-weight:700;font-size:0.95rem;color:#EEF7F2;line-height:1.15;">Cosmos Bionics</div>
                <div style="font-size:0.72rem;color:#789084;">SCI Rehab Digital Twin</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.sidebar.markdown(
        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;'>"
        f"<span style='font-size:0.78rem;font-weight:600;color:#8CA296;'>Patient Charts</span>"
        f"{pill_html(str(len(patients)), 'neutral')}"
        f"</div>",
        unsafe_allow_html=True,
    )
    showcase_only = st.sidebar.checkbox("Featured Clinical Cases (4)", value=False)
    filtered = [p for p in patients if not showcase_only or p["patient_id"] in SHOWCASE_PATIENT_LABELS]
    if not filtered:
        filtered = patients

    options = [p["patient_id"] for p in filtered]
    if "active_patient_select" in st.session_state and st.session_state["active_patient_select"] not in options:
        st.session_state["active_patient_select"] = options[0]

    def _format_option(pid: str) -> str:
        if pid in SHOWCASE_PATIENT_LABELS:
            return SHOWCASE_PATIENT_LABELS[pid]
        match = next((p for p in filtered if p["patient_id"] == pid), {})
        prov = "Simulated" if "sim" in str(match.get("provenance", "")).lower() else "Clinical"
        return f"{pid} · {match.get('injury_level') or '—'} AIS {match.get('ais_grade') or '—'} ({prov})"

    # Keep sidebar.selectbox[0] as the Active SCI Patient selector for test compatibility
    selected_id = st.sidebar.selectbox(
        f"Active SCI Patient ({len(options)})",
        options=options,
        index=0,
        format_func=_format_option,
        key="active_patient_select",
    )

    # Scrollable patient list matching the 42-patient web sidebar
    with st.sidebar.container(height=270, border=False):
        for p in filtered:
            pid = p["patient_id"]
            is_sel = pid == selected_id
            tag = "Sim" if "sim" in str(p.get("provenance", "")).lower() else "Clinical"
            age_str = f"{p['age']}y" if p.get("age") is not None else "—"
            lbl = (
                f"{'● ' if is_sel else ''}{pid} · "
                f"Lvl {p.get('injury_level') or '—'} · AIS {p.get('ais_grade') or '—'} · {age_str} ({tag})"
            )
            st.button(
                lbl,
                key=f"sb_quick_{pid}",
                width="stretch",
                on_click=_set_active_patient,
                args=(pid,),
            )

    use_cache = st.sidebar.checkbox("Use cached briefs", value=True)
    st.sidebar.markdown(
        "<div class='cb-sidebar-guard'>"
        "<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:4px;'>"
        "<strong style='color:#D1FAE5;'>Isolated Chart</strong>"
        + pill_html("N = 1", "green")
        + "</div>"
        "Zero cross-patient mixing. Clinician sign-off required."
        "</div>",
        unsafe_allow_html=True,
    )
    return selected_id, use_cache


def _render_overview_cockpit(
    bundle: dict[str, Any],
    priors: dict[str, Any],
    limits: dict[str, Any],
    proto_telem: dict[str, Any],
    ai2_forecast: dict[str, Any],
    use_cache: bool,
) -> None:
    pid = bundle["patient_id"]
    prof = bundle["profile"]
    assessments = bundle["assessments"]
    alerts = bundle["alerts"]
    mcid_rows = compute_mcid_deltas(assessments)
    mcid_map = {r["metric_key"]: r for r in mcid_rows}
    latest = assessments[-1] if assessments else {}

    has_patient_telem = bool(bundle.get("patient_telemetry"))
    scen_options = (["patient"] if has_patient_telem else []) + ["normal", "asymmetry", "fatigue", "thermal"]
    scen_labels = {
        "patient": "Patient 50 Hz",
        "normal": "Normal Walk",
        "asymmetry": "Asymmetry",
        "fatigue": "Fatigue Drop",
        "thermal": "Thermal Spike",
    }
    scen_state_key = f"overview_scenario::{pid}"
    if scen_state_key not in st.session_state:
        st.session_state[scen_state_key] = "patient" if has_patient_telem else "normal"

    replay = load_scenario_replay(
        st.session_state[scen_state_key],
        patient_telemetry=bundle.get("patient_telemetry"),
        proto_telem=proto_telem,
    )
    joint_health = replay.get("joint_health") or {}
    readiness = compute_readiness_summary(bundle, mcid_rows, joint_health)
    brief = _get_or_load_brief(pid, use_cache=use_cache)

    # ---------- 1. Quiet Header + Clickable Drill-Down Triggers ----------
    hdr_l, hdr_r1, hdr_r2, hdr_r3 = st.columns([2.6, 0.78, 0.92, 0.85])
    with hdr_l:
        tone = "green" if readiness["level"] == "clear" else ("amber" if readiness["level"] == "caution" else "red")
        t6_pill = provenance_badge_html("simulated_hw_limit", "<= T6 Vigil") if bundle["t6_vigil"] else ""
        st.markdown(
            f"<div style='display:flex;align-items:center;gap:8px;flex-wrap:wrap;'>"
            f"<span style='font-size:1.28rem;font-weight:700;color:#EFF7F2;letter-spacing:-0.01em;'>"
            f"{html.escape(pid)} · {html.escape(str(prof.get('injury_level') or 'SCI'))} SCI</span>"
            f"{provenance_badge_html(prof.get('provenance', 'measured'))}"
            f"{pill_html(readiness['badge'], tone)}"
            f"{t6_pill}"
            f"</div>"
            f"<div style='font-size:0.80rem;color:#7C9387;margin-top:3px;'>"
            f"AIS {html.escape(str(prof.get('ais_grade') or '—'))} · "
            f"{html.escape(str(prof.get('age') or '—'))} yrs {html.escape(str(prof.get('sex') or ''))} · "
            f"{html.escape(str(prof.get('time_since_onset_days') or '—'))} days post-injury · "
            f"Readiness <strong style='color:#DCEAE2;'>{readiness['score']}</strong> ({readiness['grade']})"
            f"</div>",
            unsafe_allow_html=True,
        )
    with hdr_r1:
        if st.button("All 6 Scales", key=f"btn_all_scales_{pid}", width="stretch"):
            open_scales_modal(bundle, priors, ai2_forecast)
    with hdr_r2:
        if st.button("Evidence & Search", key=f"btn_insight_ev_{pid}", width="stretch"):
            open_evidence_modal(pid)
    with hdr_r3:
        if st.button("Brief & Log", key=f"btn_log_{pid}", width="stretch"):
            open_brief_modal(bundle, mcid_rows, readiness, brief)

    st.write("")

    # ---------- 2. Four Clean Minimal KPI Tiles ----------
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    kpi_specs = [
        (k1, "lems", "Leg Strength", "/50", 0),
        (k2, "walk_10m_speed_ms", "10m Walk Speed", "m/s", 2),
        (k3, "wisci_ii", "Walking Level", "/20", 0),
        (k4, "scim_iii", "Daily Function", "/100", 0),
    ]
    for col_obj, mkey, lbl, unit_lbl, dec in kpi_specs:
        m_info = mcid_map.get(mkey) or {}
        val = fmt_num(latest.get(mkey), dec)
        delta_val = m_info.get("delta")
        if m_info.get("meets_mcid"):
            badge = pill_html("Goal Met", "green")
        elif delta_val is not None and float(delta_val) > 0:
            badge = pill_html("Improving", "blue")
        else:
            badge = pill_html("Baseline", "neutral")

        sub_txt = (
            f"{'+' if float(delta_val) >= 0 else ''}{fmt_num(delta_val, dec)} {m_info.get('unit', '')} vs baseline"
            if delta_val is not None
            else "Initial visit"
        )
        col_obj.markdown(
            f"<div class='cb-kpi'>"
            f"<div class='cb-kpi-head'><span class='cb-kpi-lbl'>{html.escape(lbl)}</span>{badge}</div>"
            f"<div class='cb-kpi-num'>{html.escape(val)}<span class='cb-kpi-unit'>{html.escape(unit_lbl)}</span></div>"
            f"<div class='cb-kpi-sub'>{html.escape(sub_txt)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    st.write("")

    # ---------- 3. Two Clean Charts Side-by-Side ----------
    c_left, c_right = st.columns(2, gap="medium")

    with c_left:
        with st.container(border=True):
            th_l, th_r = st.columns([2.6, 1.0])
            with th_l:
                st.markdown(
                    "<div style='font-size:0.95rem;font-weight:700;color:#EEF7F2;'>Leg Strength & 8-Week Forecast</div>"
                    "<div style='font-size:0.74rem;color:#789084;'>Observed visits + N=1 AI 2 80% credible band</div>",
                    unsafe_allow_html=True,
                )
            with th_r:
                if st.button("Scales →", key=f"btn_traj_scales_{pid}", width="stretch"):
                    open_scales_modal(bundle, priors, ai2_forecast)

            fig_f, f_stats = build_forecast_figure(
                assessments, priors, metric_key="lems", arm="tscs", ai2_forecast=ai2_forecast, height=205
            )
            st.plotly_chart(fig_f, width="stretch", key=f"ov_forecast_{pid}")

            est_txt = f"{fmt_num(f_stats['ci_lo'], 0)}–{fmt_num(f_stats['ci_hi'], 0)} pts" if f_stats["ci_lo"] is not None else "—"
            mcid_txt = "MCID Goal Met" if f_stats["meets_mcid"] else "Tracking toward MCID"
            st.caption(
                f"Latest **{fmt_num(f_stats['latest'], 0)} pts** · 8w 80% Est **{est_txt}** · {mcid_txt}"
            )

    with c_right:
        with st.container(border=True):
            gh_l, gh_sel, gh_btn = st.columns([1.75, 1.05, 0.95])
            with gh_l:
                st.markdown(
                    "<div style='font-size:0.95rem;font-weight:700;color:#EEF7F2;'>Stepping & Motors</div>"
                    "<div style='font-size:0.74rem;color:#789084;'>Knee symmetry · 50 Hz twin</div>",
                    unsafe_allow_html=True,
                )
            with gh_sel:
                chosen_scen = st.selectbox(
                    "Scenario",
                    options=scen_options,
                    index=scen_options.index(st.session_state[scen_state_key]),
                    format_func=lambda s: scen_labels.get(s, s),
                    label_visibility="collapsed",
                    key=f"scen_sel_{pid}",
                )
                if chosen_scen != st.session_state[scen_state_key]:
                    st.session_state[scen_state_key] = chosen_scen
                    replay = load_scenario_replay(
                        chosen_scen,
                        patient_telemetry=bundle.get("patient_telemetry"),
                        proto_telem=proto_telem,
                    )
                    joint_health = replay.get("joint_health") or {}
            with gh_btn:
                if st.button("3D & Motors →", key=f"btn_gait_3d_{pid}", width="stretch"):
                    open_gait_3d_modal(bundle, replay, limits)

            fig_wave = build_stepping_symmetry_figure(replay.get("frames") or [], height=205)
            st.plotly_chart(fig_wave, width="stretch", key=f"ov_wave_{pid}_{chosen_scen}")

            gs = replay.get("gait_summary") or {}
            hw_scores = [float(v["score"]) for v in joint_health.values() if isinstance(v, dict) and v.get("score") is not None]
            min_hw = min(hw_scores) if hw_scores else 93.0
            hw_status = "Healthy" if min_hw >= 75 else ("Inspect" if min_hw >= 40 else "Critical")
            st.caption(
                f"Cadence **{fmt_num(gs.get('cadence_steps_min'), 0)}/min** · "
                f"Symmetry **{fmt_num(gs.get('symmetry_index'), 1)}%** · "
                f"Motors **{min_hw:.0f}% ({hw_status})**"
            )

    st.write("")

    # ---------- 4. Quiet Bottom Action Strip ----------
    act_left, act_right = st.columns(2, gap="medium")

    with act_left:
        with st.container(border=True):
            st.markdown(
                "<div style='font-size:0.92rem;font-weight:700;color:#EEF7F2;'>Safety & Therapy Plan</div>",
                unsafe_allow_html=True,
            )

            if not alerts:
                st.caption("Clear · No active `CONTRA_01..05` or `FLAG_*` alerts.")
            else:
                has_block = any(a.get("blocks_exoskeleton") for a in alerts)
                lbl = (
                    f"{len(alerts)} Safety Block(s) — Click to inspect"
                    if has_block
                    else f"{len(alerts)} Precaution(s) — Click to inspect"
                )
                with st.expander(lbl, expanded=False):
                    for a in alerts:
                        st.markdown(f"**{a['id']} · {a['title']}** — {a['reason']} *({a['recommendation']})*")

            gate = bundle["plan_gate"]
            allowed = gate["allowed_plans"]
            blocked = gate["blocked_plans"]
            plan_options = [p["name"] for p in allowed] or [p["name"] for p in blocked]

            chosen_plan = st.selectbox(
                "Therapy Plan",
                options=plan_options,
                index=0,
                label_visibility="collapsed",
                key=f"plan_select_{pid}",
            )

            d_l, d_r = st.columns(2)
            with d_l:
                with st.popover("Plan Details", width="stretch"):
                    for p in allowed:
                        st.markdown(f"**Eligible:** {p['name']}")
                        st.caption(p.get("evidence_note", ""))
                    if blocked:
                        st.divider()
                        for p in blocked:
                            st.error(f"**Blocked:** {p['name']} (`{', '.join(p['blocked_by'])}`)")
            with d_r:
                if st.button("Diagnostics & CWRU →", key=f"btn_diag_{pid}", width="stretch"):
                    open_gait_3d_modal(bundle, replay, limits)

    with act_right:
        with st.container(border=True):
            ins_h, ins_b = st.columns([2.1, 1.1])
            with ins_h:
                st.markdown(
                    "<div style='font-size:0.92rem;font-weight:700;color:#EEF7F2;'>Clinical Insight & Sign-Off</div>",
                    unsafe_allow_html=True,
                )
            with ins_b:
                cits = brief.get("citations") or []
                if st.button(f"Full Brief ({len(cits)}) →", key=f"btn_full_brief_{pid}", width="stretch"):
                    open_brief_modal(bundle, mcid_rows, readiness, brief)

            st.markdown(
                f"<div class='cb-insight-pill'>{html.escape(readiness['insight'])}</div>",
                unsafe_allow_html=True,
            )

            with st.expander("Clinician Sign-Off", expanded=False):
                decision_map = {
                    "Approve": "approved",
                    "Modify": "modified",
                    "Hold Exo": "rejected",
                }
                chosen_dec = st.segmented_control(
                    "Sign-off decision",
                    options=list(decision_map.keys()),
                    default="Approve",
                    label_visibility="collapsed",
                    key=f"signoff_seg_{pid}",
                ) or "Approve"

                clin_notes = st.text_input(
                    "Notes",
                    value="",
                    placeholder="Optional clinical notes (strap checks, BP, spasticity)...",
                    label_visibility="collapsed",
                    key=f"signoff_notes_{pid}",
                )
                if st.button("Confirm Physiotherapist Sign-Off", type="primary", key=f"signoff_submit_{pid}", width="stretch"):
                    try:
                        saved = save_doctor_signoff(
                            pid,
                            clinician_status=decision_map[chosen_dec],
                            recommended_plan=chosen_plan,
                            clinician_notes=clin_notes,
                            summary_text=(brief.get("report_markdown") or "")[:2000],
                        )
                        st.success(f"Saved `{saved['report_id']}` ({saved['clinician_status']}).")
                    except Exception as exc:
                        st.error(f"Could not save sign-off: {exc}")


def _render_tab_gait_3d(bundle: dict[str, Any], proto_telem: dict[str, Any]) -> None:
    st.subheader("50 Hz Gait & Biomechanics (`AI 1`)")
    st.caption(
        "Actuator joint angles (`robot_hip_angle_*`, `robot_knee_angle_*`) represent exoskeleton frames only."
    )

    patient_telem = bundle["patient_telemetry"]
    col_sel, col_3d_tog = st.columns([2.6, 1.1])
    with col_sel:
        if patient_telem:
            df_t = pd.DataFrame(patient_telem)
            if "session_id" in df_t.columns:
                session_ids = df_t["session_id"].dropna().unique().tolist()
                if session_ids:
                    selected_session = st.selectbox("Replay session", session_ids, key="gait_patient_session")
                    df_t = df_t[df_t["session_id"] == selected_session].copy()
        else:
            sessions_meta = proto_telem["sessions_meta"]
            if not sessions_meta:
                st.caption("No 50 Hz prototype telemetry found in database.")
                return
            sess_ids = [m["session_id"] for m in sessions_meta]
            chosen_sid = st.selectbox(
                "Select 50 Hz Prototype Bench Bout (SIMULATED)",
                options=sess_ids,
                format_func=lambda sid: (
                    f"{sid} · max {next(x for x in sessions_meta if x['session_id'] == sid)['max_temp_c']} °C · "
                    f"{next(x for x in sessions_meta if x['session_id'] == sid)['fault_codes'] or 'Normal'}"
                ),
                key="tab2_bench_session",
            )
            df_t = pd.DataFrame(proto_telem["by_session"][chosen_sid])
    with col_3d_tog:
        st.write("")
        show_3d = st.toggle("Load 3D Replay", value=False, key="tab2_show_3d")

    fig_angles = go.Figure()
    for col, label, color in [
        ("robot_hip_angle_l_deg", "Robot Hip L (deg)", "#34D399"),
        ("robot_hip_angle_r_deg", "Robot Hip R (deg)", "#6EE7B7"),
        ("robot_knee_angle_l_deg", "Robot Knee L (deg)", "#F59E0B"),
        ("robot_knee_angle_r_deg", "Robot Knee R (deg)", "#FBBF24"),
    ]:
        if col in df_t.columns:
            fig_angles.add_trace(go.Scatter(x=df_t["timestamp_sec"], y=df_t[col], mode="lines", name=label, line={"color": color}))
    style_dark_plotly(fig_angles, height=320, show_legend=True, title="50 Hz Exoskeleton Robot Joint Angles (deg)")
    fig_angles.update_layout(xaxis_title="Time (s)", yaxis_title="Angle (deg)")
    st.plotly_chart(fig_angles, width="stretch")

    with st.expander("Bilateral Foot-Switch Contact Force (N)", expanded=False):
        fig_fp = go.Figure()
        fig_fp.add_trace(go.Scatter(x=df_t["timestamp_sec"], y=df_t["foot_pressure_l_n"], mode="lines", name="Foot L (N)", line={"color": "#34D399"}))
        fig_fp.add_trace(go.Scatter(x=df_t["timestamp_sec"], y=df_t["foot_pressure_r_n"], mode="lines", name="Foot R (N)", line={"color": "#F59E0B"}))
        style_dark_plotly(fig_fp, height=260, show_legend=True, title="Bilateral Foot-Switch Force (N)")
        st.plotly_chart(fig_fp, width="stretch")

    if show_3d:
        render_exo_3d(df_t)


def _render_tab_forecast_plans(
    bundle: dict[str, Any],
    priors: dict[str, Any],
    ai2_forecast: dict[str, Any],
) -> None:
    st.subheader("Recovery Trajectory, 80% Credible Bands & Safe FITT Plans (`AI 2`)")
    assessments = bundle["assessments"]
    mcid_rows = compute_mcid_deltas(assessments)

    col_ctrl1, col_ctrl2 = st.columns([1.4, 1.0])
    with col_ctrl1:
        chosen_col = st.selectbox(
            "Outcome Metric",
            options=["lems", "walk_10m_speed_ms", "walk_6m_dist_m", "wisci_ii", "scim_iii"],
            format_func=lambda k: METRIC_META[k]["label"],
            key=f"tab3_metric_{bundle['patient_id']}",
        )
    with col_ctrl2:
        chosen_arm = st.radio(
            "EXOSTIM RCT Literature Prior Arm",
            options=["tscs", "sham"],
            format_func=lambda a: "Exoskeleton + tSCS (n=14)" if a == "tscs" else "Exoskeleton + Sham (n=13)",
            horizontal=True,
            key=f"tab3_arm_{bundle['patient_id']}",
        )

    fig, _ = build_forecast_figure(
        assessments, priors, metric_key=chosen_col, arm=chosen_arm, ai2_forecast=ai2_forecast, height=320
    )
    st.plotly_chart(fig, width="stretch")

    with st.expander("MCID Progress & Day-1 80% Prior Table", expanded=False):
        if mcid_rows:
            st.dataframe(pd.DataFrame(mcid_rows), width="stretch", hide_index=True)
        prior_bands = compute_day1_prior_bands(assessments, priors, arm=chosen_arm)
        if prior_bands:
            st.dataframe(pd.DataFrame(prior_bands), width="stretch", hide_index=True)

    gate = bundle["plan_gate"]
    col_allow, col_block = st.columns(2)
    with col_allow:
        st.markdown("##### Eligible Therapy Plans")
        for p in gate["allowed_plans"]:
            with st.expander(p["name"], expanded=False):
                st.caption(p["evidence_note"])
    with col_block:
        st.markdown("##### Blocked Plans")
        if not gate["blocked_plans"]:
            st.caption("No candidate therapy plans are blocked by active safety rules.")
        else:
            for p in gate["blocked_plans"]:
                st.error(f"**{p['name']}** — Blocked by `{', '.join(p['blocked_by'])}`")


def main() -> None:
    st.set_page_config(
        page_title="Cosmos Bionics · Phase-1 SCI Clinical Cockpit",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_cockpit_css()

    patients = _cached_patients()
    if not patients:
        st.error("No active Phase-1 SCI patients found in `v_sci_patients`. Check `data/exo_digital_twin.db`.")
        return

    selected_id, use_cache = _render_sidebar(patients)
    bundle = load_single_sci_patient_bundle(selected_id)
    limits = _cached_limits()
    priors = _cached_priors()
    proto_telem = _cached_proto_telemetry()
    maint_events = _cached_maintenance()
    ai2_forecast = _cached_ai2(selected_id)

    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs(
        [
            "1. Overview & Safety",
            "2. Gait & Biomechanics",
            "3. Recovery Forecast & Therapy Plans",
            "4. Hardware Health",
            "5. Clinical Insights",
            "6. Clinical Report",
        ]
    )

    with tab1:
        _render_overview_cockpit(bundle, priors, limits, proto_telem, ai2_forecast, use_cache)
    with tab2:
        _render_tab_gait_3d(bundle, proto_telem)
    with tab3:
        _render_tab_forecast_plans(bundle, priors, ai2_forecast)
    with tab4:
        render_tab_hardware(bundle, limits, proto_telem, maint_events)
    with tab5:
        _render_tab_diagnosis(selected_id, None)
        st.divider()
        _render_tab_rag_search()
    with tab6:
        _render_tab_copilot(selected_id, None, use_cache)


if __name__ == "__main__":
    main()
