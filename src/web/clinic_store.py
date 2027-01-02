"""
Local Clinician Overlay Store (`data/clinic_local_entries.json`).

Allows physiotherapists to interactively:
  1. Add new clinic patients (`CLINIC_P001`, `CLINIC_P002`, ...)
  2. Log new clinical assessment visits for `CLINIC_*` patients
  3. Complete/update the 10-item pre-session crutch-exoskeleton safety screening

Strictly read-only with respect to `data/exo_digital_twin.db` and historical
`EXOSTIM_*` / `SIM_*` records, while maintaining N=1 patient isolation.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from src.ai.a2_context import analyze_patient_context
from src.clinical.safety_rules import (
    DEFAULT_LIMITS_PATH,
    SCREENING_ITEMS,
    evaluate_clearance,
    filter_safe_plans,
    is_lesion_at_or_above_t6,
)
from src.ui.data_access import (
    PROJECT_ROOT,
    WEEK1_SAMPLE_FITT_PLANS,
    validate_single_patient_id,
)

DEFAULT_CLINIC_STORE_PATH = PROJECT_ROOT / "data" / "clinic_local_entries.json"

_STORE_LOCK = threading.Lock()
_CLINIC_ID_RE = re.compile(r"^CLINIC_P(\d+)$", re.IGNORECASE)

_ALLOWED_ASSESSMENT_FIELDS: tuple[str, ...] = (
    "lems",
    "walk_10m_speed_ms",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "scim_iii",
    "mas_score",
    "assistance_level",
    "notes",
)


def is_clinic_patient_id(patient_id: str) -> bool:
    return bool(isinstance(patient_id, str) and patient_id.strip().upper().startswith("CLINIC_"))


def normalize_screening_value(raw: Any) -> str:
    """Normalize boolean/None/string screening input to 'cleared' | 'contraindicated' | 'unknown'."""
    if raw is True:
        return "cleared"
    if raw is False:
        return "contraindicated"
    if raw is None:
        return "unknown"
    if isinstance(raw, str):
        val = raw.strip().lower()
        if val in ("cleared", "pass", "true", "yes", "ok"):
            return "cleared"
        if val in ("contraindicated", "blocked", "fail", "false", "no", "present", "positive"):
            return "contraindicated"
        if val in ("unknown", "not_assessed", "not assessed", "pending", ""):
            return "unknown"
    raise ValueError(f"Invalid screening state value: {raw!r}")


def normalize_screening_dict(
    screening: Mapping[str, Any] | None,
    *,
    existing: Mapping[str, str] | None = None,
) -> dict[str, str]:
    out = {item: (existing.get(item, "unknown") if existing else "unknown") for item in SCREENING_ITEMS}
    if not screening:
        return out
    for key, val in screening.items():
        if key not in SCREENING_ITEMS:
            raise ValueError(f"Unknown screening item: {key!r}")
        out[key] = normalize_screening_value(val)
    return out


def _read_store(store_path: Path = DEFAULT_CLINIC_STORE_PATH) -> dict[str, Any]:
    if not store_path.is_file():
        return {"schema_version": "1.0", "patients": {}}
    try:
        data = json.loads(store_path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("patients"), dict):
            return data
    except Exception:
        pass
    return {"schema_version": "1.0", "patients": {}}


def _write_store_atomic(data: dict[str, Any], store_path: Path = DEFAULT_CLINIC_STORE_PATH) -> None:
    store_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".clinic_store_", suffix=".tmp", dir=str(store_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, store_path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _sanitize_assessment(
    raw: Mapping[str, Any],
    *,
    patient_id: str,
    session_number: int,
    stage: str | None = None,
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    cleaned: dict[str, Any] = {
        "assessment_id": f"{patient_id}_A{session_number:02d}",
        "patient_id": patient_id,
        "session_number": int(session_number),
        "assessment_stage": (stage or raw.get("assessment_stage") or ("baseline" if session_number == 1 else f"visit_{session_number}")),
        "recorded_at": now_iso,
        "provenance": "clinician_entered",
    }
    numeric_bounds: dict[str, tuple[float, float]] = {
        "lems": (0.0, 50.0),
        "walk_10m_speed_ms": (0.0, 4.0),
        "walk_6m_dist_m": (0.0, 1000.0),
        "tug_sec": (0.0, 300.0),
        "wisci_ii": (0.0, 20.0),
        "scim_iii": (0.0, 100.0),
        "mas_score": (0.0, 4.0),
    }
    for fld in _ALLOWED_ASSESSMENT_FIELDS:
        val = raw.get(fld)
        if val is None or val == "":
            continue
        if fld in numeric_bounds:
            lo, hi = numeric_bounds[fld]
            fval = float(val)
            if fval < lo or fval > hi:
                raise ValueError(f"{fld} must be between {lo:g} and {hi:g} (got {fval}).")
            cleaned[fld] = round(fval, 3)
        else:
            cleaned[fld] = str(val).strip()[:500]
    return cleaned


def list_clinic_patients(store_path: Path = DEFAULT_CLINIC_STORE_PATH) -> list[dict[str, Any]]:
    """Return summary rows for clinician-created local patients (`CLINIC_P001`, ...)."""
    with _STORE_LOCK:
        store = _read_store(store_path)
    out: list[dict[str, Any]] = []
    for pid in sorted(store["patients"].keys()):
        entry = store["patients"][pid]
        prof = dict(entry.get("profile") or {})
        out.append(
            {
                "patient_id": pid,
                "condition": prof.get("condition", "sci"),
                "age": prof.get("age"),
                "sex": prof.get("sex"),
                "injury_level": prof.get("injury_level"),
                "ais_grade": prof.get("ais_grade"),
                "time_since_onset_days": prof.get("time_since_onset_days"),
                "source_dataset": "clinic_local_overlay",
                "provenance": "clinician_entered",
                "is_clinic_patient": True,
                "is_showcase": False,
                "showcase_label": None,
            }
        )
    return out


def create_clinic_patient(
    profile_data: Mapping[str, Any],
    baseline_assessment: Mapping[str, Any] | None = None,
    screening: Mapping[str, Any] | None = None,
    *,
    store_path: Path = DEFAULT_CLINIC_STORE_PATH,
) -> str:
    """Validate and atomically persist a new `CLINIC_P###` patient."""
    age = int(profile_data["age"])
    if age < 14 or age > 105:
        raise ValueError("Age must be between 14 and 105.")
    sex = str(profile_data.get("sex") or "").strip().upper()
    if sex not in ("M", "F", "OTHER", "UNKNOWN"):
        raise ValueError("Sex must be 'M', 'F', 'OTHER', or 'UNKNOWN'.")
    injury_level = str(profile_data.get("injury_level") or "").strip().upper()
    if not injury_level or len(injury_level) > 12:
        raise ValueError("injury_level is required (e.g., C6, T8, T10, L1).")
    ais_grade = str(profile_data.get("ais_grade") or "").strip().upper()
    if ais_grade not in ("A", "B", "C", "D"):
        raise ValueError("ais_grade must be one of A, B, C, D.")
    days_raw = profile_data.get("days_post_injury", profile_data.get("time_since_onset_days"))
    days_post = int(days_raw) if days_raw is not None and days_raw != "" else None
    if days_post is not None and (days_post < 0 or days_post > 30000):
        raise ValueError("days_post_injury must be >= 0.")

    norm_screening = normalize_screening_dict(screening)

    with _STORE_LOCK:
        store = _read_store(store_path)
        existing_nums = [
            int(m.group(1))
            for pid in store["patients"].keys()
            for m in [_CLINIC_ID_RE.match(pid)]
            if m
        ]
        next_num = max(existing_nums, default=0) + 1
        pid = f"CLINIC_P{next_num:03d}"

        profile = {
            "patient_id": pid,
            "condition": "sci",
            "age": age,
            "sex": sex,
            "injury_level": injury_level,
            "ais_grade": ais_grade,
            "time_since_onset_days": days_post,
            "source_dataset": "clinic_local_overlay",
            "provenance": "clinician_entered",
            "notes": str(profile_data.get("notes") or "").strip()[:500],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "screening": norm_screening,
        }

        assessments: list[dict[str, Any]] = []
        if baseline_assessment:
            has_any_metric = any(
                baseline_assessment.get(k) not in (None, "")
                for k in _ALLOWED_ASSESSMENT_FIELDS
            )
            if has_any_metric:
                assessments.append(
                    _sanitize_assessment(
                        baseline_assessment,
                        patient_id=pid,
                        session_number=1,
                        stage="baseline",
                    )
                )

        store["patients"][pid] = {
            "profile": profile,
            "assessments": assessments,
            "doctor_reports": [],
        }
        _write_store_atomic(store, store_path)
    return pid


def add_clinic_assessment(
    patient_id: str,
    assessment_data: Mapping[str, Any],
    *,
    store_path: Path = DEFAULT_CLINIC_STORE_PATH,
) -> dict[str, Any]:
    """Append a new clinical assessment visit for a `CLINIC_*` patient only."""
    pid = validate_single_patient_id(patient_id)
    if not is_clinic_patient_id(pid):
        raise PermissionError(
            f"Cannot modify historical/simulated trial record {pid!r}. "
            "New clinical assessments can only be logged for CLINIC_* patients."
        )

    with _STORE_LOCK:
        store = _read_store(store_path)
        entry = store["patients"].get(pid)
        if entry is None:
            raise KeyError(f"Clinic patient {pid!r} not found.")
        existing = entry.setdefault("assessments", [])
        next_sess = max((int(a.get("session_number") or 0) for a in existing), default=0) + 1
        new_row = _sanitize_assessment(
            assessment_data,
            patient_id=pid,
            session_number=next_sess,
            stage=assessment_data.get("assessment_stage"),
        )
        existing.append(new_row)
        _write_store_atomic(store, store_path)
    return new_row


def update_clinic_screening(
    patient_id: str,
    screening_dict: Mapping[str, Any],
    *,
    store_path: Path = DEFAULT_CLINIC_STORE_PATH,
) -> dict[str, str]:
    """Update the 10-item crutch-exoskeleton pre-session safety screening for a `CLINIC_*` patient."""
    pid = validate_single_patient_id(patient_id)
    if not is_clinic_patient_id(pid):
        raise PermissionError(
            f"Cannot modify historical/simulated trial record {pid!r}. "
            "Interactive screening updates are restricted to CLINIC_* patients."
        )

    with _STORE_LOCK:
        store = _read_store(store_path)
        entry = store["patients"].get(pid)
        if entry is None:
            raise KeyError(f"Clinic patient {pid!r} not found.")
        prof = entry["profile"]
        updated = normalize_screening_dict(screening_dict, existing=prof.get("screening"))
        prof["screening"] = updated
        prof["screening_updated_at"] = datetime.now(timezone.utc).isoformat()
        _write_store_atomic(store, store_path)
    return updated


def add_clinic_signoff(
    patient_id: str,
    report_row: Mapping[str, Any],
    *,
    store_path: Path = DEFAULT_CLINIC_STORE_PATH,
) -> None:
    """Persist clinician sign-off for a `CLINIC_*` patient inside the local overlay store."""
    pid = validate_single_patient_id(patient_id)
    with _STORE_LOCK:
        store = _read_store(store_path)
        entry = store["patients"].get(pid)
        if entry is None:
            raise KeyError(f"Clinic patient {pid!r} not found.")
        entry.setdefault("doctor_reports", []).insert(0, dict(report_row))
        _write_store_atomic(store, store_path)


def get_clinic_patient_bundle(
    patient_id: str,
    *,
    store_path: Path = DEFAULT_CLINIC_STORE_PATH,
    limits_path: Path = DEFAULT_LIMITS_PATH,
) -> dict[str, Any]:
    """
    Build the exact same single-patient bundle shape as `load_single_sci_patient_bundle()`,
    evaluating `src.clinical.safety_rules` (`evaluate_clearance` / `check_patient`),
    filtering `WEEK1_SAMPLE_FITT_PLANS`, and computing Stage 1 `a2_context`.
    """
    pid = validate_single_patient_id(patient_id)
    with _STORE_LOCK:
        store = _read_store(store_path)
        entry = store["patients"].get(pid)
    if entry is None:
        raise KeyError(f"Clinic patient {pid!r} not found.")

    prof = dict(entry["profile"])
    prof["screening"] = normalize_screening_dict(prof.get("screening"))
    assessments = [dict(a) for a in (entry.get("assessments") or [])]
    latest_assessment = assessments[-1] if assessments else {}

    clearance_info = evaluate_clearance(
        profile=prof,
        latest_assessment=latest_assessment,
        gait_metrics=None,
        telemetry=None,
        limits_path=limits_path,
    )
    alerts = clearance_info["alerts"]
    is_safe = not any(bool(a.get("blocks_exoskeleton")) for a in alerts)
    plan_gate = filter_safe_plans(WEEK1_SAMPLE_FITT_PLANS, alerts)

    a2_context: dict[str, Any] = {}
    try:
        a2_context = analyze_patient_context(prof, assessments, forecast_summary=None)
    except Exception:
        a2_context = {}

    return {
        "patient_id": pid,
        "profile": prof,
        "assessments": assessments,
        "sessions": [],
        "gait_measurements": [],
        "patient_telemetry": [],
        "doctor_reports": [dict(r) for r in (entry.get("doctor_reports") or [])],
        "t6_vigil": is_lesion_at_or_above_t6(prof.get("injury_level")),
        "clearance": clearance_info["clearance"],
        "is_safe_for_exoskeleton": is_safe,
        "gait_status": clearance_info["gait_status"],
        "telemetry_status": clearance_info["telemetry_status"],
        "alerts": alerts,
        "plan_gate": plan_gate,
        "a2_context": a2_context,
        "is_demo": False,
        "is_clinic_patient": True,
        "screening_catalog": [
            {"key": k, "label": label, "state": prof["screening"].get(k, "unknown")}
            for k, label in SCREENING_ITEMS.items()
        ],
    }
