"""
Tests for Member 4 (Hany) Week 1 deliverables:
  - M4-1: scripts/audit_data_suitability.py -> docs/demo_cases.md
  - M4-2: src/ui/data_access.py & src/ui/app.py (4-tab Streamlit clinical cockpit)
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.audit_data_suitability import (
    DEFAULT_DB_PATH,
    SHOWCASE_IDS,
    audit_sci_cohort,
    render_demo_cases_markdown,
)
from src.ui.data_access import (
    compute_day1_prior_bands,
    compute_mcid_deltas,
    list_active_sci_patients,
    load_device_limits,
    load_maintenance_events,
    load_prototype_telemetry_sessions,
    load_sci_priors,
    load_single_sci_patient_bundle,
    validate_single_patient_id,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def test_m4_1_audit_covers_42_sci_and_all_4_showcase_cases() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    audit = audit_sci_cohort()
    assert audit["integrity_check"] == "ok"
    assert audit["fk_violations"] == 0
    assert audit["n_sci_patients"] == 42
    assert audit["n_measured_sci"] == 27
    assert audit["n_simulated_sci"] == 15
    assert audit["missing_showcase"] == []
    assert set(audit["showcase"].keys()) == set(SHOWCASE_IDS)

    # EXOSTIM_S04 has T4 (<= T6 vigil) and max MAS = 2.5; EXOSTIM_S15 has MAS = 3.0 -> FLAG_SPASTICITY
    s04 = audit["showcase"]["EXOSTIM_S04"]
    assert s04["t6_vigil"] is True
    assert s04["max_mas"] == 2.5
    s15 = next(p for p in audit["patient_audits"] if p["patient_id"] == "EXOSTIM_S15")
    assert any(a["id"] == "FLAG_SPASTICITY" for a in s15["alerts"])

    # EXOSTIM_S03 has dorsal level D10 -> must NOT be >= T6
    s03 = audit["showcase"]["EXOSTIM_S03"]
    assert s03["profile"]["injury_level"] == "D10"
    assert s03["t6_vigil"] is False

    md = render_demo_cases_markdown(audit)
    for pid in SHOWCASE_IDS:
        assert pid in md
    assert "Phase-2 Stroke Preserved Intact" in md


def test_m4_2_patient_selector_isolates_sci_and_rejects_multi_patient_queries() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    patients = list_active_sci_patients()
    assert len(patients) == 42
    assert all(p["condition"] == "sci" for p in patients)
    assert patients[0]["patient_id"] == "EXOSTIM_S01"

    for bad_id in ("", "   ", "*", "EXOSTIM_%", "EXOSTIM_S01,EXOSTIM_S03", None, 123):
        with pytest.raises(ValueError):
            validate_single_patient_id(bad_id)

    # Stroke patients must be rejected by Phase-1 SCI loader
    with pytest.raises(ValueError):
        load_single_sci_patient_bundle("SIM_P001")


@pytest.mark.parametrize("pid", SHOWCASE_IDS)
def test_m4_2_showcase_bundles_load_cleanly(pid: str) -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    bundle = load_single_sci_patient_bundle(pid)
    assert bundle["patient_id"] == pid
    assert bundle["profile"]["condition"] == "sci"
    assert len(bundle["assessments"]) >= 3
    assert len(bundle["sessions"]) >= 3

    mcid_rows = compute_mcid_deltas(bundle["assessments"])
    assert len(mcid_rows) == 5

    priors = load_sci_priors()
    bands = compute_day1_prior_bands(bundle["assessments"], priors, arm="tscs")
    assert len(bands) >= 4
    for b in bands:
        assert b["ci_lower_80"] <= b["predicted_mean"] <= b["ci_upper_80"]
        assert b["provenance"] == "published_aggregate"


def test_m4_2_exostim_s01_meets_mcid_and_thresholds_not_hardcoded() -> None:
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    s01 = load_single_sci_patient_bundle("EXOSTIM_S01")
    mcid_map = {r["metric_key"]: r for r in compute_mcid_deltas(s01["assessments"])}
    assert mcid_map["lems"]["delta"] == 10.0
    assert mcid_map["lems"]["meets_mcid"] is True

    limits = load_device_limits()
    assert limits["metadata"]["hardware_threshold_provenance"] == "simulated_demo_threshold"
    assert limits["hardware_limits"]["motor_temp_max_c"] == 65.0
    assert limits["hardware_limits"]["motor_current_peak_a"] == 12.0

    proto = load_prototype_telemetry_sessions()
    assert proto["provenance"] == "simulated"
    assert len(proto["sessions_meta"]) > 0

    maint = load_maintenance_events()
    assert len(maint) > 0


def test_m4_2_ui_has_zero_external_cdn_links() -> None:
    app_text = (PROJECT_ROOT / "src" / "ui" / "app.py").read_text(encoding="utf-8")
    assert "http://" not in app_text
    assert "https://" not in app_text


def test_m4_2_streamlit_app_switches_across_all_4_showcase_cases(monkeypatch) -> None:
    """Smoke-test src/ui/app.py end-to-end across all 4 showcase SCI patients using AppTest."""
    if not DEFAULT_DB_PATH.is_file():
        pytest.skip("exo_digital_twin.db not present")

    from streamlit.testing.v1 import AppTest

    for name in ("COSMOS_API_URL", "COSMOS_TOKEN_FILE", "COSMOS_GRANTS_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COSMOS_DIRECT_DEMO", "1")
    at = AppTest.from_file(str(PROJECT_ROOT / "src" / "ui" / "app.py"), default_timeout=20)
    at.run()
    assert not at.exception

    tab_labels = [t.label for t in at.tabs]
    assert tab_labels == [
        "1. Overview & Safety",
        "2. 3D Gait & Biomechanics",
        "3. Recovery Forecast & Therapy Plans",
        "4. Exoskeleton Hardware Health",
    ]

    for pid in SHOWCASE_IDS:
        at.sidebar.selectbox[0].select(pid).run()
        assert not at.exception, f"UI raised exception when switching to {pid}"
        assert at.sidebar.selectbox[0].value == pid


def test_dashboard_requires_explicit_access(monkeypatch):
    from streamlit.testing.v1 import AppTest

    for name in ("COSMOS_API_URL", "COSMOS_TOKEN_FILE", "COSMOS_GRANTS_DIR", "COSMOS_DIRECT_DEMO"):
        monkeypatch.delenv(name, raising=False)
    app = AppTest.from_file(str(PROJECT_ROOT / "src" / "ui" / "app.py"))
    app.run()
    assert not app.exception and not app.sidebar.selectbox
    assert "Direct access disabled" in app.error[0].value

    monkeypatch.setenv("COSMOS_DIRECT_DEMO", "1")
    monkeypatch.setenv("COSMOS_API_URL", "http://127.0.0.1:8000/api/v1")
    app.run()
    assert not app.exception and not app.sidebar.selectbox
    assert "directory unavailable" in app.error[0].value
