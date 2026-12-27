"""
Healthy-versus-Damaged Bearing Generalisation Experiment (CWRU <-> Paderborn).

Runs 6 fixed evaluations (3 bearing/file-level splits x 2 feature sets) using
RandomForestClassifier(n_estimators=200, class_weight="balanced", random_state=42)
without modifying any existing repository file or saving any trained model to models/.
"""

from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import scipy.io as sio
from scipy.signal import resample_poly
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, recall_score

# Add repository root to sys.path when invoked directly as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.maintenance.bearing_classifier import (
    CWRU_DATASET_DIR,
    FEATURE_NAMES,
    extract_features,
    list_cwru_files,
    load_signal as load_cwru_signal,
    make_windows,
)

# External Paderborn dataset root outside the repository (never copied into the repo)
PADERBORN_ROOT = Path(r"D:\Documents\COSMOS PROJECT\data")

# Output paths inside the repository
PROTOCOL_PATH = PROJECT_ROOT / "docs" / "generalization_protocol.md"
RESULTS_JSON_PATH = PROJECT_ROOT / "results" / "generalization_results.json"
REPORT_MD_PATH = PROJECT_ROOT / "docs" / "generalization_experiment.md"

# Feature Version B drops the 4 scale-dependent amplitude features and keeps the other 8
SCALE_DEPENDENT_FEATURES = {"mean", "std", "rms", "peak_to_peak"}
FEATURE_B_INDICES = [i for i, name in enumerate(FEATURE_NAMES) if name not in SCALE_DEPENDENT_FEATURES]
FEATURE_B_NAMES = [FEATURE_NAMES[i] for i in FEATURE_B_INDICES]

# S3 Paderborn bearing-disjoint split (artificial -> real accelerated lifetime damage)
S3_TRAIN_BEARINGS = ("K001", "K002", "KA01", "KA03", "KI01", "KI03")
S3_TEST_BEARINGS = ("K003", "K004", "KA04", "KA16", "KI04", "KI18")
ALL_PADERBORN_BEARINGS = S3_TRAIN_BEARINGS + S3_TEST_BEARINGS

SUCCESS_RECALL_MIN = 0.80


def extract_features_version_b(window: np.ndarray) -> np.ndarray:
    """Z-score one window and return the 8 scale-independent features."""
    # Subtract window mean and divide by std (guarding against flat windows)
    w = np.asarray(window, dtype=np.float64).ravel()
    std_val = float(np.std(w))
    if std_val > 1e-12:
        w_norm = (w - float(np.mean(w))) / std_val
    else:
        w_norm = np.zeros_like(w)

    # Extract all 12 features on the z-scored window, then keep only the 8 scale-independent ones
    feats_12 = extract_features(w_norm)
    return feats_12[FEATURE_B_INDICES]


def load_paderborn_vibration(mat_path: Path) -> np.ndarray:
    """Load Paderborn channel Y[6] ('vibration_1') and resample 64 kHz -> 12 kHz."""
    # Open .mat struct and read channel Y[6] (vibration_1)
    mat = sio.loadmat(mat_path)
    var_name = next(k for k in mat.keys() if not k.startswith("__"))
    y_arr = mat[var_name][0, 0]["Y"][0]
    vib_64k = np.asarray(y_arr[6]["Data"], dtype=np.float64).ravel()

    # Resample 64 kHz -> 12 kHz (3 / 16) to match CWRU's 12 kHz frequency axis
    return np.asarray(resample_poly(vib_64k, up=3, down=16), dtype=np.float64)


