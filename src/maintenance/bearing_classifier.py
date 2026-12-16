import json
import re
from collections import Counter
from pathlib import Path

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
    """Run Split (a) and Split (b), print results, and save model + metrics."""
    # Print dataset folder and the exact list of 12 feature names
    print(f"Using CWRU dataset directory: {CWRU_DATASET_DIR}")
    print(f"12 Feature Names ({len(FEATURE_NAMES)}): {FEATURE_NAMES}")

    records = list_cwru_files(CWRU_DATASET_DIR)
    print(f"Discovered {len(records)} .mat files.")

    # Evaluate Split (a) (80/20 stratified file split) and Split (b) (unseen fault size 014)
    train_a, test_a = make_split_a(records)
    clf_a, metrics_a = train_and_evaluate_split("Split (a) - Stratified 80/20 by File", train_a, test_a)

    train_b, test_b = make_split_b(records)
    _, metrics_b = train_and_evaluate_split("Split (b) - Train 007/021/028, Test 014", train_b, test_b)

    # Save Split (a) model bundle (with class_names and feature_names) and metrics JSON
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    model_bundle = {
        "model": clf_a,
        "class_names": CLASS_NAMES,
        "feature_names": FEATURE_NAMES,
        "target_fs_hz": TARGET_FS_HZ,
        "window_size": WINDOW_SIZE,
    }
    joblib.dump(model_bundle, MODEL_OUT_PATH)

    all_metrics = {
        "feature_names": FEATURE_NAMES,
        "class_names": CLASS_NAMES,
        "target_fs_hz": TARGET_FS_HZ,
        "window_size": WINDOW_SIZE,
        "split_a": metrics_a,
        "split_b": metrics_b,
    }
    METRICS_OUT_PATH.write_text(json.dumps(all_metrics, indent=2), encoding="utf-8")
    print(f"\nSaved Split (a) model bundle to: {MODEL_OUT_PATH}")
    print(f"Saved metrics for both splits to: {METRICS_OUT_PATH}")


if __name__ == "__main__":
    main()
