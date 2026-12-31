"""Bounded, exercise-specific analysis. No inferred assistance or anatomical angles."""
import pickle
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from src.clinical.progress import compute_mcid_deltas
from src.clinical.safety_rules import check_patient
from src.contracts.analysis import CrossDomainObservation, PreliminaryAnalyticsReport, AnomalyFinding
from src.contracts.context import ExtractedFeature
from src.db import PatientNotFound
from .contracts import Analysis, BILATERAL, angle_key


@lru_cache(maxsize=1)
def _bench_model(path, modified):
    # Only load the trusted local Track 5 artifact. Its usual helper can train on
    # first use, which must never happen inside a patient's analysis request.
    import joblib
    return joblib.load(path)


def shared_health(rows, stats):
    if any(stats.get(key, {}).get("count") != len(rows)
           for key in ("motor_current_a", "motor_temp_c")):
        return None
    path = Path(__file__).resolve().parents[2] / "models/motor_if.joblib"
    if not path.is_file():
        return None
    try:
        import pandas as pd
        from src.maintenance.motor_health import score_joint_health
        model = _bench_model(path, path.stat().st_mtime_ns)
        scores = score_joint_health(pd.DataFrame(rows), model_bundle=model)
        # The current AI 3 returns the same shared estimate for all four joints.
        # Expose it once, without attributing that score to a particular actuator.
        shared = next(iter(scores.values()))
        return shared if shared["basis"] == "shared_device_telemetry" else None
    except (ImportError, OSError, EOFError, pickle.UnpicklingError, ValueError, TypeError, KeyError, AttributeError):
        return None


def window(rows, exercise, requested, hz):
    warnings = []
    gait = None
    if exercise == "walking":
        required = [angle_key(j) for j in BILATERAL]
        if len(rows) < 3*hz or not all(all(r.get(k) is not None for k in required) for r in rows):
            warnings.append("Walking DSP needs three seconds and bilateral hip/knee channels.")
        elif hz <= 16 or any(abs((b["timestamp_sec"]-a["timestamp_sec"])*hz-1) > .15
                            for a,b in zip(rows, rows[1:])):
            warnings.append("Irregular or unsupported sample timing. Gait withheld.")
        else:
            try:
                from src.gait.telemetry_features import analyze_session
                gait = analyze_session(rows, fs=hz)
            except (ImportError, ValueError, ArithmeticError):
                warnings.append("Gait processing unavailable. Check DSP installation and signal quality.")
            if gait and gait["cadence_steps_min"] is None:
                warnings.append("Insufficient gait cycles.")
    # Actuator spans are useful during isolated movements, where cadence has no meaning.
    spans = {}
    for key in rows[0]:
        if key.startswith("robot_") and "_angle_" in key:
            values = [r.get(key) for r in rows]
            if None not in values:
                spans[key[6:-4].replace("_angle_", "_")] = round(max(values)-min(values), 3)
    peaks = {}
    for key in ("motor_current_a", "motor_temp_c", "delivered_pct"):
        values = [r[key] for r in rows if r.get(key) is not None]
        if len(values) < len(rows):
            warnings.append("Incomplete " + key)
        if values:
            peaks[key] = {"min": min(values), "max": max(values),
                          "mean": sum(values)/len(values), "count": len(values)}
    health = shared_health(rows, peaks)
    if health is None:
        warnings.append("AI 3 shared bench score unavailable.")
    alerts = check_patient(gait_metrics=gait, telemetry=rows)
    return dict(exercise=exercise, requested_pct=requested, sample_count=len(rows),
                first=rows[0].get("sequence"), start=rows[0]["timestamp_sec"],
                end=rows[-1]["timestamp_sec"], actuator_span_deg=spans, signals=peaks,
                gait=gait, hardware_health=health, alerts=alerts, warnings=warnings)


