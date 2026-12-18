"""Throwaway standalone Streamlit preview for Tab 4 (M5-4)."""

import sqlite3
import sys
from pathlib import Path
from typing import Any

import streamlit as st

# Add the repository root to sys.path so `src.*` imports resolve when run via `streamlit run`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ui.tab_hardware import render_tab_hardware

DB_PATH = PROJECT_ROOT / "data" / "exo_digital_twin.db"


def load_sim_p001_proto_telemetry(db_path: Path = DB_PATH) -> dict[str, Any] | None:
    """Read SIM_P001 prototype telemetry sessions from SQLite in read-only mode."""
    # Fall back cleanly when the database file does not exist
    if not db_path.is_file():
        return None

    # Open the SQLite database strictly read-only via URI mode=ro
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
        con.row_factory = sqlite3.Row
    except sqlite3.Error:
        return None

    try:
        # Summarize each SIM_P001 session in exoskeleton_telemetry
        sess_meta = [
            dict(r)
            for r in con.execute(
                """
                SELECT session_id, patient_id, COUNT(*) AS n_samples,
                       ROUND(MAX(motor_temp_c), 2) AS max_temp_c,
                       ROUND(MAX(motor_current_a), 2) AS max_current_a,
                       GROUP_CONCAT(DISTINCT CASE WHEN error_code != 'NONE' THEN error_code END) AS fault_codes
                FROM exoskeleton_telemetry
                WHERE patient_id = 'SIM_P001'
                GROUP BY session_id, patient_id
                ORDER BY session_id ASC
                """
            ).fetchall()
        ]
        if not sess_meta:
            return None

        # Load the ordered 50 Hz telemetry rows for each SIM_P001 session
        by_session: dict[str, list[dict[str, Any]]] = {}
        for meta in sess_meta:
            sid = meta["session_id"]
            by_session[sid] = [
                dict(r)
                for r in con.execute(
                    """
                    SELECT * FROM exoskeleton_telemetry
                    WHERE session_id = ? AND patient_id = 'SIM_P001'
                    ORDER BY timestamp_sec ASC
                    """,
                    (sid,),
                ).fetchall()
            ]
    except sqlite3.Error:
        return None
    finally:
        con.close()

    return {
        "provenance": "simulated",
        "sessions_meta": sess_meta,
        "by_session": by_session,
    }


# Configure the preview page, load SIM_P001 prototype sessions if available, and render Tab 4
st.set_page_config(page_title="Tab 4 Hardware Preview", layout="wide")
proto_telem = load_sim_p001_proto_telemetry()
if proto_telem is None:
    st.info(
        "Database or SIM_P001 prototype telemetry unavailable; showing M5-1 simulated scenarios only."
    )

render_tab_hardware(proto_telem=proto_telem)
