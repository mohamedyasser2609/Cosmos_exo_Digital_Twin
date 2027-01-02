"""Fast synthetic unit tests for scripts/bearing_improvement_experiment.py."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from scripts.bearing_improvement_experiment import (
    CWRU_FACTORS_6205,
    FOLD_ORDER,
    augment_windows,
    evaluate_verdict,
    extract_envelope_features,
    make_loso_folds,
    paired_bootstrap_ci,
    render_experiment_markdown,
)


def test_loso_folds_are_file_disjoint_across_all_folds() -> None:
    fake_records = [
        {"path": Path("Normal/97_Normal_0.mat"), "rel_path": "Normal/97_Normal_0.mat", "label": "Normal", "fault_size": "none"},
        {"path": Path("Normal/98_Normal_1.mat"), "rel_path": "Normal/98_Normal_1.mat", "label": "Normal", "fault_size": "none"},
        {"path": Path("Normal/99_Normal_2.mat"), "rel_path": "Normal/99_Normal_2.mat", "label": "Normal", "fault_size": "none"},
        {"path": Path("Normal/100_Normal_3.mat"), "rel_path": "Normal/100_Normal_3.mat", "label": "Normal", "fault_size": "none"},
    ]
    for cls in ("IR", "B", "OR"):
        for fsize in ("007", "014", "021", "028"):
            if cls == "OR" and fsize == "028":
                continue
            rel = f"12k_Drive_End_Bearing_Fault_Data/{cls}/{fsize}/{cls}_{fsize}_0.mat"
            fake_records.append({"path": Path(rel), "rel_path": rel, "label": cls, "fault_size": fsize})

    folds = make_loso_folds(fake_records)
    assert tuple(folds.keys()) == FOLD_ORDER
    for fsize in FOLD_ORDER:
        train_recs, test_recs = folds[fsize]
        train_paths = {r["rel_path"] for r in train_recs}
        test_paths = {r["rel_path"] for r in test_recs}
        assert train_paths.isdisjoint(test_paths)
        assert len(train_paths) + len(test_paths) == len(fake_records)
        assert all(r["fault_size"] in (fsize, "none") for r in test_recs)


def test_augment_windows_leaves_test_windows_untouched() -> None:
    rng = np.random.default_rng(42)
    train_win = np.ones((4, 2048), dtype=np.float64) * 2.0
    test_win = np.ones((3, 2048), dtype=np.float64) * 5.0
    test_copy = test_win.copy()

    aug_train = augment_windows(train_win, rng)
    assert aug_train.shape == train_win.shape
    assert not np.allclose(aug_train, train_win)
    # Test array is never passed to augment_windows and remains identical
    assert np.array_equal(test_win, test_copy)


def test_envelope_features_have_length_8_and_are_finite() -> None:
    t = np.arange(2048, dtype=np.float64) / 12000.0
    sig = np.sin(2.0 * np.pi * 3500.0 * t) * (1.0 + 0.5 * np.sin(2.0 * np.pi * 160.0 * t))
    feats = extract_envelope_features(sig, shaft_hz=1772.0 / 60.0, factors=CWRU_FACTORS_6205)
    assert feats.shape == (8,)
    assert np.all(np.isfinite(feats))


def test_same_scores_give_no_demonstrated_improvement() -> None:
    scores = np.array([0.8, 0.5, 0.9, 0.4, 0.7], dtype=np.float64)
    boot = paired_bootstrap_ci(scores, scores, n_boot=500, seed=42)
    assert boot["mean_diff"] == 0.0
    assert boot["ci_99_low"] == 0.0
    assert evaluate_verdict(0.60, 0.60, boot) == "no demonstrated improvement"


def test_render_experiment_markdown_is_deterministic() -> None:
    fake_fold = {
        "macro_f1_4class": 0.5,
        "macro_f1_3class_faults": 0.4,
        "ir_recall": 0.2,
        "per_class": {
            "Normal": {"f1": 0.9},
            "IR": {"f1": 0.2},
            "B": {"f1": 0.5},
            "OR": {"f1": 0.4},
        },
    }
    fake_variant = {
        "folds": {"007": fake_fold, "014": fake_fold, "021": fake_fold},
        "mean": {
            "macro_f1_4class": 0.5,
            "macro_f1_3class_faults": 0.4,
            "ir_recall": 0.2,
            "per_class_f1": {"Normal": 0.9, "IR": 0.2, "B": 0.5, "OR": 0.4},
        },
    }
    fake_comp = {
        "delta_macro_f1_4class": 0.0,
        "bootstrap_99": {"mean_diff": 0.0, "ci_99_low": 0.0, "ci_99_high": 0.0},
        "verdict": "no demonstrated improvement",
    }
    fake_results = {
        "fallback_rpm_files": ["Normal/98_Normal_1.mat"],
        "variants": {v: fake_variant for v in ("V0", "V1", "V2", "V3", "V4")},
        "comparisons_vs_v0": {v: fake_comp for v in ("V1", "V2", "V3", "V4")},
    }
    md1 = render_experiment_markdown(fake_results)
    md2 = render_experiment_markdown(fake_results)
    assert md1 == md2
    assert "no demonstrated improvement" in md1
