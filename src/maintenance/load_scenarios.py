import sqlite3
from pathlib import Path

from src.maintenance.simulate_scenarios import (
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


def load_scenarios(db_path: Path | str) -> int:
    """Load all four simulated scenarios into SQLite safely (idempotent)."""
    # Build all four scenario DataFrames in memory
    scenarios = [
        ("normal", make_normal_walk()),
        ("asymmetry", make_asymmetry()),
        ("fatigue", make_fatigue()),
        ("thermal", make_thermal()),
    ]

    # Open the SQLite database and enforce foreign-key constraints
    con = sqlite3.connect(db_path)
    try:
        con.execute("PRAGMA foreign_keys = ON;")
        cur = con.cursor()

        # Insert the synthetic placeholder patient profile if it does not already exist
        cur.execute(
            """
            INSERT OR IGNORE INTO patient_profiles (
                patient_id, condition, source_dataset, provenance, notes
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                PLACEHOLDER_PATIENT_ID,
                "sci",
                PLACEHOLDER_SOURCE,
                "simulated",
                "Synthetic placeholder patient for M5-1 scenario telemetry.",
            ),
        )

        # Insert one placeholder session row and all telemetry rows for each scenario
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
                    PLACEHOLDER_PATIENT_ID,
                    session_num,
                    "placeholder_m5_1_scenario",
                    f"Synthetic placeholder session for {scenario_name} scenario.",
                    PLACEHOLDER_SOURCE,
                    "simulated",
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
