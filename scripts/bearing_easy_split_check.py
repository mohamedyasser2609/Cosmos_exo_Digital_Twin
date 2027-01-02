"""Compare V0 (12 base features) and V1 (V0 + 8 envelope features) on the original 80/20 by-file split."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, precision_recall_fscore_support

from scripts.bearing_improvement_experiment import (
    extract_envelope_features,
    get_cwru_bearing_factors,
    resolve_cwru_rpm,
)
from src.maintenance.bearing_classifier import (
    CLASS_NAMES,
    CWRU_DATASET_DIR,
    TARGET_FS_HZ,
    WINDOW_SIZE,
    extract_features,
    list_cwru_files,
    load_signal,
    make_split_a,
    make_windows,
)

DOC_PATH = Path(__file__).resolve().parent.parent / "docs" / "bearing_easy_split_check.md"


def build_split_features(records: list[dict], *, use_envelope: bool) -> tuple[np.ndarray, np.ndarray, Counter]:
    """Extract V0 or V1 features for a list of CWRU file records."""
    rows = []
    labels = []
    win_counts: Counter = Counter()
    for rec in records:
        sig = load_signal(rec["path"])
        wins = make_windows(sig, WINDOW_SIZE)
        if use_envelope:
            rpm, _ = resolve_cwru_rpm(rec["path"])
            shaft_hz = rpm / 60.0
            factors = get_cwru_bearing_factors(rec["top_folder"])
        for w in wins:
            base = extract_features(w, fs=TARGET_FS_HZ)
            if use_envelope:
                env = extract_envelope_features(w, shaft_hz=shaft_hz, factors=factors, fs=TARGET_FS_HZ)
                rows.append(np.concatenate([base, env]))
            else:
                rows.append(base)
            labels.append(rec["label"])
        win_counts[rec["label"]] += len(wins)
    return np.vstack(rows), np.asarray(labels), win_counts


def evaluate_variant(
    train_recs: list[dict],
    test_recs: list[dict],
    *,
    use_envelope: bool,
) -> dict:
    """Train and evaluate RandomForestClassifier on Split (a)."""
    X_train, y_train, _ = build_split_features(train_recs, use_envelope=use_envelope)
    X_test, y_test, test_wins = build_split_features(test_recs, use_envelope=use_envelope)

    clf = RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        random_state=42,
    )
    clf.fit(X_train, y_train)
    y_pred = clf.predict(X_test)

    macro_f1 = round(float(f1_score(y_test, y_pred, labels=CLASS_NAMES, average="macro")), 4)
    _, _, f1s, _ = precision_recall_fscore_support(y_test, y_pred, labels=CLASS_NAMES, zero_division=0)
    test_files = Counter(r["label"] for r in test_recs)
    return {
        "macro_f1": macro_f1,
        "per_class_f1": {cls: round(float(f1s[i]), 4) for i, cls in enumerate(CLASS_NAMES)},
        "test_files": {cls: int(test_files[cls]) for cls in CLASS_NAMES},
        "test_windows": {cls: int(test_wins[cls]) for cls in CLASS_NAMES},
    }


def main() -> None:
    records = list_cwru_files(CWRU_DATASET_DIR)
    train_recs, test_recs = make_split_a(records)

    v0 = evaluate_variant(train_recs, test_recs, use_envelope=False)
    print(f"V0 Macro-F1: {v0['macro_f1']:.4f}")
    if v0["macro_f1"] != 0.9039:
        raise RuntimeError(f"V0 did not reproduce 0.9039 (got {v0['macro_f1']:.4f}); stopping.")

    v1 = evaluate_variant(train_recs, test_recs, use_envelope=True)
    delta = round(v1["macro_f1"] - v0["macro_f1"], 4)
    acceptable = v1["macro_f1"] >= round(v0["macro_f1"] - 0.02, 4)
    verdict = "acceptable" if acceptable else "not acceptable"

    print(f"V1 Macro-F1: {v1['macro_f1']:.4f} (delta={delta:+.4f}) -> {verdict}")
    print("V0 per-class F1:", v0["per_class_f1"])
    print("V1 per-class F1:", v1["per_class_f1"])
    print("Test files per class:", v0["test_files"])

    lines = [
        "# CWRU Easy Split Check: V0 vs V1 (Original 80/20 By-File Split)",
        "",
        "## Acceptance Rule (Fixed Before Running)",
        "- **Split & Model:** Original Split (a) (`make_split_a`, stratified 80/20 by file, `random_state=42`) and `RandomForestClassifier(n_estimators=200, class_weight='balanced', random_state=42)` from `src/maintenance/bearing_classifier.py`.",
        "- **Reproducibility Gate:** `V0` (original 12 features) must reproduce `macro_f1 = 0.9039` before evaluating `V1` (`V0` + 8 envelope-spectrum features from `scripts/bearing_improvement_experiment.py`).",
        "- **Rule:** V1 is acceptable if its macro-F1 is no more than 0.02 below V0's.",
        "",
        "## Results",
        "",
        "| Variant | Macro-F1 | Normal F1 | IR F1 | B F1 | OR F1 | Delta vs V0 | Verdict |",
        "| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |",
        (
            f"| `V0` | {v0['macro_f1']:.4f} | {v0['per_class_f1']['Normal']:.4f} | "
            f"{v0['per_class_f1']['IR']:.4f} | {v0['per_class_f1']['B']:.4f} | "
            f"{v0['per_class_f1']['OR']:.4f} | — | baseline |"
        ),
        (
            f"| `V1` | {v1['macro_f1']:.4f} | {v1['per_class_f1']['Normal']:.4f} | "
            f"{v1['per_class_f1']['IR']:.4f} | {v1['per_class_f1']['B']:.4f} | "
            f"{v1['per_class_f1']['OR']:.4f} | {delta:+.4f} | **{verdict}** |"
        ),
        "",
        "## Test Files & Windows per Class",
        f"- Test files: `Normal={v0['test_files']['Normal']}`, `IR={v0['test_files']['IR']}`, `B={v0['test_files']['B']}`, `OR={v0['test_files']['OR']}`",
        f"- Test windows: `Normal={v0['test_windows']['Normal']}`, `IR={v0['test_windows']['IR']}`, `B={v0['test_windows']['B']}`, `OR={v0['test_windows']['OR']}`",
        "",
    ]
    DOC_PATH.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
