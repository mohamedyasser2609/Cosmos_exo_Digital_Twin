import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Mapping

import joblib
import numpy as np
import scipy.io as sio
from scipy.signal import decimate
from scipy.stats import kurtosis, skew
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.model_selection import train_test_split

# Locate project root and choose the primary CWRU path if present, else the nested path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PRIMARY_CWRU_DIR = PROJECT_ROOT / "data" / "raw" / "maint_bearing" / "cwru_dataset"
NESTED_CWRU_DIR = PROJECT_ROOT / "data" / "raw" / "data" / "raw" / "maint_bearing" / "cwru_dataset"
CWRU_DATASET_DIR = PRIMARY_CWRU_DIR if PRIMARY_CWRU_DIR.exists() else NESTED_CWRU_DIR

# Output paths for the trained Random Forest bundle and evaluation metrics
MODELS_DIR = PROJECT_ROOT / "models"
MODEL_OUT_PATH = MODELS_DIR / "cwru_rf.joblib"
METRICS_OUT_PATH = MODELS_DIR / "cwru_metrics.json"

# Fixed class order and the 12 time + FFT feature names (all computed at 12 kHz)
TARGET_FS_HZ = 12000.0
WINDOW_SIZE = 2048
CLASS_NAMES = ["Normal", "IR", "B", "OR"]
FEATURE_NAMES = [
    "mean",
    "std",
    "rms",
    "peak_to_peak",
    "skewness",
    "kurtosis",
    "crest_factor",
    "shape_factor",
    "dominant_freq_hz",
    "spectral_centroid_hz",
    "spectral_entropy",
    "energy_ratio_above_3khz",
]

# V1 envelope-spectrum feature names (12 baseline + 8 Hilbert envelope = 20 features)
ENVELOPE_FEATURE_NAMES = [
    f"env_{defect}_{mult}x"
    for defect in ("BPFO", "BPFI", "BSF", "FTF")
    for mult in (1, 2)
]
FEATURE_NAMES_V1 = [*FEATURE_NAMES, *ENVELOPE_FEATURE_NAMES]

# CWRU Bearing Data Center SKF defect frequency multipliers (cycles per shaft rev)
CWRU_FACTORS_6205 = {"BPFI": 5.4152, "BPFO": 3.5848, "FTF": 0.39828, "BSF": 4.7135}
CWRU_FACTORS_6203 = {"BPFI": 4.9469, "BPFO": 3.0530, "FTF": 0.3817, "BSF": 3.9874}
BEARING_FACTORS_BY_TYPE: dict[str, dict[str, float]] = {
    "6205": CWRU_FACTORS_6205,
    "skf_6205": CWRU_FACTORS_6205,
    "drive_end": CWRU_FACTORS_6205,
    "6203": CWRU_FACTORS_6203,
    "skf_6203": CWRU_FACTORS_6203,
    "fan_end": CWRU_FACTORS_6203,
}
_REQUIRED_DEFECT_KEYS = ("BPFO", "BPFI", "BSF", "FTF")


def is_48khz_file(path: Path) -> bool:
    """Return True if the .mat file comes from a 48 kHz folder (48k_Drive_End or Normal)."""
    # Both 48k_Drive_End_Bearing_Fault_Data and Normal were recorded at 48,000 Hz
    parts = path.parts
    return ("48k_Drive_End_Bearing_Fault_Data" in parts) or ("Normal" in parts)


def parse_file_metadata(path: Path, dataset_dir: Path = CWRU_DATASET_DIR) -> dict:
    """Extract class label and fault size from a CWRU .mat file's folder path."""
    # Read folder segments relative to cwru_dataset/
    rel = path.relative_to(dataset_dir).as_posix()
    parts = rel.split("/")
    top_folder = parts[0]

    # Normal files have no fault diameter; fault folders follow <top>/<class>/<fault_size>/...
    if top_folder == "Normal":
        label = "Normal"
        fault_size = "none"
    else:
        label = parts[1]
        fault_size = parts[2]

    return {
        "path": path,
        "rel_path": rel,
        "top_folder": top_folder,
        "label": label,
        "fault_size": fault_size,
    }


def list_cwru_files(dataset_dir: Path = CWRU_DATASET_DIR) -> list[dict]:
    """Return sorted metadata dictionaries for all 161 CWRU .mat files."""
    # Discover every .mat file deterministically in sorted path order
    mat_paths = sorted(dataset_dir.rglob("*.mat"))
    return [parse_file_metadata(p, dataset_dir) for p in mat_paths]


