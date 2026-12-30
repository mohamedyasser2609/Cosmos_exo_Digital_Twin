"""
Minimalist dark forest-emerald & warm-amber UI components, SVG rings,
dark Plotly figures, and click-to-inspect @st.dialog modals for src/ui/app.py.

100% offline: zero external URLs or CDN links.
"""

from __future__ import annotations

import html
import json
import math
from typing import Any

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.clinical.diagnosis_support import diagnose_patient_from_db
from src.rag.copilot import generate_clinical_report
from src.rag.retriever import search as rag_search
from src.ui.data_access import (
    DEFAULT_DB_PATH,
    PROJECT_ROOT,
    compute_day1_prior_bands,
    compute_mcid_deltas,
)
from src.ui.viewer_3d import render_exo_3d

PROVENANCE_STYLES: dict[str, tuple[str, str, str]] = {
    "measured": ("Clinical Trial", "#6EE7B7", "rgba(16, 185, 129, 0.12)"),
    "simulated": ("Simulated", "#FCD34D", "rgba(245, 158, 11, 0.14)"),
    "calculated": ("Calculated", "#93C5FD", "rgba(59, 130, 246, 0.14)"),
    "published_aggregate": ("Published RCT", "#C4B5FD", "rgba(139, 92, 246, 0.14)"),
    "simulated_demo_threshold": ("Simulated Limit", "#FCD34D", "rgba(245, 158, 11, 0.14)"),
    "simulated_hw_limit": ("<= T6 Vigil", "#FCA5A5", "rgba(239, 68, 68, 0.15)"),
    "clinical_rule": ("Clinical Rule", "#93C5FD", "rgba(59, 130, 246, 0.14)"),
}

METRIC_META: dict[str, dict[str, Any]] = {
    "lems": {"label": "Leg Muscle Strength (LEMS)", "short": "Leg Strength", "max_str": "/50", "unit": "pts", "mcid": 4.0, "dec": 0},
    "walk_10m_speed_ms": {"label": "10m Walking Speed", "short": "10m Speed", "max_str": "m/s", "unit": "m/s", "mcid": 0.10, "dec": 2},
    "walk_6m_dist_m": {"label": "6-Minute Walk Endurance", "short": "6-Min Walk", "max_str": "m", "unit": "m", "mcid": 45.8, "dec": 1},
    "wisci_ii": {"label": "Walking Independence (WISCI-II)", "short": "Walking Level", "max_str": "/20", "unit": "lvl", "mcid": 2.0, "dec": 0},
    "scim_iii": {"label": "Daily Function (SCIM-III)", "short": "Daily Func", "max_str": "/100", "unit": "pts", "mcid": 4.0, "dec": 0},
    "mas_score": {"label": "Spasticity (MAS)", "short": "Spasticity", "max_str": "/4", "unit": "grade", "mcid": None, "dec": 1},
}


def fmt_num(val: Any, decimals: int = 2) -> str:
    if val is None or val == "":
        return "—"
    try:
        f = float(val)
        if not math.isfinite(f):
            return "—"
        return f"{int(round(f))}" if decimals == 0 else f"{f:.{decimals}f}"
    except (TypeError, ValueError):
        return str(val)


def human_stage(stage: Any, session_num: Any = None) -> str:
    s = str(stage or "").strip().lower()
    if s == "baseline":
        return "Baseline"
    if s == "interim":
        return "Mid-Prog"
    if s == "followup":
        return "Follow-Up"
    if s == "single_visit":
        return "Initial"
    if session_num is not None:
        return f"Visit {session_num}"
    return str(stage or "Visit")


