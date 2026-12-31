"""Session controls are scoped to one patient. The external publisher owns the clock."""
import json
import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.sessions.contracts import Analysis
from src.ui.data_access import local_request


def observation(prefix):
    a,b,c = st.columns(3)
    pulse, breathing = st.columns(2)
    return dict(heart_rate_bpm=pulse.number_input("Heart rate (beats/min)", 0.01, 400., value=None, key=prefix+"hr"),
                respiratory_rate_bpm=breathing.number_input("Respiratory rate (breaths/min)", 0.01, 200., value=None, key=prefix+"rr"),
                pain=a.number_input("Pain / 10", 0, 10, value=None, key=prefix+"pain"),
                fatigue=b.number_input("Fatigue / 10", 0, 10, value=None, key=prefix+"fatigue"),
                sleep_hours=c.number_input("Sleep (hours)", 0., 24., value=None, key=prefix+"sleep"),
                medication_changes=st.text_input("Medication changes", key=prefix+"med", max_chars=500) or None,
                note=st.text_input("Clinical observations", key=prefix+"note", max_chars=500) or None,
                adverse_event=st.text_input("Adverse event", key=prefix+"adverse", max_chars=500) or None)


def select_exercise(device, key):
    goal = st.selectbox("Clinician-selected goal", ["walking","hip","knee","ankle"], key=key+"goal")
    choices = device["exercises"]
    if st.checkbox("Show a compatible exercise suggestion", key=key+"suggest"):
        match = next((x for x in choices if x.startswith(goal)), None)
        st.info(f"Review {match} for this goal. Based on available joint channels only."
                if match else "No matching exercise on this device.")
    exercise = st.selectbox("Exercise", choices, key=key+"exercise")
    pct = st.number_input("Requested assistance (%)", 0., 100., value=None, key=key+"support")
    return goal, dict(exercise=exercise, requested_pct=pct)


def recording_controls(call, m, devices):
    sid, state = m["session_id"], m["state"]
    path = f"/session/{sid}"
    st.caption(f"{m['device_id']} · {m['exercise']} · {state} · Bench recording only")
    if state in ("completed","aborted"):
        return
    actions = {"created":["prepare"], "preparing":["start"], "active":["pause"], "paused":["resume"]}
    for action in actions[state]:
        if st.button(action.title(), key=sid+action):
            call(path+"/events", {"action":action})
            st.rerun()
    if state == "active" and m["device"]["transport"] == "simulator":
        if st.button("Record 10 simulated seconds", key=sid+"step"):
            call(path+"/simulate", {"seconds":10,"expected_seq":m["next_seq"]})
            st.rerun()
    if state == "active":
        st.caption("For continuous input, run the publisher in the API client's environment.")
        st.code(f"python -m src.sessions.publisher {m['patient_id']} {sid}")
    with st.expander("Change exercise or assistance"):
        _, selection = select_exercise(devices[m["device_id"]],sid)
        if st.button("Apply selection", key=sid+"change"):
            call(path+"/events", {"action":"change","selection":selection})
            st.rerun()
    with st.expander("Observations and session closure"):
        with st.form(sid+"feedback", clear_on_submit=True):
            fields = observation(sid+"observation")
            options = ["observe","abort"]
            if state in ("active","paused"):
                options.append("complete")
            decision = st.selectbox("Record action",options)
            if st.form_submit_button("Save observations and action"):
                call(path+"/events", {"action":decision,"observation":fields})
                st.rerun()


