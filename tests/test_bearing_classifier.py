"""Unit tests for M5-2 CWRU bearing vibration feature extractor and fault classifier."""

import json
import re
from pathlib import Path

import joblib
import numpy as np
import scipy.io as sio

from src.maintenance.bearing_classifier import (
    CLASS_NAMES,
    CWRU_DATASET_DIR,
    FEATURE_NAMES,
    FEATURE_NAMES_V1,
    METRICS_OUT_PATH,
    MODEL_OUT_PATH,
    WINDOW_SIZE,
    extract_features,
    extract_features_v1,
    is_48khz_file,
    list_cwru_files,
    load_signal,
    make_split_a,
    make_split_b,
    make_windows,
)


def test_no_file_leakage_between_train_and_test_in_either_split():
    # Verify no .mat file path ever appears in both train and test for Split (a) or Split (b)
    records = list_cwru_files(CWRU_DATASET_DIR)
    assert len(records) == 161

    for split_fn in (make_split_a, make_split_b):
        train_recs, test_recs = split_fn(records)
        train_paths = {r["rel_path"] for r in train_recs}
        test_paths = {r["rel_path"] for r in test_recs}
        assert train_paths.isdisjoint(test_paths)
        assert len(train_paths) + len(test_paths) == len(records)


def test_extract_features_returns_12_finite_numbers():
    # Verify extract_features returns exactly 12 finite floating-point numbers on a real window
    records = list_cwru_files(CWRU_DATASET_DIR)
    sig = load_signal(records[0]["path"])
    windows = make_windows(sig)
    feats = extract_features(windows[0])

    assert len(FEATURE_NAMES) == 12
    assert feats.shape == (12,)
    assert np.all(np.isfinite(feats))


def test_48khz_files_are_downsampled_to_12khz_before_windowing():
    # Verify both 48k_Drive_End and Normal files are decimated by 4x before windowing
    records = list_cwru_files(CWRU_DATASET_DIR)
    sample_48k = next(r for r in records if r["top_folder"] == "48k_Drive_End_Bearing_Fault_Data")
    sample_normal = next(r for r in records if r["top_folder"] == "Normal")
    sample_12k = next(r for r in records if r["top_folder"] == "12k_Drive_End_Bearing_Fault_Data")

    for rec in (sample_48k, sample_normal):
        assert is_48khz_file(rec["path"]) is True
        mat = sio.loadmat(rec["path"])
        match = re.match(r"^(\d+)", rec["path"].stem)
        padded = f"X{int(match.group(1)):03d}_DE_time"
        de_keys = sorted(k for k in mat.keys() if k.endswith("_DE_time"))
        key = padded if padded in de_keys else de_keys[0]
        raw_len = int(mat[key].size)

        loaded = load_signal(rec["path"])
        expected_len = int(np.ceil(raw_len / 4))
        assert abs(len(loaded) - expected_len) <= 1

    # Verify 12 kHz files are not decimated further
    assert is_48khz_file(sample_12k["path"]) is False
    mat_12k = sio.loadmat(sample_12k["path"])
    key_12k = next(k for k in mat_12k.keys() if k.endswith("_DE_time"))
    assert len(load_signal(sample_12k["path"])) == int(mat_12k[key_12k].size)


def test_all_four_classes_appear_in_training_set_of_both_splits():
    # Verify Normal, IR, B, and OR are all represented in train (and test) for both splits
    records = list_cwru_files(CWRU_DATASET_DIR)
    for split_fn in (make_split_a, make_split_b):
        train_recs, test_recs = split_fn(records)
        train_classes = {r["label"] for r in train_recs}
        test_classes = {r["label"] for r in test_recs}
        assert train_classes == set(CLASS_NAMES)
        assert test_classes == set(CLASS_NAMES)


def test_saved_model_loads_and_predicts():
    # Verify models/cwru_rf.joblib exists, contains V1 class & feature names, and predicts valid classes
    from scripts.bearing_improvement_experiment import get_cwru_bearing_factors, resolve_cwru_rpm

    assert MODEL_OUT_PATH.exists(), "Run src/maintenance/bearing_classifier.py first"
    bundle = joblib.load(MODEL_OUT_PATH)
    assert bundle["class_names"] == CLASS_NAMES
    assert bundle["feature_names"] == FEATURE_NAMES_V1

    records = list_cwru_files(CWRU_DATASET_DIR)
    rec0 = records[0]
    windows = make_windows(load_signal(rec0["path"]))
    rpm, _ = resolve_cwru_rpm(rec0["path"])
    factors = get_cwru_bearing_factors(rec0["top_folder"])
    X_sample = np.vstack([extract_features_v1(w, shaft_hz=rpm / 60.0, bearing_type=factors) for w in windows[:3]])
    preds = bundle["model"].predict(X_sample)
    assert len(preds) == 3
    assert set(preds).issubset(set(CLASS_NAMES))


def test_extract_features_v1_requires_shaft_speed_and_bearing_type():
    import pytest

    win = np.zeros(2048, dtype=np.float64)
    with pytest.raises(ValueError, match="shaft_hz"):
        extract_features_v1(win, shaft_hz=None, bearing_type="6205")
    with pytest.raises(ValueError, match="shaft_hz"):
        extract_features_v1(win, shaft_hz=0.0, bearing_type="6205")
    with pytest.raises(ValueError, match="bearing_type"):
        extract_features_v1(win, shaft_hz=29.5, bearing_type=None)
    with pytest.raises(ValueError, match="Unsupported bearing_type"):
        extract_features_v1(win, shaft_hz=29.5, bearing_type="unknown_bearing")
    feats = extract_features_v1(win, shaft_hz=29.5, bearing_type="6205")
    assert feats.shape == (20,)
    assert len(FEATURE_NAMES) == 12
    assert len(FEATURE_NAMES_V1) == 20


def test_split_a_macro_f1_meets_target():
    # Verify Split (a) held-out file-split Macro-F1 is at least 0.90
    assert METRICS_OUT_PATH.exists(), "Run src/maintenance/bearing_classifier.py first"
    metrics = json.loads(METRICS_OUT_PATH.read_text(encoding="utf-8"))
    macro_f1_a = float(metrics["split_a"]["macro_f1"])
    assert macro_f1_a >= 0.90