def preliminary(meta, w, alerts, warnings):
    # Pin each observation to the acquisition clock, not the later report request time.
    origin = datetime.fromisoformat(meta["started"])
    start = origin + timedelta(seconds=w["start"])
    end = origin + timedelta(seconds=w["end"]+1/meta["device"]["hz"])
    features, associations, anomalies = [], [], []
    gait = w["gait"] or {}
    for name, unit in (("cadence_steps_min","steps/min"), ("knee_rom_deg","deg"), ("symmetry_index","%")):
        if gait.get(name) is not None:
            features.append(ExtractedFeature(observation_id=name, name=name, unit=unit,
                protocol="gait_trial", method="actuator_dsp", source="AI1", observed_at=end,
                value=gait[name], quality="valid", provenance="calculated"))
    for name, unit in (("motor_current_a","A"), ("motor_temp_c","degC")):
        if name in w["signals"]:
            stats = w["signals"][name]
            features.append(ExtractedFeature(observation_id=name, name=name, unit=unit,
                protocol="motor", method="peak", source="device", observed_at=end,
                value=stats["max"], quality="valid" if stats["count"] == w["sample_count"] else "suspect",
                provenance="calculated"))
            if gait.get("cadence_steps_min") is not None:
                associations.append(CrossDomainObservation(patient_observation_id="cadence_steps_min",
                                                           device_observation_id=name))
    if gait.get("asymmetry_flag") and gait.get("symmetry_index") is not None:
        anomalies.append(AnomalyFinding(code="asymmetry", detector="AI1", observation_ids=["symmetry_index"]))
    delivered = w["signals"].get("delivered_pct", {})
    return PreliminaryAnalyticsReport(provenance="simulated", condition="sci",
        window={"start": start, "end": end}, features=features, associations=associations,
        anomalies=anomalies, safety_alerts=alerts, limitations=warnings,
        requested_assistance_pct=w["requested_pct"],
        delivered_assistance_pct=delivered.get("mean") if delivered.get("count")==w["sample_count"] else None,
        pain_0_10=meta["intake"]["pain"], fatigue_0_10=meta["intake"]["fatigue"])


def clinical(repo, pid, cutoff=None):
    profile = repo.get_patient(pid)
    records = sorted((a for a in repo.get_assessments(pid) if a.session_number is not None
                      and (cutoff is None or a.session_number <= cutoff)), key=lambda a:a.session_number)
    current = records[-1] if records and (cutoff is None or records[-1].session_number == cutoff) else None
    # Do not promote an old clinical checkpoint to a new visit measurement.
    deltas = []
    if current and records[0].assessment_stage == "baseline" and current.session_number > records[0].session_number:
        deltas = [r for r in compute_mcid_deltas([records[0].model_dump(mode="json"),
                                                 current.model_dump(mode="json")]) if r["delta"] is not None]
    alerts = check_patient(profile.model_dump(), current.model_dump() if current else {})
    return deltas, alerts


def historical(repo, pid, sid):
    visit = next((v for v in repo.get_sessions(pid) if v.session_id == sid), None)
    if not visit:
        raise PatientNotFound()
    deltas, alerts = clinical(repo, pid, visit.session_number)
    frames = repo.get_session_telemetry(pid, sid)
    if any(f.provenance != visit.provenance for f in frames):
        raise ValueError("Mixed session provenance")
    rows = [f.model_dump(mode="json") for f in frames]
    warnings = ["Only available safety inputs evaluated. No clearance implied."]
    if not deltas:
        warnings.append("No paired assessment at this visit.")
    # Legacy rows do not carry exercise blocks. Avoid inventing a walking trial
    # from an arbitrary exercise with the same sensor channels.
    therapy = (visit.therapy_type or "").lower()
    exercise = "walking" if "walk" in therapy or "gait" in therapy else "unknown"
    if rows and exercise == "unknown":
        warnings.append("Exercise protocol unconfirmed. Walking DSP withheld.")
    w = window(rows, exercise, visit.exo_assist_pct, 50) if rows else None
    if w:
        warnings.extend(w["warnings"])
        alerts.extend(w["alerts"])
    else:
        warnings.append("No patient-linked telemetry for this visit.")
    return Analysis(patient_id=pid, session_id=sid, state="historical", provenance=visit.provenance,
        analysis_status="complete" if w and exercise == "walking" and not w["warnings"] and deltas else
                        "partial" if rows or deltas or alerts else "unavailable",
        frames=len(rows), telemetry=rows[-100:], mcid_deltas=deltas, safety_alerts=alerts,
        gait_summary=w["gait"] if w else None, warnings=warnings, windows=[w] if w else [])