def list_paderborn_files(paderborn_root: Path = PADERBORN_ROOT) -> list[dict]:
    """List all .mat files across the 12 Paderborn bearings (K0xx healthy, KAxx/KIxx damaged)."""
    records: list[dict] = []
    for bearing in sorted(ALL_PADERBORN_BEARINGS):
        b_dir = paderborn_root / bearing
        label = 0 if bearing.startswith("K0") else 1
        for mat_path in sorted(b_dir.glob("*.mat")):
            records.append(
                {
                    "id": f"{bearing}/{mat_path.name}",
                    "bearing": bearing,
                    "fault_class": "Healthy" if label == 0 else bearing[:2],
                    "label": label,
                    "path": mat_path,
                }
            )
    return records


def build_cwru_records() -> list[dict]:
    """List all 161 CWRU files mapped to binary Healthy (0) vs Damaged (1)."""
    records: list[dict] = []
    for rec in list_cwru_files(CWRU_DATASET_DIR):
        label = 0 if rec["label"] == "Normal" else 1
        records.append(
            {
                "id": rec["rel_path"],
                "bearing": rec["rel_path"],
                "fault_class": rec["label"],
                "label": label,
                "path": rec["path"],
            }
        )
    return records


def extract_dataset_windows(records: list[dict], source: str) -> dict:
    """Load all files once and compute both Version A (12) and Version B (8) features."""
    X_a_rows, X_b_rows, y_rows = [], [], []
    group_ids, fault_classes = [], []

    for rec in records:
        sig = load_cwru_signal(rec["path"]) if source == "cwru" else load_paderborn_vibration(rec["path"])
        wins = make_windows(sig)
        for w in wins:
            X_a_rows.append(extract_features(w))
            X_b_rows.append(extract_features_version_b(w))
            y_rows.append(rec["label"])
            group_ids.append(rec["bearing"])
            fault_classes.append(rec["fault_class"])

    return {
        "X_A": np.vstack(X_a_rows),
        "X_B": np.vstack(X_b_rows),
        "y": np.asarray(y_rows, dtype=np.int64),
        "group_ids": np.asarray(group_ids),
        "fault_classes": np.asarray(fault_classes),
    }


def make_split_records(
    cwru_recs: list[dict],
    pb_recs: list[dict],
    split_id: str,
) -> tuple[list[dict], list[dict]]:
    """Return disjoint (train_records, test_records) for S1, S2, or S3."""
    if split_id == "S1":
        return cwru_recs, pb_recs
    if split_id == "S2":
        return pb_recs, cwru_recs
    if split_id == "S3":
        train_set = set(S3_TRAIN_BEARINGS)
        test_set = set(S3_TEST_BEARINGS)
        train_recs = [r for r in pb_recs if r["bearing"] in train_set]
        test_recs = [r for r in pb_recs if r["bearing"] in test_set]
        return train_recs, test_recs
    raise ValueError(f"Unknown split_id: {split_id}")


def evaluate_one_run(
    split_id: str,
    split_desc: str,
    feature_version: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_test: np.ndarray,
    y_test: np.ndarray,
    test_groups: np.ndarray,
    test_fault_classes: np.ndarray,
) -> dict:
    """Train RandomForestClassifier and compute all protocol metrics for one run."""
    # Train the exact CWRU RandomForest configuration
    clf = RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)

    # Compute balanced accuracy, per-class recall, and 2x2 confusion matrix
    bal_acc = float(balanced_accuracy_score(y_test, y_pred))
    recalls = recall_score(y_test, y_pred, labels=[0, 1], average=None, zero_division=0)
    healthy_rec = float(recalls[0])
    damaged_rec = float(recalls[1])
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1])

    # Apply the fixed pre-registered success rule
    verdict = (
        "generalises"
        if (healthy_rec >= SUCCESS_RECALL_MIN and damaged_rec >= SUCCESS_RECALL_MIN)
        else "does not generalise yet"
    )

    # Compute fraction of windows predicted Damaged (1) per Paderborn bearing or CWRU fault class
    breakdown: list[dict] = []
    group_key = "bearing" if split_id in ("S1", "S3") else "fault_class"
    keys_arr = test_groups if split_id in ("S1", "S3") else test_fault_classes
    ordered_keys = sorted(set(keys_arr.tolist()))
    for k in ordered_keys:
        mask = keys_arr == k
        n_win = int(np.sum(mask))
        n_dmg = int(np.sum(y_pred[mask] == 1))
        true_lbl = int(y_test[mask][0])
        breakdown.append(
            {
                group_key: str(k),
                "true_label": "Healthy" if true_lbl == 0 else "Damaged",
                "windows": n_win,
                "pred_damaged": n_dmg,
                "frac_pred_damaged": round(n_dmg / n_win, 4) if n_win else 0.0,
            }
        )

    return {
        "split_id": split_id,
        "split_description": split_desc,
        "feature_version": feature_version,
        "n_features": int(X_train.shape[1]),
        "train_windows_healthy": int(np.sum(y_train == 0)),
        "train_windows_damaged": int(np.sum(y_train == 1)),
        "test_windows_healthy": int(np.sum(y_test == 0)),
        "test_windows_damaged": int(np.sum(y_test == 1)),
        "balanced_accuracy": round(bal_acc, 4),
        "healthy_recall": round(healthy_rec, 4),
        "damaged_recall": round(damaged_rec, 4),
        "confusion_matrix": cm.tolist(),
        "verdict": verdict,
        "breakdown_type": group_key,
        "breakdown": breakdown,
    }