def load_signal(path: Path) -> np.ndarray:
    """Load the fault-end vibration channel (FE for Fan_End, DE otherwise) at 12 kHz."""
    # Use FE for 12k_Fan_End files and DE for 12k_Drive_End, 48k_Drive_End, and Normal
    path = Path(path)
    channel = "FE" if "12k_Fan_End_Bearing_Fault_Data" in path.parts else "DE"

    # Load .mat variables and find keys matching the target accelerometer channel
    mat = sio.loadmat(path)
    suffix = f"_{channel}_time"
    candidates = sorted(k for k in mat.keys() if not k.startswith("__") and k.endswith(suffix))
    if not candidates:
        raise KeyError(f"No *{suffix} channel found in {path}")

    # Match the key to the file's own leading numeric ID to avoid duplicate embedded traces
    match = re.match(r"^(\d+)", path.stem)
    chosen_key = candidates[0]
    if match:
        file_num = match.group(1)
        padded_key = f"X{int(file_num):03d}{suffix}"
        raw_key = f"X{file_num}{suffix}"
        if padded_key in candidates:
            chosen_key = padded_key
        elif raw_key in candidates:
            chosen_key = raw_key

    # Flatten to a 1-D float64 array
    signal = np.asarray(mat[chosen_key], dtype=np.float64).ravel()

    # Downsample 48 kHz recordings by 4 so every signal enters windowing at 12 kHz
    if is_48khz_file(path):
        signal = np.asarray(decimate(signal, 4), dtype=np.float64)

    return signal


def make_windows(signal: np.ndarray, window_size: int = WINDOW_SIZE) -> np.ndarray:
    """Slice a 1-D 12 kHz signal into non-overlapping 2,048-sample windows."""
    # Drop any trailing remainder shorter than one full 2,048-sample window
    n_windows = len(signal) // window_size
    if n_windows == 0:
        return np.empty((0, window_size), dtype=np.float64)
    trimmed = signal[: n_windows * window_size]
    return trimmed.reshape(n_windows, window_size)


def extract_features(window: np.ndarray, fs: float = TARGET_FS_HZ) -> np.ndarray:
    """Extract 8 time-domain and 4 FFT features (12 total) from one 12 kHz window."""
    # Ensure a 1-D float64 window and small epsilon to avoid division by zero
    w = np.asarray(window, dtype=np.float64).ravel()
    eps = 1e-12

    # Compute the 8 time-domain features
    mean_val = float(np.mean(w))
    std_val = float(np.std(w))
    rms_val = float(np.sqrt(np.mean(w ** 2)))
    ptp_val = float(np.ptp(w))
    skew_val = float(skew(w)) if std_val > eps else 0.0
    kurt_val = float(kurtosis(w)) if std_val > eps else 0.0
    crest_val = float(np.max(np.abs(w)) / (rms_val + eps))
    shape_val = float(rms_val / (np.mean(np.abs(w)) + eps))

    # Compute the one-sided FFT magnitude and power spectrum on the zero-mean window
    w_zero_mean = w - mean_val
    freqs = np.fft.rfftfreq(len(w_zero_mean), d=1.0 / fs)
    mag = np.abs(np.fft.rfft(w_zero_mean))
    psd = mag ** 2
    total_mag = float(np.sum(mag)) + eps
    total_psd = float(np.sum(psd)) + eps

    # Compute the 4 frequency-domain features
    dom_freq = float(freqs[int(np.argmax(mag))])
    centroid = float(np.sum(freqs * mag) / total_mag)
    prob = psd / total_psd
    spec_entropy = float(-np.sum(prob * np.log2(prob + eps)) / np.log2(len(prob)))
    high_freq_ratio = float(np.sum(psd[freqs > 3000.0]) / total_psd)

    return np.array(
        [
            mean_val,
            std_val,
            rms_val,
            ptp_val,
            skew_val,
            kurt_val,
            crest_val,
            shape_val,
            dom_freq,
            centroid,
            spec_entropy,
            high_freq_ratio,
        ],
        dtype=np.float64,
    )