def panel(bundle, url):
    if not url:
        return None
    pid = bundle["patient_id"]
    url = url.rstrip("/")
    if not url.endswith("/api/v1"):
        url += "/api/v1"

    def call(path, body=None):
        return json.loads(local_request(url, f"/patients/{pid}"+path, body))

    st.subheader("Session analysis")
    try:
        listing = call("/recordings")
        devices = {d["device_id"]:d for d in listing["devices"]}
        if devices:
            with st.expander("New simulation · clinician intake"):
                device = st.selectbox("Exoskeleton", list(devices),key=pid+"device")
                goal, selection = select_exercise(devices[device],pid+device)
                with st.form(pid+"intake",clear_on_submit=True):
                    fields = observation(pid+"intake")
                    if st.form_submit_button("Create simulated session"):
                        created = call("/recordings",dict(device_id=device,goal=goal,intake=fields,**selection))
                        st.session_state[pid+"visit"] = created["session_id"]
                        st.rerun()
        choices = listing["sessions"]+[s["session_id"] for s in reversed(bundle["sessions"])]
        if not choices:
            return None
        sid = st.selectbox("Visit or assessment checkpoint", choices, key=pid+"visit")
        a = Analysis.model_validate(call(f"/session/{sid}/analysis"))
        if (a.session_id,a.patient_id) != (sid,pid):
            raise ValueError("Identity mismatch")
        if a.session:
            recording_controls(call,a.session,devices)
            if a.session["exercise_summary"]:
                with st.expander("Whole session · finalized windows by exercise"):
                    st.json(a.session["exercise_summary"])
            with st.expander("Intake and previous assessment changes"):
                st.json(a.session["intake"])
                st.dataframe(a.session["prior_assessment_deltas"], hide_index=True)
            with st.expander("Latest session events"):
                st.json(call(f"/session/{sid}/journal/events?offset={max(0,a.session['events']-10)}"))
        st.caption(f"{a.provenance} · {a.analysis_status} · {a.frames:,} frames · {a.missing_frames} missing sequences")
        for alert in a.safety_alerts:
            st.warning(alert.reason)
        st.caption(" ".join(a.warnings))
        if a.cadence_projection:
            from src.ui.personalized import show_projection
            st.markdown("#### Next comparable recording · final walking window cadence")
            show_projection(a.cadence_projection)
        if a.state in ("historical", "completed"):
            from src.ui.copilot import review_panel
            review_panel(url, pid, sid)
        if a.mcid_deltas:
            st.dataframe(a.mcid_deltas, hide_index=True)
        st.markdown("#### Full chart · all recorded assessments")
        return a
    except httpx.HTTPStatusError as e:
        st.error(f"Session request failed ({e.response.status_code}). Check assignment and current state.")
    except (ValueError,httpx.HTTPError,KeyError):
        st.error("Session service unavailable. Check credentials and device configuration.")
    return None


def gait_panel(a):
    if not a:
        return
    st.subheader("Selected session · " + a.session_id)
    if not a.windows:
        st.info("No patient-linked telemetry for this selection.")
    else:
        w = a.windows[-1]
        st.caption(f"Latest {w['exercise']} window · actuator motion in degrees")
        st.json(w["actuator_span_deg"])
        if w.get("hardware_health"):
            st.caption(f"Shared device score · {w['hardware_health']['score']}% · simulated bench model")
        if a.gait_summary:
            st.metric("Cadence (steps/min)", a.gait_summary.cadence_steps_min)
        df = pd.DataFrame(a.telemetry)
        channels = [k for k in df if k.startswith("robot_") and df[k].notna().any()]
        if channels:
            figure = go.Figure()
            for channel in channels:
                figure.add_scatter(x=df["timestamp_sec"], y=df[channel], mode="lines", name=channel)
            figure.update_layout(xaxis_title="Recording time (s)", yaxis_title="Actuator angle (deg)")
            st.plotly_chart(figure, use_container_width=True, key=a.session_id+"angles")
        st.dataframe([dict(exercise=x["exercise"], start_s=x["start"], requested_pct=x["requested_pct"],
                           delivered_pct=x["signals"].get("delivered_pct",{}).get("mean"),
                           peak_current_a=x["signals"].get("motor_current_a",{}).get("max"),
                           warnings=" ".join(x["warnings"])) for x in a.windows],hide_index=True)
    st.markdown("#### Separate prototype replay")