def render_markdown(runs: list[dict], protocol_text: str) -> str:
    """Render deterministic Markdown report from the six run result dictionaries."""
    # Assemble header, purpose, and verbatim protocol
    lines: list[str] = [
        "# Bearing Healthy-vs-Damaged Generalisation Experiment",
        "",
        "## 1. Purpose",
        "",
        "This exploratory experiment tests whether a Random Forest trained on vibration windows can distinguish **Healthy (`0`)** from **Damaged (`1`)** rolling bearings across different rigs (CWRU <-> Paderborn) and across unseen damage mechanisms within Paderborn (artificial -> real accelerated lifetime damage).",
        "",
        "## 2. Protocol",
        "",
        protocol_text.strip(),
        "",
        "## 3. Summary Results (6 Runs)",
        "",
        "| Split | Features | Train Win (H / D) | Test Win (H / D) | Balanced Acc | Healthy Recall | Damaged Recall | Verdict |",
        "| :--- | :---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]

    for r in runs:
        lines.append(
            f"| `{r['split_id']}` ({r['split_description']}) | `{r['feature_version']}` ({r['n_features']}) | "
            f"{r['train_windows_healthy']} / {r['train_windows_damaged']} | "
            f"{r['test_windows_healthy']} / {r['test_windows_damaged']} | "
            f"{r['balanced_accuracy']:.4f} | {r['healthy_recall']:.4f} | {r['damaged_recall']:.4f} | "
            f"**{r['verdict']}** |"
        )

    lines.extend(["", "## 4. Confusion Matrices & Per-Bearing / Per-Class Breakdowns", ""])

    for r in runs:
        cm = r["confusion_matrix"]
        lines.extend(
            [
                f"### {r['split_id']} · Feature Version {r['feature_version']} (`{r['verdict']}`)",
                "",
                "| True \\ Pred | `Healthy (0)` | `Damaged (1)` |",
                "| :--- | ---: | ---: |",
                f"| `Healthy (0)` | {cm[0][0]} | {cm[0][1]} |",
                f"| `Damaged (1)` | {cm[1][0]} | {cm[1][1]} |",
                "",
                f"| {r['breakdown_type'].replace('_', ' ').title()} | True Label | Windows | Pred Damaged | Fraction Pred Damaged |",
                "| :--- | :--- | ---: | ---: | ---: |",
            ]
        )
        key_name = r["breakdown_type"]
        for row in r["breakdown"]:
            lines.append(
                f"| `{row[key_name]}` | {row['true_label']} | {row['windows']} | "
                f"{row['pred_damaged']} | {row['frac_pred_damaged']:.4f} |"
            )
        lines.append("")

    lines.extend(
        [
            "## 5. Limitations",
            "",
            "- Only `4` bearings per class exist in the downloaded Paderborn subset (`K001`–`K004`, `KA01/03/04/16`, `KI01/03/04/18`).",
            "- Only `2` healthy bearings per side are available in Split `S3` (`K001`–`K002` in train, `K003`–`K004` in test).",
            "- CWRU has only `4` healthy (`Normal`) files.",
            "- Rotational speeds differ between rigs (Paderborn `900` and `1500` rpm vs. CWRU about `1730` to `1797` rpm), which may affect frequency features, and this was not tested.",
            "- Results are from a single fixed random seed (`random_state=42`).",
            "- This experiment is exploratory and is not used to change any deployed model.",
            "",
        ]
    )

    return "\n".join(lines)


def run_experiment() -> dict:
    """Execute all 6 generalisation runs and save JSON + Markdown outputs."""
    t0 = time.perf_counter()

    # Load file lists and precompute Feature Version A (12) and Version B (8) windows once per file
    cwru_recs = build_cwru_records()
    pb_recs = list_paderborn_files()
    cwru_data = extract_dataset_windows(cwru_recs, source="cwru")
    pb_data = extract_dataset_windows(pb_recs, source="paderborn")

    # Precompute S3 train/test masks over Paderborn windows
    pb_train_mask = np.isin(pb_data["group_ids"], S3_TRAIN_BEARINGS)
    pb_test_mask = np.isin(pb_data["group_ids"], S3_TEST_BEARINGS)

    split_configs = [
        ("S1", "CWRU -> Paderborn", cwru_data, None, pb_data, None),
        ("S2", "Paderborn -> CWRU", pb_data, None, cwru_data, None),
        ("S3", "Paderborn Artificial -> Real", pb_data, pb_train_mask, pb_data, pb_test_mask),
    ]

    runs: list[dict] = []
    for split_id, split_desc, tr_src, tr_mask, te_src, te_mask in split_configs:
        for fver, x_key in [("A", "X_A"), ("B", "X_B")]:
            X_tr = tr_src[x_key][tr_mask] if tr_mask is not None else tr_src[x_key]
            y_tr = tr_src["y"][tr_mask] if tr_mask is not None else tr_src["y"]
            X_te = te_src[x_key][te_mask] if te_mask is not None else te_src[x_key]
            y_te = te_src["y"][te_mask] if te_mask is not None else te_src["y"]
            g_te = te_src["group_ids"][te_mask] if te_mask is not None else te_src["group_ids"]
            fc_te = te_src["fault_classes"][te_mask] if te_mask is not None else te_src["fault_classes"]

            runs.append(
                evaluate_one_run(
                    split_id=split_id,
                    split_desc=split_desc,
                    feature_version=fver,
                    X_train=X_tr,
                    y_train=y_tr,
                    X_test=X_te,
                    y_test=y_te,
                    test_groups=g_te,
                    test_fault_classes=fc_te,
                )
            )

    runtime_sec = round(time.perf_counter() - t0, 2)

    # Write results JSON and deterministic Markdown report
    RESULTS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "feature_a_names": FEATURE_NAMES,
        "feature_b_names": FEATURE_B_NAMES,
        "runs": runs,
    }
    RESULTS_JSON_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    protocol_text = PROTOCOL_PATH.read_text(encoding="utf-8")
    md_text = render_markdown(runs, protocol_text)
    REPORT_MD_PATH.write_text(md_text, encoding="utf-8")

    print(f"Completed 6 generalisation runs in {runtime_sec:.2f} s")
    print(f"Saved JSON: {RESULTS_JSON_PATH}")
    print(f"Saved Markdown: {REPORT_MD_PATH}")
    return {"runtime_sec": runtime_sec, **payload}


if __name__ == "__main__":
    run_experiment()