def resolve_bearing_factors(bearing_type: str | Mapping[str, float] | None) -> dict[str, float]:
    """Resolve SKF bearing defect multipliers; raise ValueError if bearing type is missing or invalid."""
    if bearing_type is None:
        raise ValueError(
            "bearing_type is required for V1 envelope features (expected '6205', '6203', or a defect-factor dict)."
        )
    if isinstance(bearing_type, Mapping):
        missing = [k for k in _REQUIRED_DEFECT_KEYS if k not in bearing_type]
        if missing:
            raise ValueError(f"bearing_type factor mapping is missing required defect keys: {missing}.")
        return {k: float(bearing_type[k]) for k in _REQUIRED_DEFECT_KEYS}
    if isinstance(bearing_type, str):
        key = bearing_type.strip().lower().replace("-", "_").replace(" ", "_")
        if not key:
            raise ValueError(
                "bearing_type is required for V1 envelope features (expected '6205', '6203', or a defect-factor dict)."
            )
        if key in BEARING_FACTORS_BY_TYPE:
            return dict(BEARING_FACTORS_BY_TYPE[key])
        raise ValueError(
            f"Unsupported bearing_type {bearing_type!r}. Supported types: {sorted(BEARING_FACTORS_BY_TYPE)}."
        )
    raise ValueError(f"Unsupported bearing_type object: {type(bearing_type)!r}.")


def extract_features_v1(
    window: np.ndarray,
    *,
    shaft_hz: float | None = None,
    bearing_type: str | Mapping[str, float] | None = None,
    fs: float = TARGET_FS_HZ,
) -> np.ndarray:
    """
    Extract V1 features (20 total): the unchanged 12 baseline time+FFT features plus
    8 Hilbert-envelope spectrum features reused from scripts/bearing_improvement_experiment.py.
    Raises ValueError if shaft_hz or bearing_type is missing or invalid.
    """
    if shaft_hz is None:
        raise ValueError("shaft_hz is required for V1 envelope features (must be a positive shaft speed in Hz).")
    try:
        shaft_val = float(shaft_hz)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid shaft_hz {shaft_hz!r}: must be a positive finite number in Hz.") from exc
    if not np.isfinite(shaft_val) or shaft_val <= 0.0:
        raise ValueError(f"Invalid shaft_hz {shaft_hz!r}: must be a positive finite number in Hz.")

    factors = resolve_bearing_factors(bearing_type)

    # Reuse the experiment's exact Hilbert-envelope extractor
    from scripts.bearing_improvement_experiment import extract_envelope_features

    base_12 = extract_features(window, fs=fs)
    env_8 = extract_envelope_features(window, shaft_hz=shaft_val, factors=factors, fs=fs)
    return np.concatenate([base_12, env_8]).astype(np.float64)


def build_window_dataset_v1(file_records: list[dict]) -> tuple[np.ndarray, np.ndarray, Counter]:
    """Load each CWRU file at 12 kHz, slice 2,048-sample windows, and extract 20 V1 features per window."""
    from scripts.bearing_improvement_experiment import get_cwru_bearing_factors, resolve_cwru_rpm

    feature_rows = []
    window_labels = []
    windows_per_class: Counter = Counter()

    for rec in file_records:
        sig = load_signal(rec["path"])
        rpm, _ = resolve_cwru_rpm(rec["path"])
        shaft_hz = float(rpm) / 60.0
        factors = get_cwru_bearing_factors(rec["top_folder"])
        windows = make_windows(sig)
        for win in windows:
            feature_rows.append(extract_features_v1(win, shaft_hz=shaft_hz, bearing_type=factors))
            window_labels.append(rec["label"])
        windows_per_class[rec["label"]] += len(windows)

    X = np.vstack(feature_rows)
    y = np.array(window_labels)
    return X, y, windows_per_class


