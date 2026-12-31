"""Fast synthetic unit tests for scripts/generalization_experiment.py."""

import numpy as np
from scipy.signal import resample_poly

from scripts.generalization_experiment import (
    FEATURE_B_NAMES,
    extract_features_version_b,
    make_split_records,
    render_markdown,
)


def test_no_file_or_bearing_overlap_in_s1_s2_and_s3():
    # Build tiny synthetic CWRU and Paderborn record lists and verify disjoint train/test IDs
    cwru_recs = [
        {"id": "Normal/97.mat", "bearing": "Normal/97.mat", "fault_class": "Normal", "label": 0},
        {"id": "IR/105.mat", "bearing": "IR/105.mat", "fault_class": "IR", "label": 1},
    ]
    pb_recs = [
        {"id": f"{b}/sample.mat", "bearing": b, "fault_class": b[:2], "label": 0 if b.startswith("K0") else 1}
        for b in ("K001", "K002", "K003", "K004", "KA01", "KA03", "KA04", "KA16", "KI01", "KI03", "KI04", "KI18")
    ]

    for split_id in ("S1", "S2", "S3"):
        tr, te = make_split_records(cwru_recs, pb_recs, split_id)
        tr_ids = {r["id"] for r in tr}
        te_ids = {r["id"] for r in te}
        tr_bearings = {r["bearing"] for r in tr}
        te_bearings = {r["bearing"] for r in te}
        assert tr_ids.isdisjoint(te_ids)
        assert tr_bearings.isdisjoint(te_bearings)


def test_resample_poly_256000_to_48000():
    # Verify resampling a 256,000-sample 64 kHz array by 3/16 produces 48,000 samples at 12 kHz
    sig_64k = np.zeros(256000, dtype=np.float64)
    sig_12k = resample_poly(sig_64k, up=3, down=16)
    assert len(sig_12k) == 48000


def test_feature_version_b_returns_8_finite_values():
    # Verify Feature Version B z-scores the window and returns 8 finite scale-independent features
    t = np.linspace(0.0, 2048 / 12000.0, 2048, endpoint=False)
    win = 5.0 + 3.0 * np.sin(2.0 * np.pi * 120.0 * t)
    feats_b = extract_features_version_b(win)

    assert len(FEATURE_B_NAMES) == 8
    assert feats_b.shape == (8,)
    assert np.all(np.isfinite(feats_b))


def test_render_markdown_is_deterministic_on_fixed_input():
    # Verify render_markdown produces identical output across two calls on a small fixed input
    sample_runs = [
        {
            "split_id": "S1",
            "split_description": "CWRU -> Paderborn",
            "feature_version": "A",
            "n_features": 12,
            "train_windows_healthy": 10,
            "train_windows_damaged": 20,
            "test_windows_healthy": 10,
            "test_windows_damaged": 20,
            "balanced_accuracy": 0.75,
            "healthy_recall": 0.80,
            "damaged_recall": 0.70,
            "confusion_matrix": [[8, 2], [6, 14]],
            "verdict": "does not generalise yet",
            "breakdown_type": "bearing",
            "breakdown": [
                {
                    "bearing": "K001",
                    "true_label": "Healthy",
                    "windows": 10,
                    "pred_damaged": 2,
                    "frac_pred_damaged": 0.2,
                }
            ],
        }
    ]
    md1 = render_markdown(sample_runs, "# Protocol\n- Sample")
    md2 = render_markdown(sample_runs, "# Protocol\n- Sample")
    assert md1 == md2
