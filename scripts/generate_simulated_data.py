#!/usr/bin/env python3
"""
Generate clearly labelled synthetic/simulated datasets for Categories 1, 4, and 5:
  1. Category 4: Synthetic longitudinal rehabilitation cohort (15 Stroke + 15 SCI patients,
     16 sessions each = 480 sessions) stored BOTH in data/simulated/longitudinal_*.csv
     AND strictly isolated per patient in data/patients/<patient_id>/.
  2. Category 1: Simulated Cosmos Bionics exoskeleton telemetry (hip/knee robot joint angles,
     calculated angular velocity & acceleration, motor current, temperature, torque, encoder,
     foot pressure, IMU, battery voltage, operating hours, error codes) — explicitly labelled
     provenance='simulated', status='unverified_prototype'.
  3. Category 5: Simulated actuator degradation & fault-injection maintenance events
     (pairing with the real CWRU bearing vibration dataset).
"""

import csv
import json
import math
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path("/home/mohamed-yasser/workspace/projects/exo-digital-twin")
SIM_DIR = ROOT / "data" / "simulated"
PATIENTS_DIR = ROOT / "data" / "patients"
SIM_DIR.mkdir(parents=True, exist_ok=True)
PATIENTS_DIR.mkdir(parents=True, exist_ok=True)