def pill_html(label: str, tone: str = "neutral") -> str:
    tones = {
        "green": ("#6EE7B7", "rgba(16, 185, 129, 0.12)", "rgba(16, 185, 129, 0.28)"),
        "amber": ("#FCD34D", "rgba(245, 158, 11, 0.13)", "rgba(245, 158, 11, 0.30)"),
        "red": ("#FCA5A5", "rgba(239, 68, 68, 0.15)", "rgba(239, 68, 68, 0.32)"),
        "blue": ("#93C5FD", "rgba(59, 130, 246, 0.13)", "rgba(59, 130, 246, 0.28)"),
        "neutral": ("#9BB0A5", "rgba(155, 176, 165, 0.08)", "rgba(155, 176, 165, 0.18)"),
    }
    fg, bg, bd = tones.get(tone, tones["neutral"])
    return (
        f"<span style='display:inline-flex;align-items:center;gap:5px;padding:2px 9px;"
        f"border-radius:999px;font-size:0.71rem;font-weight:600;letter-spacing:0.015em;"
        f"color:{fg};background:{bg};border:1px solid {bd};white-space:nowrap;'>"
        f"{html.escape(label)}</span>"
    )


def provenance_badge_html(provenance: str, custom_label: str | None = None) -> str:
    key = (provenance or "measured").strip().lower()
    default_label, fg, bg = PROVENANCE_STYLES.get(
        key, (key.upper(), "#9BB0A5", "rgba(155, 176, 165, 0.10)")
    )
    label = custom_label or default_label
    return (
        f"<span style='display:inline-flex;align-items:center;padding:2px 9px;border-radius:999px;"
        f"font-size:0.71rem;font-weight:600;letter-spacing:0.015em;"
        f"color:{fg};background:{bg};border:1px solid {fg}3A;white-space:nowrap;'>"
        f"{html.escape(label)}</span>"
    )


