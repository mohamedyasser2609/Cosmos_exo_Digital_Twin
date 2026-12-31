"""Separate simulation results from historical observations and literature ranges."""
import plotly.graph_objects as go
import streamlit as st

from src.ai.history import forecast_speed, speed_feedback
from src.contracts.schemas import PatientProfile, RehabilitationSession


def show_projection(p):
    f = p.forecast
    if f.predicted_mean is None:
        st.caption("Forecast withheld · " + f.reason_code.replace("_"," "))
        return
    st.metric(f"Next visit · {f.unit} · simulated only", f"{f.predicted_mean:.3f}")
    st.caption(f"Nominal 80% prediction interval {f.ci_lower_80:.3f} – {f.ci_upper_80:.3f} {f.unit}"
               f" · {len(p.used_sessions)} visits")
    if f.calibration_status == "rolling_simulation":
        st.caption(f"Adjusted using {p.calibration_count} earlier errors · width ×{p.interval_multiplier:.2f}")
    else:
        st.caption(f"Uncalibrated · {p.calibration_count} earlier errors at this horizon")
    if p.active_factors:
        st.caption("Context used · " + ", ".join(p.active_factors))
    if p.omitted_factors:
        st.caption("Excluded, missing or constant across visits · " + ", ".join(p.omitted_factors))
    st.caption(" ".join(f.limitations))


def projection_panel(bundle):
    profile = PatientProfile.model_validate(bundle["profile"])
    if profile.provenance != "simulated":
        st.info("Measured forecasts withheld. These clinical checkpoints lack a validated session prediction model.")
        return
    visits = sorted((RehabilitationSession.model_validate(row) for row in bundle["sessions"]),
                    key=lambda row:row.session_number)
    if not visits:
        return
    st.markdown("#### Assisted walking speed · simulation experiment")
    cutoff = st.select_slider("Fit using visits through", options=[v.session_number for v in visits],
                              value=visits[-1].session_number, key="origin_"+profile.patient_id)
    contextual = st.checkbox("Include recorded assistance setting, duration and mode",
                             key="context_"+profile.patient_id)
    st.caption("The simpler trend is the default. Context did not improve average error on the synthetic benchmark.")
    p = forecast_speed(profile, visits, cutoff, contextual=contextual)
    show_projection(p)
    if p.forecast.predicted_mean is None:
        return
    train = [v for v in visits if v.session_number <= cutoff]
    future = [forecast_speed(profile, train, cutoff, horizon=h, contextual=contextual).forecast
              for h in range(1,9)]
    x = list(range(cutoff+1,cutoff+9))
    fig = go.Figure()
    fig.add_scatter(x=[v.session_number for v in train], y=[v.mean_speed_ms for v in train],
                    name="Observed", mode="lines+markers")
    fig.add_scatter(x=x, y=[f.ci_lower_80 for f in future], line_width=0, showlegend=False)
    fig.add_scatter(x=x, y=[f.ci_upper_80 for f in future], line_width=0, fill="tonexty",
                    fillcolor="rgba(30,120,180,0.15)", name="Nominal 80%")
    fig.add_scatter(x=x, y=[f.predicted_mean for f in future], line_dash="dot", name="Projected")
    fig.update_layout(xaxis_title="Visit number", yaxis_title="Session mean speed (m/s)")
    st.plotly_chart(fig, use_container_width=True)
    feedback = speed_feedback(profile, train, cutoff, contextual=contextual)
    if feedback:
        with st.expander("How accurate were earlier one-visit forecasts for this patient?"):
            mae = sum(abs(row["error"]) for row in feedback)/len(feedback)
            hits = sum(row["within_interval"] for row in feedback)
            st.caption(f"Mean absolute error {mae:.3f} m/s · {hits}/{len(feedback)} within interval. "
                       "Reconstructed forecasts use only preceding visits. Error = observed minus predicted.")
            st.dataframe(feedback, hide_index=True)
    st.caption("This cutoff controls only the simulation above. Chart reviews below use the full recorded history.")
