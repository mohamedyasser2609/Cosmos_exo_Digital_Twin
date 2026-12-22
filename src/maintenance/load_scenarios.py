import sqlite3
from pathlib import Path

import pandas as pd

from src.clinical.safety_rules import check_patient
from src.db import validate_single_patient_id
from src.maintenance.simulate_scenarios import (
    compute_asymmetry_pct,
    compute_fatigue_drop_pct,
    make_asymmetry,
    make_fatigue,
    make_normal_walk,
    make_thermal,
)

# Project root and default database path (matches scripts/ingest_all_to_db.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"

# Placeholder metadata used for the synthetic M5-1 scenario patient and sessions
PLACEHOLDER_PATIENT_ID = "SIM_NORM"
PLACEHOLDER_SOURCE = "cosmos_telemetry_simulated_unverified_v1"
DERIVED_COLUMNS_TO_DROP = ["calc_knee_ang_vel_deg_s", "calc_knee_ang_acc_deg_s2"]


def load_scenarios(
    db_path: Path | str,
    patient_id: str = PLACEHOLDER_PATIENT_ID,
    create_patient: bool = True,
) -> int:
    """Load all four simulated scenarios and gait summaries into SQLite safely (idempotent)."""
    patient_id = validate_single_patient_id(patient_id)
    # Build all four scenario DataFrames using the single provided patient_id
    scenarios = [
        ("normal", make_normal_walk(patient_id=patient_id)),
        ("asymmetry", make_asymmetry(patient_id=patient_id)),
        ("fatigue", make_fatigue(patient_id=patient_id)),
        ("thermal", make_thermal(patient_id=patient_id)),
    ]

    # Open the SQLite database and enforce foreign-key constraints
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        cur = con.cursor()

        # Insert the patient profile row only when create_patient is True
        if create_patient:
            cur.execute(
                """
                INSERT OR IGNORE INTO patient_profiles (
                    patient_id, condition, source_dataset, provenance, notes
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    patient_id,
                    "sci",
                    PLACEHOLDER_SOURCE,
                    "simulated",
                    "Synthetic placeholder patient for M5-1 scenario telemetry.",
                ),
            )

        # Insert one session row, one gait_measurements summary row, and 500 telemetry rows per scenario
        total_rows_processed = 0
        for session_num, (scenario_name, df) in enumerate(scenarios, start=1):
            session_id = str(df["session_id"].iloc[0])

            # Insert the parent rehabilitation_sessions row if it does not already exist
            cur.execute(
                """
                INSERT OR IGNORE INTO rehabilitation_sessions (
                    session_id, patient_id, session_number, therapy_type,
                    clinician_notes, source_dataset, provenance
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    session_id,
                    patient_id,
                    session_num,
                    "placeholder_m5_1_scenario",
                    f"Synthetic placeholder session for {scenario_name} scenario.",
                    PLACEHOLDER_SOURCE,
                    "simulated",
                ),
            )
            if not cur.execute(
                "SELECT 1 FROM rehabilitation_sessions WHERE patient_id = ? AND session_id = ?",
                (patient_id, session_id),
            ).fetchone():
                raise ValueError("Scenario session belongs to another patient")

            # Compute percentage asymmetry (22.0 for asymmetry; < 15.0 for normal, fatigue, thermal)
            symmetry_pct = compute_asymmetry_pct(df)
            peak_vel = round(float(df["calc_knee_ang_vel_deg_s"].abs().max()), 2)
            peak_acc = round(float(df["calc_knee_ang_acc_deg_s2"].abs().max()), 2)

            # Insert one summary row into gait_measurements (provenance="simulated", idempotent)
            cur.execute(
                """
                INSERT OR IGNORE INTO gait_measurements (
                    gait_id, patient_id, session_id, trial_name, activity,
                    sensor_type, sampling_hz, cadence_steps_min, symmetry_index,
                    peak_knee_ang_vel_deg_s, peak_knee_ang_acc_deg_s2,
                    source_dataset, provenance, measurement_protocol
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"{session_id}_GAIT",
                    patient_id,
                    session_id,
                    f"m5_1_{scenario_name}",
                    "exoskeleton_level_walk",
                    "simulated_exo_encoders",
                    50.0,
                    120.0,
                    symmetry_pct,
                    peak_vel,
                    peak_acc,
                    PLACEHOLDER_SOURCE,
                    "simulated",
                    "Synthetic M5-1 scenario summary",
                ),
            )

            # Drop derived knee velocity/acceleration columns that are not in exoskeleton_telemetry
            telemetry_df = df.drop(columns=DERIVED_COLUMNS_TO_DROP)
            cols = list(telemetry_df.columns)
            col_names = ", ".join(cols)
            placeholders = ", ".join(["?"] * len(cols))

            # Insert telemetry rows using INSERT OR IGNORE so running twice never duplicates rows
            sql = f"INSERT OR IGNORE INTO exoskeleton_telemetry ({col_names}) VALUES ({placeholders})"
            rows = [tuple(row) for row in telemetry_df.itertuples(index=False, name=None)]
            cur.executemany(sql, rows)
            total_rows_processed += len(rows)

        # Save all changes to the database
        con.commit()
    finally:
        # Always close the connection even if an error occurs
        con.close()

    return total_rows_processed


def evaluate_scenario_from_db(
    db_path: Path | str, session_id: str, *, patient_id: str = PLACEHOLDER_PATIENT_ID
) -> list[dict]:
    """Read a session's profile, gait summary, and telemetry from SQLite and run check_patient."""
    # Scenario-only databases are built directly from schema.sql and lack the SCI views.
    owner = (validate_single_patient_id(patient_id), session_id)
    con = sqlite3.connect(Path(db_path).resolve().as_uri() + "?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN")
        profile_row = con.execute(
            """
            SELECT p.*
            FROM patient_profiles p
            JOIN rehabilitation_sessions s ON p.patient_id = s.patient_id
            WHERE p.patient_id = ? AND s.session_id = ? AND p.condition = 'sci'
              AND s.provenance = 'simulated'
            """,
            owner,
        ).fetchone()
        if profile_row is None:
            raise ValueError("No simulated session for the requested patient")
        gait_row = con.execute(
            "SELECT * FROM gait_measurements WHERE patient_id = ? AND session_id = ?",
            owner,
        ).fetchone()
        telemetry_rows = [
            dict(r)
            for r in con.execute(
                "SELECT * FROM exoskeleton_telemetry WHERE patient_id = ? AND session_id = ? ORDER BY timestamp_sec",
                owner,
            ).fetchall()
        ]
    finally:
        con.close()

    # Build the dictionaries expected by check_patient
    profile_dict = dict(profile_row)
    gait_metrics = dict(gait_row) if gait_row is not None else {}

    # Follow the M3-1 / M6-3 app flow: compute fatigue_drop_pct from the session's 50 Hz telemetry rows
    if telemetry_rows:
        gait_metrics["fatigue_drop_pct"] = compute_fatigue_drop_pct(pd.DataFrame(telemetry_rows))

    # Run the real clinical and hardware safety rule engine
    return check_patient(
        profile=profile_dict,
        gait_metrics=gait_metrics,
        telemetry=telemetry_rows,
    )