def train_and_evaluate_split_v1(
    split_name: str,
    train_recs: list[dict],
    test_recs: list[dict],
) -> tuple[RandomForestClassifier, dict]:
    """Train RandomForestClassifier on V1 (20-feature) windows and evaluate on held-out test files."""
    X_train, y_train, train_win_counts = build_window_dataset_v1(train_recs)
    X_test, y_test, test_win_counts = build_window_dataset_v1(test_recs)

    clf = RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)

    macro_f1 = float(f1_score(y_test, y_pred, labels=CLASS_NAMES, average="macro"))
    prec, rec, f1s, sup = precision_recall_fscore_support(
        y_test, y_pred, labels=CLASS_NAMES, zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=CLASS_NAMES)
    train_file_counts = Counter(r["label"] for r in train_recs)
    test_file_counts = Counter(r["label"] for r in test_recs)

    print(f"\n==================== {split_name} (V1 Envelope) ====================")
    print(f"Train files: {len(train_recs)} ({len(X_train)} windows) | Test files: {len(test_recs)} ({len(X_test)} windows)")
    print(f"Macro-F1: {macro_f1:.4f}")
    print(classification_report(y_test, y_pred, labels=CLASS_NAMES, digits=4, zero_division=0))

    per_class_metrics = {}
    for idx, cls in enumerate(CLASS_NAMES):
        per_class_metrics[cls] = {
            "precision": round(float(prec[idx]), 4),
            "recall": round(float(rec[idx]), 4),
            "f1": round(float(f1s[idx]), 4),
            "test_files": int(test_file_counts[cls]),
            "test_windows": int(sup[idx]),
            "train_files": int(train_file_counts[cls]),
            "train_windows": int(train_win_counts[cls]),
        }

    metrics = {
        "split_name": split_name,
        "macro_f1": round(macro_f1, 4),
        "train_files_total": len(train_recs),
        "test_files_total": len(test_recs),
        "train_windows_total": int(len(X_train)),
        "test_windows_total": int(len(X_test)),
        "class_names": CLASS_NAMES,
        "per_class": per_class_metrics,
        "confusion_matrix": cm.tolist(),
    }
    return clf, metrics


def make_split_a(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split (a): stratified 80/20 split by .mat file before windowing (random_state=42)."""
    # Split the 161 file records into 80% train and 20% test, stratified by class label
    labels = [r["label"] for r in records]
    train_recs, test_recs = train_test_split(
        records,
        test_size=0.20,
        stratify=labels,
        random_state=42,
    )
    return train_recs, test_recs


def make_split_b(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Split (b): train on fault sizes 007/021/028, test on 014; Normal split 3/1 as in (a)."""
    # Reuse the exact Normal file assignment from Split (a) (3 train, 1 test)
    train_a, test_a = make_split_a(records)
    normal_train = [r for r in train_a if r["label"] == "Normal"]
    normal_test = [r for r in test_a if r["label"] == "Normal"]

    # Group all faulty files strictly by fault diameter: 014 in test, 007/021/028 in train
    fault_train = [r for r in records if r["label"] != "Normal" and r["fault_size"] in ("007", "021", "028")]
    fault_test = [r for r in records if r["label"] != "Normal" and r["fault_size"] == "014"]

    return normal_train + fault_train, normal_test + fault_test


def build_window_dataset(file_records: list[dict]) -> tuple[np.ndarray, np.ndarray, Counter]:
    """Load each file at 12 kHz, slice 2,048-sample windows, and extract 12 features per window."""
    # Accumulate feature rows, class labels, and window counts per class
    feature_rows = []
    window_labels = []
    windows_per_class: Counter = Counter()

    for rec in file_records:
        sig = load_signal(rec["path"])
        windows = make_windows(sig)
        for win in windows:
            feature_rows.append(extract_features(win))
            window_labels.append(rec["label"])
        windows_per_class[rec["label"]] += len(windows)

    X = np.vstack(feature_rows)
    y = np.array(window_labels)
    return X, y, windows_per_class


def train_and_evaluate_split(
    split_name: str,
    train_recs: list[dict],
    test_recs: list[dict],
) -> tuple[RandomForestClassifier, dict]:
    """Train RandomForestClassifier on train files and evaluate on held-out test files."""
    # Build window-level feature matrices strictly after file-level splitting
    X_train, y_train, train_win_counts = build_window_dataset(train_recs)
    X_test, y_test, test_win_counts = build_window_dataset(test_recs)

    # Train the specified Random Forest without feature scaling
    clf = RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)

    # Compute Macro-F1, per-class precision/recall/F1, and confusion matrix
    macro_f1 = float(f1_score(y_test, y_pred, labels=CLASS_NAMES, average="macro"))
    prec, rec, f1s, sup = precision_recall_fscore_support(
        y_test, y_pred, labels=CLASS_NAMES, zero_division=0
    )
    cm = confusion_matrix(y_test, y_pred, labels=CLASS_NAMES)

    # Count train and test files per class
    train_file_counts = Counter(r["label"] for r in train_recs)
    test_file_counts = Counter(r["label"] for r in test_recs)

    # Print human-readable report for this split
    print(f"\n==================== {split_name} ====================")
    print(f"Train files: {len(train_recs)} ({len(X_train)} windows) | Test files: {len(test_recs)} ({len(X_test)} windows)")
    print("Test files and test windows per class:")
    for cls in CLASS_NAMES:
        print(f"  {cls:8s}: {test_file_counts[cls]:2d} test files | {test_win_counts[cls]:4d} test windows")

    print(f"\nMacro-F1: {macro_f1:.4f}")
    print("\nPer-class Precision, Recall, F1:")
    print(classification_report(y_test, y_pred, labels=CLASS_NAMES, digits=4, zero_division=0))

    print(f"Confusion Matrix (rows=true, cols=pred; order={CLASS_NAMES}):")
    print(cm)

    # Package metrics into a JSON-serializable dictionary
    per_class_metrics = {}
    for idx, cls in enumerate(CLASS_NAMES):
        per_class_metrics[cls] = {
            "precision": round(float(prec[idx]), 4),
            "recall": round(float(rec[idx]), 4),
            "f1": round(float(f1s[idx]), 4),
            "test_files": int(test_file_counts[cls]),
            "test_windows": int(sup[idx]),
            "train_files": int(train_file_counts[cls]),
            "train_windows": int(train_win_counts[cls]),
        }

    metrics = {
        "split_name": split_name,
        "macro_f1": round(macro_f1, 4),
        "train_files_total": len(train_recs),
        "test_files_total": len(test_recs),
        "train_windows_total": int(len(X_train)),
        "test_windows_total": int(len(X_test)),
        "class_names": CLASS_NAMES,
        "per_class": per_class_metrics,
        "confusion_matrix": cm.tolist(),
    }
    return clf, metrics


