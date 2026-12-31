"""Separate adapters prevent mixing clinical checkpoints, speed and device cadence."""
from src.contracts.schemas import PatientProfile, RehabilitationSession
from .personalized import MIN_VISITS, Visit, project, unavailable


def forecast_speed(profile: PatientProfile, sessions: list[RehabilitationSession], cutoff: int,
                   *, horizon=1, contextual=True):
    if type(cutoff) is not int or cutoff < 1 or type(horizon) is not int or not 1 <= horizon <= 8:
        raise ValueError("Expected positive origin and 1–8 visit horizon")
    pid = profile.patient_id
    metric = "mean_speed_ms"
    if profile.condition != "sci":
        return unavailable(pid, metric, cutoff, "unsupported_condition", profile.provenance, horizon=horizon)
    if profile.provenance != "simulated":
        return unavailable(pid, metric, cutoff, "no_validated_measured_model", profile.provenance, horizon=horizon)
    history = sorted((r for r in sessions if r.session_number <= cutoff), key=lambda r:r.session_number)
    if not history or history[-1].session_number != cutoff:
        return unavailable(pid, metric, cutoff, "missing_origin", profile.provenance, horizon=horizon)
    if any(r.patient_id != pid or r.provenance != profile.provenance or
           r.source_dataset != profile.source_dataset for r in history):
        raise ValueError("Mixed patient or source history")
    if profile.source_dataset != "synthetic_longitudinal_v1":
        return unavailable(pid, metric, cutoff, "unknown_simulation_protocol", profile.provenance, horizon=horizon)
    if any(r.mean_speed_ms is None for r in history):
        return unavailable(pid, metric, cutoff, "missing_session_speed", profile.provenance, horizon=horizon)
    rows = []
    for r in history:
        # An assistance setting is not measured delivered torque. Preserve that distinction.
        factors = {"assistance_setting_pct":r.exo_assist_pct, "duration_min":r.duration_min}
        if r.exo_mode in {"adaptive_assist", "high_assist_guided"}:
            factors["adaptive_mode"] = float(r.exo_mode == "adaptive_assist")
        rows.append(Visit(patient_id=pid, session_id=r.session_id, number=r.session_number,
                          outcome=r.mean_speed_ms, provenance=r.provenance,
                          factors={k:v for k,v in factors.items() if v is not None}))
    return project(rows, metric, horizon=horizon, contextual=contextual)


def bench_reason(m):
    """Use the same acquisition conditions for a full walking bout or abstain."""
    if m["state"] != "completed":
        return "incomplete_session"
    if any(a["blocks_exoskeleton"] for a in m["alerts"]):
        return "blocking_alert"
    if m["intake"].get("adverse_event") or m.get("reported_event"):
        return "adverse_event_review"
    if m["gaps"] or m["missing"]:
        return "recording_gap"
    walk = m["exercise_summary"].get("walking")
    if not walk or walk["latest_cadence"] is None:
        return "missing_walking_cadence"
    if walk["conditions_changed"] or walk["assistance_observations"] != walk["frames"]:
        return "inconsistent_or_missing_delivery"
    if walk["peak_current_a"] is None or walk["peak_temperature_c"] is None:
        return "missing_hardware_context"
    if any(w.startswith(("Incomplete ", "Irregular ", "Insufficient ", "Gait processing", "Walking DSP"))
           for w in m["warnings"]):
        return "limited_signal_quality"
    return None


def forecast_cadence(history, *, contextual=True, extended=True):
    """Input is the authorized chronological prefix from Recorder through the selected visit."""
    if not history:
        raise ValueError("Expected a selected recording")
    anchor = history[-1]
    pid = anchor["patient_id"]
    keys = ("organization_id","clinician_id","patient_id","device_id")
    if any(r["provenance"] != "simulated" or any(r[k]!=anchor[k] for k in keys) for r in history):
        raise ValueError("Mixed scope in recording history")
    if any(a["created"] >= b["created"] for a,b in zip(history,history[1:])):
        raise ValueError("Recording order mismatch")
    metric = "cadence_steps_min"
    reason = bench_reason(anchor)
    if reason:
        return unavailable(pid, metric, len(history), reason, "simulated",
                           blocked=reason in {"blocking_alert","adverse_event_review"})
    rows = []
    for n, entry in enumerate(history, 1):
        if entry["device"] != anchor["device"] or bench_reason(entry):
            continue
        walk = entry["exercise_summary"]["walking"]
        # Older journals lack vital signs. Never fill them with a population mean.
        fields = ("pain", "fatigue", "sleep_hours", "heart_rate_bpm", "respiratory_rate_bpm")
        factors = {key: entry["intake"].get(key) for key in fields}
        factors.update(delivered_pct=walk["assistance_sum"]/walk["frames"],
                       requested_pct=walk["initial_requested_pct"],
                       peak_current_a=walk["peak_current_a"], peak_temperature_c=walk["peak_temperature_c"])
        rows.append(Visit(patient_id=pid, session_id=entry["session_id"], number=n,
                          outcome=walk["latest_cadence"], provenance="simulated",
                          factors={k:v for k,v in factors.items() if v is not None}))
    return project(rows, metric, contextual=contextual, extended=extended)


def speed_feedback(profile, sessions, cutoff, *, contextual):
    """Reconstruct one-step forecasts, keeping subsequent visits out of every fit."""
    ordered = sorted((v for v in sessions if v.session_number <= cutoff),
                     key=lambda v: v.session_number)
    feedback = []
    for idx in range(MIN_VISITS, len(ordered)):
        visit = ordered[idx]
        if visit.patient_id != profile.patient_id or visit.provenance != profile.provenance:
            raise ValueError("Feedback scope mismatch")
        if visit.source_dataset != profile.source_dataset:
            raise ValueError("Feedback source mismatch")
        origin = ordered[idx-1].session_number
        if visit.session_number != origin+1 or visit.mean_speed_ms is None:
            continue
        projection = forecast_speed(profile, ordered[:idx], origin, contextual=contextual)
        f = projection.forecast
        if f.predicted_mean is None:
            continue
        feedback.append(dict(visit=visit.session_number, predicted=f.predicted_mean,
                             observed=visit.mean_speed_ms, error=visit.mean_speed_ms-f.predicted_mean,
                             within_interval=f.ci_lower_80 <= visit.mean_speed_ms <= f.ci_upper_80))
    return feedback