def inject_cockpit_css() -> None:
    st.markdown(
        """
        <style>
        /* Quiet dark forest + soft warm ambient mist */
        [data-testid="stAppViewContainer"] {
            background:
                radial-gradient(55% 32% at 55% 0%, rgba(217, 119, 6, 0.10) 0%, rgba(16, 185, 129, 0.05) 48%, transparent 80%),
                #090E0B;
            color: #E6EFEA;
        }
        [data-testid="stHeader"] {
            background: transparent;
            pointer-events: none;
        }
        [data-testid="stToolbar"] {
            pointer-events: auto;
        }
        [data-testid="stSidebar"] {
            background: #0C130F;
            border-right: 1px solid rgba(167, 243, 208, 0.08);
        }
        .block-container {
            padding-top: 3.6rem !important;
            padding-bottom: 2.2rem;
            max-width: 1320px;
        }

        /* Minimalist bordered cards */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: rgba(15, 22, 18, 0.82);
            border: 1px solid rgba(167, 243, 208, 0.09) !important;
            border-radius: 16px !important;
            padding: 0.35rem 0.55rem;
        }

        /* Quiet top navigation tabs — always clickable and cleanly wrapped */
        .stTabs [data-baseweb="tab-list"] {
            position: relative;
            z-index: 20;
            display: flex;
            flex-wrap: wrap;
            gap: 6px;
            background: transparent;
            border-bottom: 1px solid rgba(167, 243, 208, 0.09);
            padding-bottom: 8px;
            margin-bottom: 1.15rem;
        }
        .stTabs [data-baseweb="tab"] {
            height: 34px;
            border-radius: 8px;
            padding: 0 12px;
            font-size: 0.80rem;
            font-weight: 500;
            color: #8BA196;
            cursor: pointer;
        }
        .stTabs [aria-selected="true"] {
            background: rgba(16, 185, 129, 0.13) !important;
            color: #D1FAE5 !important;
        }
        .stTabs [data-baseweb="tab-highlight"] { display: none; }

        /* Clean flat buttons */
        .stButton > button {
            border-radius: 10px;
            border: 1px solid rgba(167, 243, 208, 0.13);
            background: rgba(20, 30, 24, 0.85);
            color: #DCEAE2;
            font-size: 0.79rem;
            font-weight: 500;
            padding: 0.32rem 0.75rem;
            transition: border-color 0.15s ease, background 0.15s ease;
        }
        .stButton > button:hover {
            border-color: rgba(52, 211, 153, 0.42);
            background: rgba(16, 185, 129, 0.13);
            color: #FFFFFF;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #F59E0B 0%, #D97706 100%);
            color: #090E0B;
            border: none;
            font-weight: 700;
        }
        .stButton > button[kind="primary"]:hover {
            background: linear-gradient(135deg, #FBBF24 0%, #D97706 100%);
        }

        /* Minimalist KPI tiles */
        .cb-kpi {
            background: rgba(12, 18, 14, 0.78);
            border: 1px solid rgba(167, 243, 208, 0.09);
            border-radius: 14px;
            padding: 14px 16px;
        }
        .cb-kpi-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
        }
        .cb-kpi-lbl {
            font-size: 0.76rem;
            color: #849B8F;
            font-weight: 500;
        }
        .cb-kpi-num {
            font-size: 1.65rem;
            font-weight: 700;
            color: #EFF7F2;
            letter-spacing: -0.02em;
            margin-top: 6px;
            line-height: 1.1;
        }
        .cb-kpi-unit {
            font-size: 0.76rem;
            font-weight: 500;
            color: #768D81;
            margin-left: 3px;
        }
        .cb-kpi-sub {
            font-size: 0.73rem;
            color: #6D8377;
            margin-top: 5px;
        }

        .cb-insight-pill {
            background: linear-gradient(135deg, rgba(217, 119, 6, 0.13) 0%, rgba(15, 22, 18, 0.90) 100%);
            border: 1px solid rgba(245, 158, 11, 0.25);
            border-radius: 12px;
            padding: 12px 14px;
            font-size: 0.82rem;
            color: #E7EFEA;
            line-height: 1.45;
        }
        .cb-ring-card {
            background: rgba(11, 17, 13, 0.80);
            border: 1px solid rgba(167, 243, 208, 0.08);
            border-radius: 12px;
            padding: 10px 8px;
            text-align: center;
        }
        .cb-sidebar-guard {
            background: rgba(15, 23, 18, 0.90);
            border: 1px solid rgba(16, 185, 129, 0.18);
            border-radius: 12px;
            padding: 10px 12px;
            font-size: 0.76rem;
            color: #8CA296;
            margin-top: 8px;
        }

        [data-testid="stMetric"] {
            background: rgba(12, 18, 14, 0.82);
            border: 1px solid rgba(167, 243, 208, 0.09);
            border-radius: 12px;
            padding: 10px 14px;
        }
        [data-testid="stDialog"] > div > div {
            background: #0E1612;
            border: 1px solid rgba(167, 243, 208, 0.14);
            border-radius: 16px;
        }
        [data-testid="stExpander"] {
            background: rgba(12, 18, 14, 0.65);
            border: 1px solid rgba(167, 243, 208, 0.09);
            border-radius: 10px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_dark_plotly(
    fig: go.Figure,
    *,
    height: int = 230,
    show_legend: bool = False,
    title: str | None = None,
) -> go.Figure:
    top_margin = 44 if title else 16
    layout_kwargs: dict[str, Any] = {
        "template": "plotly_dark",
        "paper_bgcolor": "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(0,0,0,0)",
        "height": height,
        "showlegend": show_legend,
        "margin": {"l": 40, "r": 18, "t": top_margin, "b": 34},
        "font": {"color": "#8BA196", "size": 11},
        "xaxis": {"gridcolor": "rgba(167, 243, 208, 0.05)", "zeroline": False, "showline": False},
        "yaxis": {"gridcolor": "rgba(167, 243, 208, 0.07)", "zeroline": False, "showline": False},
    }
    if title:
        layout_kwargs["title"] = {
            "text": title,
            "x": 0.01,
            "y": 0.96,
            "font": {"size": 13, "color": "#E6EFEA"},
        }
    fig.update_layout(**layout_kwargs)
    return fig


def motor_ring_svg(label: str, score: float | None, status: str) -> str:
    pct = 0.0 if score is None else max(0.0, min(100.0, float(score)))
    r = 24
    circ = 2.0 * math.pi * r
    offset = circ * (1.0 - pct / 100.0)
    if status == "Healthy":
        stroke, sub_color = "#34D399", "#6EE7B7"
    elif status == "Inspect":
        stroke, sub_color = "#F59E0B", "#FCD34D"
    else:
        stroke, sub_color = "#EF4444", "#FCA5A5"

    return (
        f"<div class='cb-ring-card'>"
        f"<div style='font-size:0.73rem;color:#8CA296;margin-bottom:4px;'>{html.escape(label)}</div>"
        f"<svg width='64' height='64' viewBox='0 0 64 64' style='display:block;margin:0 auto;'>"
        f"<circle cx='32' cy='32' r='{r}' fill='none' stroke='rgba(167,243,208,0.11)' stroke-width='5'/>"
        f"<circle cx='32' cy='32' r='{r}' fill='none' stroke='{stroke}' stroke-width='5' "
        f"stroke-linecap='round' stroke-dasharray='{circ:.2f}' stroke-dashoffset='{offset:.2f}' "
        f"transform='rotate(-90 32 32)'/>"
        f"<text x='32' y='36' text-anchor='middle' fill='#EEF7F2' font-size='12.5' font-weight='700'>{int(round(pct))}%</text>"
        f"</svg>"
        f"<div style='font-size:0.71rem;color:{sub_color};margin-top:2px;font-weight:600;'>{html.escape(status)}</div>"
        f"</div>"
    )


def build_forecast_figure(
    assessments: list[dict[str, Any]],
    priors: dict[str, Any],
    *,
    metric_key: str = "lems",
    arm: str = "tscs",
    ai2_forecast: dict[str, Any] | None = None,
    height: int = 210,
) -> tuple[go.Figure, dict[str, Any]]:
    meta = METRIC_META.get(metric_key, METRIC_META["lems"])
    fig = go.Figure()
    pts = [
        (human_stage(a.get("assessment_stage"), a.get("session_number")), float(a[metric_key]))
        for a in assessments
        if a.get(metric_key) is not None
    ]
    if not pts:
        style_dark_plotly(fig, height=height)
        fig.add_annotation(text="No longitudinal values recorded", showarrow=False, font={"color": "#7D9387"})
        return fig, {"latest": None, "est_8w": None, "ci_lo": None, "ci_hi": None, "meets_mcid": False, "source": "none"}

    x_labels = [p[0] for p in pts]
    y_vals = [p[1] for p in pts]
    y0 = y_vals[0]
    y_latest = y_vals[-1]

    fig.add_trace(
        go.Scatter(
            x=x_labels,
            y=y_vals,
            mode="lines+markers",
            name="Observed",
            line={"color": "#34D399", "width": 2.6},
            marker={"size": 7, "color": "#090E0B", "line": {"color": "#34D399", "width": 2.2}},
            fill="tozeroy",
            fillcolor="rgba(16, 185, 129, 0.08)",
        )
    )

    est_8w = ci_lo = ci_hi = None
    fc_source = "prior"
    all_y = list(y_vals)

    # Prefer real AI 2 continuous forecast from A2Service when available
    cont_map = (ai2_forecast or {}).get("continuous_forecasts") or {}
    ai2_entry = cont_map.get(metric_key) or {}
    ai2_points = ai2_entry.get("forecasts") or []
    if ai2_points:
        fc_source = "ai2"
        fx = [x_labels[-1]] + [f"+{int(f['weeks_ahead'])}w" for f in ai2_points]
        fy = [y_latest] + [float(f["predicted_mean"]) for f in ai2_points]
        flo = [y_latest] + [float(f["ci_lower_80"]) for f in ai2_points]
        fhi = [y_latest] + [float(f["ci_upper_80"]) for f in ai2_points]
        est_8w, ci_lo, ci_hi = fy[-1], flo[-1], fhi[-1]
        all_y.extend(flo + fhi)
    else:
        bands = compute_day1_prior_bands(assessments, priors, arm=arm)
        label_lookup = {
            "lems": "LEMS",
            "walk_10m_speed_ms": "10MWT Speed",
            "walk_6m_dist_m": "6MWT Distance",
            "wisci_ii": "WISCI-II",
            "scim_iii": "SCIM-III",
        }
        band = next((b for b in bands if b["metric"] == label_lookup.get(metric_key)), None)
        if band:
            est_8w = float(band["predicted_mean"])
            ci_lo = float(band["ci_lower_80"])
            ci_hi = float(band["ci_upper_80"])
            fx = [x_labels[-1], "+4w", "+8w"]
            fy = [y_latest, 0.5 * (y_latest + est_8w), est_8w]
            flo = [y_latest, 0.5 * (y_latest + ci_lo), ci_lo]
            fhi = [y_latest, 0.5 * (y_latest + ci_hi), ci_hi]
            all_y.extend([ci_lo, ci_hi])
        else:
            fx = fy = flo = fhi = []

    if fx:
        fig.add_trace(
            go.Scatter(
                x=fx + fx[::-1],
                y=fhi + flo[::-1],
                fill="toself",
                fillcolor="rgba(245, 158, 11, 0.13)",
                line={"color": "rgba(245, 158, 11, 0.30)", "width": 1},
                name="80% Band",
                hoverinfo="skip",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=fx,
                y=fy,
                mode="lines+markers",
                name="AI 2 Projection",
                line={"color": "#F59E0B", "width": 2.1, "dash": "dash"},
                marker={"size": 6, "color": "#090E0B", "line": {"color": "#F59E0B", "width": 2}},
            )
        )

    mcid_val = meta.get("mcid")
    meets_mcid = False
    if mcid_val is not None:
        mcid_target = y0 + float(mcid_val)
        meets_mcid = (y_latest - y0) >= float(mcid_val)
        all_y.append(mcid_target)
        fig.add_hline(
            y=mcid_target,
            line_dash="dot",
            line_color="#10B981",
            annotation_text=f"MCID {fmt_num(mcid_target, meta['dec'])}",
            annotation_position="bottom right",
            annotation_font={"color": "#34D399", "size": 10},
        )

    lo_y = max(0.0, min(all_y) - max(1.0, (max(all_y) - min(all_y)) * 0.25))
    hi_y = max(all_y) + max(1.0, (max(all_y) - min(all_y)) * 0.22)
    style_dark_plotly(fig, height=height, show_legend=False)
    fig.update_yaxes(range=[lo_y, hi_y])
    return fig, {
        "latest": y_latest,
        "est_8w": est_8w,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
        "meets_mcid": meets_mcid,
        "source": fc_source,
    }


def build_stepping_symmetry_figure(frames: list[dict[str, Any]], *, height: int = 210) -> go.Figure:
    fig = go.Figure()
    if not frames:
        style_dark_plotly(fig, height=height)
        fig.add_annotation(text="No 50 Hz stepping data loaded", showarrow=False, font={"color": "#7D9387"})
        return fig

    window = frames[: min(len(frames), 210)]
    t = [float(f.get("t", idx * 0.02)) for idx, f in enumerate(window)]
    kl = [float(f.get("knee_l", 0.0)) for f in window]
    kr = [float(f.get("knee_r", 0.0)) for f in window]

    fig.add_trace(
        go.Scatter(
            x=t, y=kl, mode="lines", name="Left Knee",
            line={"color": "#F59E0B", "width": 2.2},
            fill="tozeroy", fillcolor="rgba(245, 158, 11, 0.09)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=t, y=kr, mode="lines", name="Right Knee",
            line={"color": "#34D399", "width": 2.0, "dash": "dot"},
        )
    )
    style_dark_plotly(fig, height=height, show_legend=False)
    fig.update_xaxes(showticklabels=False, showgrid=False)
    fig.update_yaxes(showticklabels=False, showgrid=False)
    fig.update_layout(margin={"l": 8, "r": 8, "t": 10, "b": 8})
    return fig


@st.dialog("All 6 Clinical Scales & Visit History", width="large")
def open_scales_modal(
    bundle: dict[str, Any],
    priors: dict[str, Any],
    ai2_forecast: dict[str, Any] | None = None,
) -> None:
    assessments = bundle.get("assessments") or []
    mcid_map = {r["metric_key"]: r for r in compute_mcid_deltas(assessments)}
    first = assessments[0] if assessments else {}
    latest = assessments[-1] if assessments else {}

    col_m, col_arm = st.columns([2.2, 1.2])
    with col_m:
        metric_key = st.segmented_control(
            "Scale",
            options=list(METRIC_META.keys()),
            default="lems",
            format_func=lambda k: METRIC_META[k]["short"],
            key=f"modal_scale_{bundle['patient_id']}",
        ) or "lems"
    with col_arm:
        arm = st.radio(
            "Prior Arm",
            options=["tscs", "sham"],
            format_func=lambda a: "Exo + tSCS" if a == "tscs" else "Exo + Sham",
            horizontal=True,
            key=f"modal_arm_{bundle['patient_id']}",
        )

    fig, stats = build_forecast_figure(
        assessments, priors, metric_key=metric_key, arm=arm, ai2_forecast=ai2_forecast, height=230
    )
    st.plotly_chart(fig, width="stretch", key=f"modal_chart_{bundle['patient_id']}_{metric_key}_{arm}")
    if stats["est_8w"] is not None:
        src_lbl = "AI 2 N=1 Bayesian projection" if stats["source"] == "ai2" else f"EXOSTIM {arm.upper()} Day-1 prior"
        st.caption(
            f"{src_lbl} 80% interval: **{fmt_num(stats['ci_lo'], 2)} – {fmt_num(stats['ci_hi'], 2)}** "
            f"(mean {fmt_num(stats['est_8w'], 2)})."
        )

    cols = st.columns(3)
    for idx, (k, meta) in enumerate(METRIC_META.items()):
        m = mcid_map.get(k)
        val_str = fmt_num(latest.get(k), meta["dec"])
        if m and m.get("delta") is not None:
            d = float(m["delta"])
            sign = "+" if d >= 0 else ""
            badge = pill_html("Goal", "green") if m["meets_mcid"] else pill_html("Tracking", "neutral")
            sub = f"{fmt_num(m['baseline'], meta['dec'])} → {val_str} ({sign}{fmt_num(d, meta['dec'])})"
        else:
            badge = pill_html("Recorded", "amber" if k == "mas_score" and (latest.get(k) or 0) >= 3 else "neutral")
            sub = f"Baseline {fmt_num(first.get(k), meta['dec'])}"
        with cols[idx % 3]:
            st.markdown(
                f"<div class='cb-kpi' style='margin-bottom:8px;padding:10px 12px;'>"
                f"<div class='cb-kpi-head'><span class='cb-kpi-lbl'>{html.escape(meta['short'])}</span>{badge}</div>"
                f"<div class='cb-kpi-num' style='font-size:1.3rem;'>{html.escape(val_str)}"
                f"<span class='cb-kpi-unit'>{html.escape(meta['max_str'])}</span></div>"
                f"<div class='cb-kpi-sub'>{html.escape(sub)}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

    if assessments:
        with st.expander("Visit-by-Visit Table", expanded=False):
            df_v = pd.DataFrame(assessments)
            keep = [c for c in ["assessment_stage", "session_number", "lems", "walk_10m_speed_ms", "walk_6m_dist_m", "wisci_ii", "scim_iii", "mas_score", "provenance"] if c in df_v.columns]
            st.dataframe(df_v[keep], width="stretch", hide_index=True)


@st.dialog("50 Hz Stepping, 3D Twin & Joint Motors", width="large")
def open_gait_3d_modal(
    bundle: dict[str, Any],
    replay: dict[str, Any],
    limits: dict[str, Any],
) -> None:
    gs = replay.get("gait_summary") or {}
    jh = replay.get("joint_health") or {}
    hw_cfg = limits.get("hardware_limits", {})
    temp_limit = float(hw_cfg.get("motor_temp_max_c", 65.0))
    curr_limit = float(hw_cfg.get("motor_current_peak_a", 12.0))

    st.caption(
        f"Source: **{replay.get('label', 'Simulated')}** · Provenance: `{replay.get('provenance', 'simulated')}` · "
        f"Hardware thresholds: `{temp_limit:.0f} °C` / `{curr_limit:.0f} A` (`simulated_demo_threshold`)."
    )

    r_cols = st.columns(4)
    for idx, (j_key, j_lbl) in enumerate(
        [("hip_l", "Left Hip"), ("hip_r", "Right Hip"), ("knee_l", "Left Knee"), ("knee_r", "Right Knee")]
    ):
        info = jh.get(j_key) or {}
        r_cols[idx].markdown(
            motor_ring_svg(j_lbl, info.get("score", 93.0), str(info.get("status", "Healthy"))),
            unsafe_allow_html=True,
        )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Cadence", f"{fmt_num(gs.get('cadence_steps_min'), 1)} /min")
    c2.metric("L/R Symmetry", f"{fmt_num(gs.get('symmetry_index'), 1)}%")
    c3.metric("Hip ROM", f"{fmt_num(gs.get('hip_rom_deg'), 1)}°")
    c4.metric("Knee ROM", f"{fmt_num(gs.get('knee_rom_deg'), 1)}°")

    df = replay.get("df")
    if isinstance(df, pd.DataFrame) and not df.empty:
        with st.expander("Interactive 3D Exoskeleton Replay (Offline Three.js)", expanded=True):
            render_exo_3d(df)

        with st.expander("Actuator Temp / Current & CWRU Benchmark", expanded=False):
            if "motor_temp_c" in df.columns:
                tc1, tc2 = st.columns(2)
                with tc1:
                    fig_t = go.Figure()
                    fig_t.add_trace(go.Scatter(x=df["timestamp_sec"], y=df["motor_temp_c"], mode="lines", line={"color": "#F59E0B", "width": 2}))
                    fig_t.add_hline(y=temp_limit, line_dash="dash", line_color="#EF4444")
                    style_dark_plotly(fig_t, height=220, title="Motor Temp (°C)")
                    st.plotly_chart(fig_t, width="stretch")
                with tc2:
                    fig_i = go.Figure()
                    fig_i.add_trace(go.Scatter(x=df["timestamp_sec"], y=df["motor_current_a"], mode="lines", line={"color": "#34D399", "width": 2}))
                    fig_i.add_hline(y=curr_limit, line_dash="dash", line_color="#EF4444")
                    style_dark_plotly(fig_i, height=220, title="Motor Current (A)")
                    st.plotly_chart(fig_i, width="stretch")

            cwru_path = PROJECT_ROOT / "models" / "cwru_metrics.json"
            if cwru_path.is_file():
                metrics = json.loads(cwru_path.read_text(encoding="utf-8"))
                sa, sb = metrics.get("split_a", {}), metrics.get("split_b", {})
                st.caption(
                    f"CWRU Bearing Benchmark (public rig, not OEM): Split (a) Macro-F1 = **{float(sa.get('macro_f1', 0.0)):.4f}** · "
                    f"Split (b) Unseen Fault Macro-F1 = **{float(sb.get('macro_f1', 0.0)):.4f}**."
                )


@st.dialog("Clinical Evidence & Offline Q1/Q2 Search", width="large")
def open_evidence_modal(patient_id: str, initial_query: str = "") -> None:
    q = st.text_input(
        "Search peer-reviewed SCI studies (offline BM25)",
        value=initial_query,
        placeholder="e.g., autonomic dysreflexia T6, spasticity MAS exoskeleton...",
        key=f"modal_rag_q_{patient_id}",
    )
    if q.strip():
        try:
            hits = rag_search(q.strip(), k=4, condition="sci", require_doi=True, max_per_paper=1)
        except Exception as exc:
            st.error(f"Search unavailable: {exc}")
            hits = []
        for h in hits:
            with st.expander(f"[{h.get('journal_quartile', '')} · {h.get('year', '')}] {h.get('title', '')} — DOI: {h.get('doi', '')}"):
                st.caption(f"{h.get('journal', '—')} · {h.get('section', 'Abstract')}")
                st.write(h.get("snippet") or h.get("text", "")[:420])

    st.divider()
    st.markdown(f"##### Clinical Hypotheses for `{patient_id}` (`AI 4`)")
    try:
        diag = diagnose_patient_from_db(patient_id, db_path=DEFAULT_DB_PATH, k_papers=2)
    except Exception as exc:
        st.error(f"Diagnosis mapper error: {exc}")
        return

    if not diag.get("findings"):
        st.success("No abnormal clinical or gait interference patterns triggered.")
    else:
        for f in diag["findings"]:
            with st.expander(f"{f['title']} ({f['observed_metric']} = {f['observed_value']})", expanded=True):
                for hyp in f.get("clinical_hypotheses", []):
                    st.markdown(f"- {hyp}")
                for ev in f.get("supporting_evidence", []):
                    st.caption(f"[{ev.get('journal_quartile', '')} · {ev.get('year', '')}] {ev.get('title', '')} (`{ev.get('doi', '')}`)")
                    st.write(ev.get("snippet") or ev.get("text", "")[:260])


@st.dialog("Patient Clinical Brief, Citations & Sign-Off Log", width="large")
def open_brief_modal(
    bundle: dict[str, Any],
    mcid_rows: list[dict[str, Any]],
    readiness: dict[str, Any],
    brief: dict[str, Any],
) -> None:
    pid = bundle["patient_id"]
    b1, b2, b3 = st.columns([1.2, 1.2, 2.0])
    with b1:
        if st.button("Refresh AI Brief", key=f"modal_refresh_ai_{pid}", width="stretch"):
            st.session_state[f"cockpit_brief::{pid}::True"] = generate_clinical_report(
                pid, use_cache=False, allow_extractive_fallback=True, db_path=DEFAULT_DB_PATH
            )
            st.rerun()
    with b2:
        md_sheet = (
            f"# Cosmos Bionics · Clinical Handoff ({pid})\n"
            f"Readiness: {readiness['badge']} ({readiness['score']}/100)\n\n"
            + (brief.get("report_markdown") or "")
        )
        st.download_button(
            "Download Brief (.md)",
            data=md_sheet,
            file_name=f"{pid}_clinical_brief.md",
            mime="text/markdown",
            width="stretch",
        )

    tab_b, tab_c, tab_l = st.tabs(["Clinical Brief", f"Cited Studies ({len(brief.get('citations') or [])})", f"Sign-Off Log ({len(bundle.get('doctor_reports') or [])})"])
    with tab_b:
        if mcid_rows:
            df_m = pd.DataFrame(
                [
                    {
                        "Outcome": r["metric"],
                        "Baseline": r["baseline"],
                        "Latest": r["latest"],
                        "Delta": r["delta"],
                        "Status": "Goal Met" if r["meets_mcid"] else "Tracking",
                    }
                    for r in mcid_rows
                ]
            )
            st.dataframe(df_m, width="stretch", hide_index=True)
        st.markdown(brief.get("report_markdown") or "No clinical synthesis available.")

    with tab_c:
        citations = brief.get("citations") or []
        if not citations:
            st.caption("No citations attached to the current brief.")
        for cit in citations:
            with st.expander(f"{cit.get('citation_label', cit.get('doi', ''))} — {cit.get('title', '')}"):
                st.caption(f"{cit.get('journal', '—')} ({cit.get('year', '—')}) · DOI: `{cit.get('doi', '')}`")
                if cit.get("snippet"):
                    st.write(cit["snippet"])

    with tab_l:
        reports = bundle.get("doctor_reports") or []
        if not reports:
            st.info("No physiotherapist sign-off records saved yet for this patient.")
        else:
            df_r = pd.DataFrame(reports)
            cols = [c for c in ["created_at", "clinician_status", "recommended_plan", "clinician_notes", "report_id"] if c in df_r.columns]
            st.dataframe(df_r[cols], width="stretch", hide_index=True)