def main() -> None:
    """Run Split (a) and Split (b) for V1 (12 baseline + 8 envelope features), print results, and save model + metrics."""
    print(f"Using CWRU dataset directory: {CWRU_DATASET_DIR}")
    print(f"20 V1 Feature Names ({len(FEATURE_NAMES_V1)}): {FEATURE_NAMES_V1}")

    previous_v0: dict[str, Any] | None = None
    if METRICS_OUT_PATH.is_file():
        try:
            existing = json.loads(METRICS_OUT_PATH.read_text(encoding="utf-8"))
            if existing.get("model_version") != "v1_envelope":
                previous_v0 = {
                    "model_version": "v0_baseline_12_features",
                    "feature_names": existing.get("feature_names", FEATURE_NAMES),
                    "split_a_macro_f1": existing.get("split_a", {}).get("macro_f1"),
                    "split_b_macro_f1": existing.get("split_b", {}).get("macro_f1"),
                    "split_b_ir_f1": existing.get("split_b", {}).get("per_class", {}).get("IR", {}).get("f1"),
                }
            elif isinstance(existing.get("previous_v0_baseline"), dict):
                previous_v0 = existing["previous_v0_baseline"]
        except Exception:
            previous_v0 = None

    records = list_cwru_files(CWRU_DATASET_DIR)
    print(f"Discovered {len(records)} .mat files.")

    train_a, test_a = make_split_a(records)
    clf_a, metrics_a = train_and_evaluate_split_v1("Split (a) - Stratified 80/20 by File", train_a, test_a)

    train_b, test_b = make_split_b(records)
    _, metrics_b = train_and_evaluate_split_v1("Split (b) - Train 007/021/028, Test 014", train_b, test_b)

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_bundle = {
        "model": clf_a,
        "model_version": "v1_envelope",
        "class_names": CLASS_NAMES,
        "feature_names": FEATURE_NAMES_V1,
        "baseline_feature_names": FEATURE_NAMES,
        "envelope_feature_names": ENVELOPE_FEATURE_NAMES,
        "target_fs_hz": TARGET_FS_HZ,
        "window_size": WINDOW_SIZE,
    }
    joblib.dump(model_bundle, MODEL_OUT_PATH)

    all_metrics: dict[str, Any] = {
        "model_version": "v1_envelope",
        "feature_names": FEATURE_NAMES_V1,
        "baseline_feature_names": FEATURE_NAMES,
        "envelope_feature_names": ENVELOPE_FEATURE_NAMES,
        "class_names": CLASS_NAMES,
        "target_fs_hz": TARGET_FS_HZ,
        "window_size": WINDOW_SIZE,
        "split_a": metrics_a,
        "split_b": metrics_b,
    }
    if previous_v0 is not None:
        all_metrics["previous_v0_baseline"] = previous_v0
    METRICS_OUT_PATH.write_text(json.dumps(all_metrics, indent=2), encoding="utf-8")
    print(f"\nSaved V1 Split (a) model bundle to: {MODEL_OUT_PATH}")
    print(f"Saved V1 metrics for both splits to: {METRICS_OUT_PATH}")


if __name__ == "__main__":
    main()