def generate_longitudinal_cohort() -> tuple[list[dict], list[dict], list[dict]]:
    rng = random.Random(2026)
    profiles, assessments, sessions = [], [], []
    responder_types = ["fast_responder", "moderate_responder", "plateau_fatigue", "spasticity_limited"]
    base_date = date(2026, 9, 1)

    for idx in range(1, 31):
        pid = f"SIM_P{idx:03d}"
        is_stroke = idx <= 15
        cond = "stroke" if is_stroke else "sci"
        rtype = responder_types[(idx - 1) % len(responder_types)]

        age = rng.randint(45, 74) if is_stroke else rng.randint(22, 56)
        sex = rng.choice(["M", "F"])
        height_cm = round(rng.uniform(158, 185), 1)
        weight_kg = round(rng.uniform(58, 92), 1)

        if is_stroke:
            stroke_type = rng.choice(["ischemic", "hemorrhagic"])
            affected_side = rng.choice(["left", "right"])
            onset_days = rng.randint(45, 365)
            injury_level, ais_grade = "", ""
            base_speed = round(rng.uniform(0.22, 0.48), 3)
            base_6mwt = round(base_speed * rng.uniform(240, 310), 1)
            base_fma = round(rng.uniform(14, 25), 1)
            base_bbs = round(rng.uniform(26, 42), 1)
            base_tug = round(rng.uniform(16.0, 32.0), 1)
            base_mas = rng.choice([1.0, 1.5, 2.0, 3.0] if rtype == "spasticity_limited" else [0.0, 1.0, 1.5])
            base_fac = rng.choice([2, 3])
            base_lems, base_scim, base_wisci = None, None, None
        else:
            stroke_type, affected_side = "", "bilateral"
            onset_days = rng.randint(90, 720)
            injury_level = rng.choice(["T6", "T8", "T10", "T12", "L1", "C7"])
            ais_grade = rng.choice(["C", "D"])
            base_speed = round(rng.uniform(0.14, 0.36), 3)
            base_6mwt = round(base_speed * rng.uniform(220, 290), 1)
            base_lems = round(rng.uniform(18, 34), 1)
            base_scim = round(rng.uniform(48, 72), 1)
            base_wisci = rng.randint(6, 13)
            base_tug = round(rng.uniform(20.0, 42.0), 1)
            base_mas = rng.choice([2.0, 3.0] if rtype == "spasticity_limited" else [0.0, 1.0, 1.5])
            base_bbs = round(rng.uniform(20, 38), 1)
            base_fma, base_fac = None, None

        profile = {
            "patient_id": pid,
            "condition": cond,
            "age": age,
            "sex": sex,
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "stroke_type": stroke_type,
            "affected_side": affected_side,
            "time_since_onset_days": onset_days,
            "injury_level": injury_level,
            "ais_grade": ais_grade,
            "source_dataset": "synthetic_longitudinal_v1",
            "provenance": "simulated",
            "license": "CC0-1.0 (synthetic)",
            "notes": f"Synthetic longitudinal patient ({rtype}); parameterized from Q1 literature MCIDs.",
        }
        profiles.append(profile)

        if rtype == "fast_responder":
            total_gain_ms = rng.uniform(0.16, 0.28)
        elif rtype == "moderate_responder":
            total_gain_ms = rng.uniform(0.09, 0.16)
        elif rtype == "plateau_fatigue":
            total_gain_ms = rng.uniform(0.04, 0.08)
        else:
            total_gain_ms = rng.uniform(0.03, 0.09)

        patient_sessions, patient_assessments = [], []

        for s_num in range(1, 17):
            s_date = (base_date + timedelta(days=(s_num - 1) * 3)).isoformat()
            frac = math.log1p(s_num - 1) / math.log1p(15)
            if rtype == "plateau_fatigue" and s_num > 8:
                frac = math.log1p(7) / math.log1p(15) + rng.uniform(-0.04, 0.03)

            speed = max(0.08, round(base_speed + total_gain_ms * frac + rng.gauss(0, 0.012), 3))
            dist_6mwt = max(30.0, round(base_6mwt + (speed - base_speed) * 280 + rng.gauss(0, 5.0), 1))
            assist_pct = max(15.0, round(80.0 - 38.0 * frac + rng.gauss(0, 2.0), 1))
            duration_min = rng.choice([30, 40, 45]) if rtype != "plateau_fatigue" else rng.choice([25, 30, 35])
            steps = int(speed * duration_min * 60 * 0.85)
            therapy_type = rng.choice(["exo_overground_gait", "exo_plus_balance", "high_intensity_gait_plus_exo"])
            exo_mode = "adaptive_assist" if s_num > 4 else "high_assist_guided"

            adverse = "none"
            if rtype == "plateau_fatigue" and s_num in (9, 12):
                adverse = "mild_fatigue_cadence_drop"
            elif rtype == "spasticity_limited" and s_num in (5, 11):
                adverse = "transient_ankle_spasticity_catch"

            sess_id = f"{pid}_S{s_num:02d}"
            sess_row = {
                "session_id": sess_id,
                "patient_id": pid,
                "session_number": s_num,
                "session_date": s_date,
                "duration_min": duration_min,
                "therapy_type": therapy_type,
                "dosage_intensity": "moderate_to_vigorous" if rtype == "fast_responder" else "moderate",
                "exo_mode": exo_mode,
                "exo_assist_pct": assist_pct,
                "step_count": steps,
                "mean_speed_ms": speed,
                "adverse_events": adverse,
                "clinician_notes": f"Simulated session {s_num} ({rtype}).",
                "source_dataset": "synthetic_longitudinal_v1",
                "provenance": "simulated",
            }
            sessions.append(sess_row)
            patient_sessions.append(sess_row)

            if s_num in (1, 8, 16):
                stage = "baseline" if s_num == 1 else ("interim" if s_num == 8 else "followup")
                a_row = {
                    "assessment_id": f"{pid}_A{s_num:02d}",
                    "patient_id": pid,
                    "session_number": s_num,
                    "assessment_date": s_date,
                    "assessment_stage": stage,
                    "fma_le": min(34.0, round(base_fma + 6.5 * frac, 1)) if is_stroke else "",
                    "bbs": min(56.0, round(base_bbs + 8.0 * frac, 1)),
                    "mas_score": max(0.0, round(base_mas - (0.5 if frac > 0.7 else 0.0), 1)),
                    "fac": min(5, base_fac + (1 if frac > 0.6 else 0)) if is_stroke else "",
                    "lems": min(50.0, round(base_lems + 5.5 * frac, 1)) if not is_stroke else "",
                    "scim_iii": min(100.0, round(base_scim + 9.0 * frac, 1)) if not is_stroke else "",
                    "wisci_ii": min(20, base_wisci + (2 if frac > 0.7 else (1 if frac > 0.35 else 0))) if not is_stroke else "",
                    "sensory_score": round(rng.uniform(40, 85), 1) if not is_stroke else "",
                    "walk_10m_speed_ms": speed,
                    "walk_6m_dist_m": dist_6mwt,
                    "tug_sec": max(8.5, round(base_tug - 5.5 * frac, 1)),
                    "assistance_level": f"exo_{int(assist_pct)}pct",
                    "source_dataset": "synthetic_longitudinal_v1",
                    "provenance": "simulated",
                }
                assessments.append(a_row)
                patient_assessments.append(a_row)

        pdir = PATIENTS_DIR / pid
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")
        for fname, rows in [("sessions.csv", patient_sessions), ("assessments.csv", patient_assessments)]:
            with (pdir / fname).open("w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

    for name, rows in [
        ("longitudinal_patient_profiles.csv", profiles),
        ("longitudinal_assessments.csv", assessments),
        ("longitudinal_sessions.csv", sessions),
    ]:
        with (SIM_DIR / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    return profiles, assessments, sessions


def generate_cosmos_telemetry(sessions: list[dict]) -> list[dict]:
    rng = random.Random(42)
    telemetry_rows = []
    dt = 0.02  # 50 Hz
    op_hours = 120.0

    for s_idx, sess in enumerate(sessions[:12]):
        inject_fault = s_idx in (4, 9, 11)
        fault_type = (
            "WARN_THERMAL_DRIFT"
            if s_idx == 4
            else ("WARN_OVERCURRENT" if s_idx == 9 else ("ERR_ENCODER_SLIP" if s_idx == 11 else "NONE"))
        )
        assist = float(sess["exo_assist_pct"]) / 100.0
        cadence_hz = 0.75 + 0.15 * (1.0 - assist)
        prev_knee_l, prev_vel_l = None, None

        for step in range(200):
            t = round(step * dt, 3)
            phase = 2 * math.pi * cadence_hz * t
            op_hours += dt / 3600.0

            hip_l = round(18.0 * math.sin(phase) + 5.0 + rng.gauss(0, 0.3), 2)
            hip_r = round(18.0 * math.sin(phase + math.pi) + 5.0 + rng.gauss(0, 0.3), 2)
            knee_l = round(max(0.0, 32.0 * (1 - math.cos(phase)) * 0.85 + rng.gauss(0, 0.4)), 2)
            knee_r = round(max(0.0, 32.0 * (1 - math.cos(phase + math.pi)) * 0.85 + rng.gauss(0, 0.4)), 2)

            vel_l = round((knee_l - prev_knee_l) / dt, 2) if prev_knee_l is not None else 0.0
            acc_l = round((vel_l - prev_vel_l) / dt, 2) if prev_vel_l is not None else 0.0
            prev_knee_l, prev_vel_l = knee_l, vel_l

            torque = round(12.0 + 28.0 * assist * abs(math.sin(phase)) + rng.gauss(0, 0.8), 2)
            current = round(1.8 + 0.24 * torque + rng.gauss(0, 0.15), 2)
            temp = round(38.0 + 0.04 * step + rng.gauss(0, 0.2), 2)
            encoder = int(knee_l * 113.77)
            foot_l = round(max(0.0, 620.0 * math.sin(phase) + rng.gauss(0, 15.0)), 1)
            foot_r = round(max(0.0, 620.0 * math.sin(phase + math.pi) + rng.gauss(0, 15.0)), 1)
            imu_acc_z = round(1.0 + 0.22 * math.cos(2 * phase) + rng.gauss(0, 0.02), 3)
            imu_gyro_y = round(45.0 * math.cos(phase) + rng.gauss(0, 1.2), 2)
            batt_v = round(48.2 - 0.002 * step - 0.05 * s_idx + rng.gauss(0, 0.02), 2)
            err = "NONE"

            if inject_fault and step >= 120:
                err = fault_type
                if fault_type == "WARN_THERMAL_DRIFT":
                    temp = round(66.0 + 0.12 * (step - 120), 2)
                elif fault_type == "WARN_OVERCURRENT":
                    current = round(current + 7.5, 2)
                elif fault_type == "ERR_ENCODER_SLIP":
                    encoder += rng.randint(250, 600)

            telemetry_rows.append(
                {
                    "telemetry_id": f"{sess['session_id']}_T{step:04d}",
                    "session_id": sess["session_id"],
                    "patient_id": sess["patient_id"],
                    "timestamp_sec": t,
                    "robot_hip_angle_l_deg": hip_l,
                    "robot_hip_angle_r_deg": hip_r,
                    "robot_knee_angle_l_deg": knee_l,
                    "robot_knee_angle_r_deg": knee_r,
                    "calc_knee_ang_vel_deg_s": vel_l,
                    "calc_knee_ang_acc_deg_s2": acc_l,
                    "motor_current_a": current,
                    "motor_temp_c": temp,
                    "measured_motor_torque_nm": torque,
                    "encoder_ticks": encoder,
                    "foot_pressure_l_n": foot_l,
                    "foot_pressure_r_n": foot_r,
                    "imu_acc_z_g": imu_acc_z,
                    "imu_gyro_y_dps": imu_gyro_y,
                    "battery_voltage_v": batt_v,
                    "operating_hours": round(op_hours, 4),
                    "error_code": err,
                    "source_dataset": "cosmos_telemetry_simulated_unverified_v1",
                    "provenance": "simulated",
                }
            )

    with (SIM_DIR / "cosmos_telemetry.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(telemetry_rows[0].keys()))
        w.writeheader()
        w.writerows(telemetry_rows)

    return telemetry_rows


def generate_actuator_maintenance() -> list[dict]:
    rng = random.Random(99)
    events = []
    for h in range(0, 600, 2):
        wear = (h / 600.0) ** 2.4
        vib = round(0.18 + 1.45 * wear + rng.gauss(0, 0.03), 4)
        curr = round(4.2 + 3.8 * wear + rng.gauss(0, 0.12), 2)
        temp = round(41.0 + 29.0 * wear + rng.gauss(0, 0.6), 2)

        if h < 420:
            fault, sev, action = "normal", "normal", "routine_monitoring"
        elif h < 530:
            fault, sev, action = "bearing_wear_early_thermal_drift", "warning", "schedule_actuator_inspection"
        else:
            fault, sev, action = "actuator_degradation_overcurrent", "critical", "pause_device_replace_bearing"

        events.append(
            {
                "event_id": f"SIM_MAINT_{h:04d}",
                "device_id": "COSMOS_SIM_UNIT_01",
                "timestamp_sec": float(h * 3600),
                "operating_hours": float(h),
                "signal_source": "simulated_actuator_bench",
                "vibration_rms": vib,
                "motor_current_a": curr,
                "motor_temp_c": temp,
                "fault_label": fault,
                "severity": sev,
                "maintenance_action": action,
                "source_dataset": "cosmos_actuator_degradation_simulated_v1",
                "provenance": "simulated",
            }
        )

    with (SIM_DIR / "actuator_degradation.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(events[0].keys()))
        w.writeheader()
        w.writerows(events)

    return events


def main() -> None:
    profiles, assessments, sessions = generate_longitudinal_cohort()
    telemetry = generate_cosmos_telemetry(sessions)
    maint = generate_actuator_maintenance()
    print(
        f"Generated simulated datasets:\n"
        f"  Longitudinal cohort: {len(profiles)} patients (isolated in data/patients/), "
        f"{len(assessments)} clinical assessments, {len(sessions)} sessions\n"
        f"  Cosmos telemetry (unverified prototype): {len(telemetry)} rows\n"
        f"  Actuator maintenance degradation: {len(maint)} rows"
    )


if __name__ == "__main__":
    main()
