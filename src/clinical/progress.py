"""Shared dashboard and session assessment calculations."""
from typing import Any

# Published SCI MCID values (from knowledge/clinical_assessments_manual.json)
SCI_MCID_THRESHOLDS: dict[str, dict[str, Any]] = {
    "walk_10m_speed_ms": {"label": "10MWT Speed", "mcid": 0.10, "unit": "m/s", "higher_is_better": True},
    "walk_6m_dist_m": {"label": "6MWT Distance", "mcid": 45.8, "unit": "m", "higher_is_better": True},
    "lems": {"label": "LEMS", "mcid": 4.0, "unit": "pts", "higher_is_better": True},
    "wisci_ii": {"label": "WISCI-II", "mcid": 2.0, "unit": "levels", "higher_is_better": True},
    "scim_iii": {"label": "SCIM-III", "mcid": 4.0, "unit": "pts", "higher_is_better": True},
}

def compute_mcid_deltas(assessments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Compare a single patient's baseline vs latest assessment against SCI MCID cutoffs."""
    if not assessments:
        return []
    base = assessments[0]
    latest = assessments[-1]
    rows: list[dict[str, Any]] = []
    for col, meta in SCI_MCID_THRESHOLDS.items():
        v0 = base.get(col)
        v1 = latest.get(col)
        delta = (float(v1) - float(v0)) if (v0 is not None and v1 is not None) else None
        mcid = float(meta["mcid"])
        reached = bool(delta is not None and delta >= mcid)
        rows.append(
            {
                "metric_key": col,
                "metric": meta["label"],
                "unit": meta["unit"],
                "baseline": v0,
                "latest": v1,
                "delta": round(delta, 3) if delta is not None else None,
                "mcid_threshold": mcid,
                "meets_mcid": reached,
                "provenance": latest.get("provenance", base.get("provenance", "measured")),
            }
        )
    return rows
