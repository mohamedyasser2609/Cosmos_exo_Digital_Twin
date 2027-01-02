"""Exploratory CWRU bearing generalization improvement experiment (leave-one-fault-size-out)."""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import scipy.io as sio
from scipy.signal import butter, filtfilt, hilbert, resample_poly
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import f1_score, precision_recall_fscore_support

from src.maintenance.bearing_classifier import (
    CLASS_NAMES,
    CWRU_DATASET_DIR,
    FEATURE_NAMES,
    TARGET_FS_HZ,
    WINDOW_SIZE,
    extract_features,
    list_cwru_files,
    load_signal,
    make_windows,
)

# Paderborn dataset root outside the repository
PADERBORN_DATA_DIR = Path(r"D:\Documents\COSMOS PROJECT\data")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_JSON_PATH = PROJECT_ROOT / "results" / "bearing_improvement_results.json"
REPORT_MD_PATH = PROJECT_ROOT / "docs" / "bearing_improvement_experiment.md"

# CWRU Bearing Data Center specifications (engineering.case.edu/bearingdatacenter/bearing-information)
CWRU_FACTORS_6205 = {"BPFI": 5.4152, "BPFO": 3.5848, "FTF": 0.39828, "BSF": 4.7135}
CWRU_FACTORS_6203 = {"BPFI": 4.9469, "BPFO": 3.0530, "FTF": 0.3817, "BSF": 3.9874}

# Nominal motor speeds (RPM) for 0..3 HP from CWRU normal-baseline-data
NOMINAL_RPM_BY_LOAD = {0: 1797.0, 1: 1772.0, 2: 1750.0, 3: 1730.0}

ENVELOPE_FEATURE_NAMES = [
    f"env_{defect}_{mult}x"
    for defect in ("BPFO", "BPFI", "BSF", "FTF")
    for mult in (1, 2)
]

FOLD_ORDER = ("007", "014", "021")
NORMAL_TEST_BY_FOLD = {
    "007": "97_Normal_0.mat",
    "014": "98_Normal_1.mat",
    "021": "99_Normal_2.mat",
}

PADERBORN_BEARINGS = {
    "Normal": ("K001", "K002", "K003", "K004"),
    "OR": ("KA01", "KA03", "KA04", "KA16"),
    "IR": ("KI01", "KI03", "KI04", "KI18"),
}
PADERBORN_SPEED_RPM = {"N09": 900.0, "N15": 1500.0}

ENV_NFFT = 8192
SEED = 42


def get_cwru_bearing_factors(top_folder: str) -> dict[str, float]:
    """Return SKF 6203 factors for 12k_Fan_End files and SKF 6205 factors otherwise."""
    if "12k_Fan_End" in top_folder:
        return CWRU_FACTORS_6203
    return CWRU_FACTORS_6205


def resolve_cwru_rpm(path: Path) -> tuple[float, bool]:
    """Read X*RPM from .mat if present, else fall back to nominal RPM for the load in filename."""
    mat = sio.loadmat(path)
    rpm_keys = sorted(k for k in mat.keys() if "RPM" in k.upper())
    if rpm_keys:
        return float(np.asarray(mat[rpm_keys[0]]).squeeze()), False

    m = re.search(r"_([0-3])$", path.stem)
    load_hp = int(m.group(1)) if m else 0
    return NOMINAL_RPM_BY_LOAD[load_hp], True


def extract_envelope_features(
    window: np.ndarray,
    shaft_hz: float,
    factors: dict[str, float],
    fs: float = TARGET_FS_HZ,
) -> np.ndarray:
    """Compute 8 fixed Hilbert-envelope spectrum features at 1x and 2x defect frequencies."""
    w = np.asarray(window, dtype=np.float64).ravel()
    nyq = fs / 2.0
    b, a = butter(4, [2000.0 / nyq, 5000.0 / nyq], btype="band")
    bp = filtfilt(b, a, w)
    env = np.abs(hilbert(bp))
    env = env - float(np.mean(env))
    env_win = env * np.hanning(len(env))

    spec = np.fft.rfft(env_win, n=ENV_NFFT)
    psd = np.abs(spec) ** 2
    freqs = np.fft.rfftfreq(ENV_NFFT, d=1.0 / fs)
    df = fs / float(ENV_NFFT)

    total_mask = (freqs >= 5.0) & (freqs <= 1000.0)
    total_energy = float(np.sum(psd[total_mask])) + 1e-12

    vals = []
    for defect in ("BPFO", "BPFI", "BSF", "FTF"):
        base_f = factors[defect] * shaft_hz
        for mult in (1, 2):
            fc = mult * base_f
            hw = max(0.03 * fc, df)
            mask = (freqs >= fc - hw) & (freqs <= fc + hw)
            band_energy = float(np.sum(psd[mask]))
            vals.append(band_energy / total_energy)

    return np.asarray(vals, dtype=np.float64)


def augment_windows(windows: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Apply random amplitude scaling (0.5..2.0) and Gaussian noise (20..40 dB SNR) to training windows."""
    if len(windows) == 0:
        return windows.copy()
    out = np.empty_like(windows, dtype=np.float64)
    for i, w in enumerate(windows):
        scale = float(rng.uniform(0.5, 2.0))
        w_s = np.asarray(w, dtype=np.float64) * scale
        snr_db = float(rng.uniform(20.0, 40.0))
        sig_power = float(np.mean(w_s ** 2)) + 1e-12
        noise_std = float(np.sqrt(sig_power / (10.0 ** (snr_db / 10.0))))
        noise = rng.normal(0.0, noise_std, size=w_s.shape)
        out[i] = w_s + noise
    return out


def make_loso_folds(records: list[dict]) -> dict[str, tuple[list[dict], list[dict]]]:
    """Build the 3 leave-one-fault-size-out folds (007, 014, 021) split strictly by file."""
    folds: dict[str, tuple[list[dict], list[dict]]] = {}
    for fsize in FOLD_ORDER:
        test_normal_name = NORMAL_TEST_BY_FOLD[fsize]
        train_recs: list[dict] = []
        test_recs: list[dict] = []
        for rec in records:
            if rec["label"] == "Normal":
                if rec["path"].name == test_normal_name:
                    test_recs.append(rec)
                else:
                    train_recs.append(rec)
            else:
                if rec["fault_size"] == fsize:
                    test_recs.append(rec)
                else:
                    train_recs.append(rec)
        folds[fsize] = (train_recs, test_recs)
    return folds


def load_paderborn_training_windows(
    pb_dir: Path = PADERBORN_DATA_DIR,
    max_per_class: int = 1000,
    seed: int = SEED,
) -> list[dict[str, Any]]:
    """Load up to max_per_class 12 kHz windows per class (Normal, OR, IR) from Paderborn Y[6]."""
    rng = np.random.default_rng(seed)
    all_entries: list[dict[str, Any]] = []

    for label, bearings in PADERBORN_BEARINGS.items():
        class_windows: list[tuple[np.ndarray, float]] = []
        for b_name in bearings:
            b_dir = pb_dir / b_name
            if not b_dir.is_dir():
                raise FileNotFoundError(f"Missing Paderborn bearing folder: {b_dir}")
            for mat_path in sorted(b_dir.glob("*.mat")):
                mat = sio.loadmat(mat_path, simplify_cells=True)
                keys = [k for k in mat.keys() if not k.startswith("__")]
                raw_sig = np.asarray(mat[keys[0]]["Y"][6]["Data"], dtype=np.float64).ravel()
                sig_12k = np.asarray(resample_poly(raw_sig, 3, 16), dtype=np.float64)
                wins = make_windows(sig_12k, WINDOW_SIZE)
                speed_prefix = mat_path.name.split("_")[0]
                shaft_hz = PADERBORN_SPEED_RPM[speed_prefix] / 60.0
                for w in wins:
                    class_windows.append((w, shaft_hz))

        if len(class_windows) > max_per_class:
            idx = rng.choice(len(class_windows), size=max_per_class, replace=False)
            idx.sort()
            chosen = [class_windows[int(i)] for i in idx]
        else:
            chosen = class_windows

        for w, shaft_hz in chosen:
            all_entries.append(
                {
                    "label": label,
                    "window": w,
                    "shaft_hz": shaft_hz,
                    "factors": CWRU_FACTORS_6203,
                }
            )
    return all_entries


def paired_bootstrap_ci(
    scores_v0: np.ndarray,
    scores_vk: np.ndarray,
    n_boot: int = 10000,
    seed: int = SEED,
) -> dict[str, float]:
    """Compute 99% paired bootstrap CI over pooled per-file accuracies."""
    s0 = np.asarray(scores_v0, dtype=np.float64)
    sk = np.asarray(scores_vk, dtype=np.float64)
    if len(s0) != len(sk) or len(s0) == 0:
        raise ValueError("scores_v0 and scores_vk must be non-empty and have equal length.")
    diff = sk - s0
    rng = np.random.default_rng(seed)
    n = len(diff)
    idx = rng.integers(0, n, size=(n_boot, n))
    boot_means = diff[idx].mean(axis=1)
    return {
        "n_files": int(n),
        "n_boot": int(n_boot),
        "mean_diff": round(float(np.mean(diff)), 4),
        "ci_99_low": round(float(np.percentile(boot_means, 0.5)), 4),
        "ci_99_high": round(float(np.percentile(boot_means, 99.5)), 4),
    }


def evaluate_verdict(mean_f1_v0: float, mean_f1_vk: float, boot: dict[str, float]) -> str:
    """Apply fixed pre-registered improvement rule."""
    if (mean_f1_vk - mean_f1_v0) >= 0.05 and boot["ci_99_low"] > 0.0:
        return "improved"
    return "no demonstrated improvement"


def _extract_feature_matrix(
    items: list[dict[str, Any]],
    *,
    use_envelope: bool,
    augment: bool,
    rng: np.random.Generator | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build feature matrix X and label array y from pre-sliced windows."""
    if not items:
        n_cols = len(FEATURE_NAMES) + (len(ENVELOPE_FEATURE_NAMES) if use_envelope else 0)
        return np.empty((0, n_cols), dtype=np.float64), np.empty((0,), dtype=object)

    wins = np.stack([it["window"] for it in items], axis=0)
    if augment:
        if rng is None:
            raise ValueError("rng must be provided when augment=True")
        wins = augment_windows(wins, rng)

    rows = []
    labels = []
    for i, it in enumerate(items):
        w = wins[i]
        base_f = extract_features(w, fs=TARGET_FS_HZ)
        if use_envelope:
            env_f = extract_envelope_features(w, shaft_hz=it["shaft_hz"], factors=it["factors"], fs=TARGET_FS_HZ)
            rows.append(np.concatenate([base_f, env_f]))
        else:
            rows.append(base_f)
        labels.append(it["label"])
    return np.vstack(rows), np.asarray(labels)


def run_experiment() -> dict[str, Any]:
    """Run all 5 variants across the 3 CWRU LOSO folds and return the full results dict."""
    t_start = time.perf_counter()
    records = list_cwru_files(CWRU_DATASET_DIR)

    # Preload all CWRU file windows & metadata once (no augmentation, pure 12 kHz windows)
    cwru_cache: dict[str, dict[str, Any]] = {}
    fallback_rpm_files: list[str] = []
    for rec in records:
        rel = rec["rel_path"]
        rpm, used_fallback = resolve_cwru_rpm(rec["path"])
        if used_fallback:
            fallback_rpm_files.append(rel)
        sig = load_signal(rec["path"])
        wins = make_windows(sig, WINDOW_SIZE)
        factors = get_cwru_bearing_factors(rec["top_folder"])
        cwru_cache[rel] = {
            "rec": rec,
            "shaft_hz": rpm / 60.0,
            "factors": factors,
            "items": [
                {
                    "label": rec["label"],
                    "window": w,
                    "shaft_hz": rpm / 60.0,
                    "factors": factors,
                    "rel_path": rel,
                }
                for w in wins
            ],
        }

    # Precompute unaugmented base (12) and envelope (8) features per CWRU file for fast reuse
    base_feats_by_file: dict[str, np.ndarray] = {}
    env_feats_by_file: dict[str, np.ndarray] = {}
    for rel, info in cwru_cache.items():
        X_b, _ = _extract_feature_matrix(info["items"], use_envelope=False, augment=False)
        X_e = np.vstack(
            [
                extract_envelope_features(it["window"], it["shaft_hz"], it["factors"], TARGET_FS_HZ)
                for it in info["items"]
            ]
        )
        base_feats_by_file[rel] = X_b
        env_feats_by_file[rel] = X_e

    # Load Paderborn training windows once (max 1,000 per class)
    pb_items = load_paderborn_training_windows(PADERBORN_DATA_DIR, max_per_class=1000, seed=SEED)
    X_pb_base, y_pb = _extract_feature_matrix(pb_items, use_envelope=False, augment=False)
    X_pb_env = np.vstack(
        [
            extract_envelope_features(it["window"], it["shaft_hz"], it["factors"], TARGET_FS_HZ)
            for it in pb_items
        ]
    )

    folds = make_loso_folds(records)
    variants = ("V0", "V1", "V2", "V3", "V4")
    variant_results: dict[str, Any] = {}
    pooled_file_scores: dict[str, list[float]] = {v: [] for v in variants}

    for vname in variants:
        use_env = vname in ("V1", "V4")
        use_aug = vname in ("V2", "V4")
        use_pb = vname in ("V3", "V4")

        fold_metrics: dict[str, Any] = {}
        for fold_idx, fsize in enumerate(FOLD_ORDER):
            train_recs, test_recs = folds[fsize]

            # Build training features (augmenting raw windows first if use_aug)
            if use_aug:
                train_items = []
                for rec in train_recs:
                    train_items.extend(cwru_cache[rec["rel_path"]]["items"])
                if use_pb:
                    train_items.extend(pb_items)
                aug_rng = np.random.default_rng(SEED + 100 * fold_idx + variants.index(vname))
                X_train, y_train = _extract_feature_matrix(
                    train_items, use_envelope=use_env, augment=True, rng=aug_rng
                )
            else:
                x_parts = []
                y_parts = []
                for rec in train_recs:
                    rel = rec["rel_path"]
                    xb = base_feats_by_file[rel]
                    x_parts.append(np.hstack([xb, env_feats_by_file[rel]]) if use_env else xb)
                    y_parts.extend([rec["label"]] * len(xb))
                if use_pb:
                    x_parts.append(np.hstack([X_pb_base, X_pb_env]) if use_env else X_pb_base)
                    y_parts.extend(y_pb.tolist())
                X_train = np.vstack(x_parts)
                y_train = np.asarray(y_parts)

            # Build unaugmented test features
            x_test_parts = []
            y_test_parts = []
            test_file_slices: list[tuple[str, int, int]] = []
            offset = 0
            for rec in test_recs:
                rel = rec["rel_path"]
                xb = base_feats_by_file[rel]
                xf = np.hstack([xb, env_feats_by_file[rel]]) if use_env else xb
                x_test_parts.append(xf)
                y_test_parts.extend([rec["label"]] * len(xf))
                test_file_slices.append((rel, offset, offset + len(xf)))
                offset += len(xf)
            X_test = np.vstack(x_test_parts)
            y_test = np.asarray(y_test_parts)

            clf = RandomForestClassifier(
                n_estimators=200,
                class_weight="balanced",
                random_state=SEED,
            )
            clf.fit(X_train, y_train)
            y_pred = clf.predict(X_test)

            # Per-file accuracy pooled across folds for paired bootstrap
            for _, start, end in test_file_slices:
                file_acc = float(np.mean(y_pred[start:end] == y_test[start:end]))
                pooled_file_scores[vname].append(file_acc)

            macro_f1_4 = float(f1_score(y_test, y_pred, labels=CLASS_NAMES, average="macro", zero_division=0))
            fault_classes = ["IR", "B", "OR"]
            fault_mask = np.isin(y_test, fault_classes)
            macro_f1_3 = float(
                f1_score(
                    y_test[fault_mask],
                    y_pred[fault_mask],
                    labels=fault_classes,
                    average="macro",
                    zero_division=0,
                )
            )
            _, rec_arr, f1_arr, sup_arr = precision_recall_fscore_support(
                y_test, y_pred, labels=CLASS_NAMES, zero_division=0
            )
            test_file_counts = Counter(r["label"] for r in test_recs)
            per_class = {
                cls: {
                    "f1": round(float(f1_arr[i]), 4),
                    "recall": round(float(rec_arr[i]), 4),
                    "test_files": int(test_file_counts[cls]),
                    "test_windows": int(sup_arr[i]),
                }
                for i, cls in enumerate(CLASS_NAMES)
            }
            fold_metrics[fsize] = {
                "macro_f1_4class": round(macro_f1_4, 4),
                "macro_f1_3class_faults": round(macro_f1_3, 4),
                "ir_recall": round(float(rec_arr[CLASS_NAMES.index("IR")]), 4),
                "per_class": per_class,
                "train_windows_total": int(len(X_train)),
                "test_windows_total": int(len(X_test)),
            }

        mean_4 = round(float(np.mean([fold_metrics[f]["macro_f1_4class"] for f in FOLD_ORDER])), 4)
        mean_3 = round(float(np.mean([fold_metrics[f]["macro_f1_3class_faults"] for f in FOLD_ORDER])), 4)
        mean_ir_rec = round(float(np.mean([fold_metrics[f]["ir_recall"] for f in FOLD_ORDER])), 4)
        mean_per_class_f1 = {
            cls: round(float(np.mean([fold_metrics[f]["per_class"][cls]["f1"] for f in FOLD_ORDER])), 4)
            for cls in CLASS_NAMES
        }
        variant_results[vname] = {
            "folds": fold_metrics,
            "mean": {
                "macro_f1_4class": mean_4,
                "macro_f1_3class_faults": mean_3,
                "ir_recall": mean_ir_rec,
                "per_class_f1": mean_per_class_f1,
            },
        }

    v0_mean = variant_results["V0"]["mean"]["macro_f1_4class"]
    comparisons: dict[str, Any] = {}
    for vname in ("V1", "V2", "V3", "V4"):
        boot = paired_bootstrap_ci(
            np.asarray(pooled_file_scores["V0"]),
            np.asarray(pooled_file_scores[vname]),
            n_boot=10000,
            seed=SEED,
        )
        vk_mean = variant_results[vname]["mean"]["macro_f1_4class"]
        verdict = evaluate_verdict(v0_mean, vk_mean, boot)
        comparisons[vname] = {
            "delta_macro_f1_4class": round(vk_mean - v0_mean, 4),
            "bootstrap_99": boot,
            "verdict": verdict,
        }

    runtime_sec = round(time.perf_counter() - t_start, 2)
    return {
        "runtime_sec": runtime_sec,
        "seed": SEED,
        "fold_order": list(FOLD_ORDER),
        "normal_test_by_fold": NORMAL_TEST_BY_FOLD,
        "fallback_rpm_files": sorted(fallback_rpm_files),
        "paderborn_train_windows": dict(Counter(it["label"] for it in pb_items)),
        "variants": variant_results,
        "comparisons_vs_v0": comparisons,
    }


def render_experiment_markdown(results: dict[str, Any]) -> str:
    """Render deterministic markdown summary from experiment results."""
    lines: list[str] = [
        "# CWRU Bearing Improvement Experiment",
        "",
        "## Purpose",
        "Evaluate whether fixed Hilbert-envelope features, training-time augmentation, and Paderborn training data improve leave-one-fault-size-out generalization over the baseline 12-feature Random Forest (`V0`), without tuning or modifying the deployed model.",
        "",
        "## Protocol Summary",
        "- **Folds:** Leave-one-fault-size-out on CWRU (`007`, `014`, `021`), split by `.mat` file before slicing 2,048-sample windows at 12 kHz (`028` stays in train). Normal test files: `97_Normal_0.mat` (`007`), `98_Normal_1.mat` (`014`), `99_Normal_2.mat` (`021`).",
        "- **Model:** `RandomForestClassifier(n_estimators=200, class_weight='balanced', random_state=42)`.",
        "- **Variants:** `V0` (12 base features), `V1` (`V0` + 8 envelope-spectrum features at 1x/2x `BPFO/BPFI/BSF/FTF`), `V2` (`V0` + training-time scale/noise augmentation), `V3` (`V0` + up to 1,000 Paderborn windows/class for `Normal`/`IR`/`OR`), `V4` (`V1 + V2 + V3`).",
        "- **Improvement Rule:** Mean 4-class macro-F1 >= `V0 + 0.05` AND 99% paired file-level bootstrap CI (10,000 resamples) entirely above `0.0`.",
        "",
        "## Results: 5 Variants x 3 Folds + Mean",
        "",
        "| Variant | Fold 007 (4-cls / 3-cls) | Fold 014 (4-cls / 3-cls) | Fold 021 (4-cls / 3-cls) | Mean 4-class Macro-F1 | Mean 3-class Macro-F1 | Mean IR Recall |",
        "| :--- | :---: | :---: | :---: | ---: | ---: | ---: |",
    ]
    for vname in ("V0", "V1", "V2", "V3", "V4"):
        vr = results["variants"][vname]
        f007 = vr["folds"]["007"]
        f014 = vr["folds"]["014"]
        f021 = vr["folds"]["021"]
        m = vr["mean"]
        lines.append(
            f"| `{vname}` | {f007['macro_f1_4class']:.4f} / {f007['macro_f1_3class_faults']:.4f} "
            f"| {f014['macro_f1_4class']:.4f} / {f014['macro_f1_3class_faults']:.4f} "
            f"| {f021['macro_f1_4class']:.4f} / {f021['macro_f1_3class_faults']:.4f} "
            f"| **{m['macro_f1_4class']:.4f}** | {m['macro_f1_3class_faults']:.4f} | {m['ir_recall']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Mean Per-Class F1 (Across 3 Folds)",
            "",
            "| Variant | Normal F1 | IR F1 | B F1 | OR F1 |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for vname in ("V0", "V1", "V2", "V3", "V4"):
        pc = results["variants"][vname]["mean"]["per_class_f1"]
        lines.append(
            f"| `{vname}` | {pc['Normal']:.4f} | {pc['IR']:.4f} | {pc['B']:.4f} | {pc['OR']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Paired Bootstrap (99% CI) & Verdict vs V0",
            "",
            "| Variant | Delta Macro-F1 (4-cls) | Mean File Acc Diff | 99% Bootstrap CI | Verdict |",
            "| :--- | ---: | ---: | :---: | :--- |",
        ]
    )
    for vname in ("V1", "V2", "V3", "V4"):
        c = results["comparisons_vs_v0"][vname]
        b = c["bootstrap_99"]
        lines.append(
            f"| `{vname}` | {c['delta_macro_f1_4class']:+.4f} | {b['mean_diff']:+.4f} "
            f"| [{b['ci_99_low']:+.4f}, {b['ci_99_high']:+.4f}] | **{c['verdict']}** |"
        )

    fallback_list = ", ".join(f"`{p}`" for p in results.get("fallback_rpm_files", [])) or "none"
    lines.extend(
        [
            "",
            "## Limitations",
            "- Only 3 leave-one-fault-size-out folds (`007`, `014`, `021`) are available for 4-class evaluation.",
            "- `Normal` is tested on a single file per fold (`97_Normal_0.mat`, `98_Normal_1.mat`, `99_Normal_2.mat`).",
            "- 2,048-sample windows at 12 kHz give coarse raw frequency resolution (`12000 / 2048 = 5.86 Hz` per raw bin).",
            f"- Nominal load-speed fallback (`1797/1772/1750/1730 RPM`) was used for the {len(results.get('fallback_rpm_files', []))} files without an `X*RPM` variable: {fallback_list}.",
            "- Paderborn (`K001..K004`, `KA01/03/04/16`, `KI01/03/04/18`) comes from a different test rig and has no Ball (`B`) class.",
            "- Four comparisons (`V1`–`V4` vs `V0`) are evaluated on one dataset.",
            "- Exploratory only; no deployed model or `models/cwru_metrics.json` is changed.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    results = run_experiment()
    RESULTS_JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    REPORT_MD_PATH.write_text(render_experiment_markdown(results), encoding="utf-8")
    print(f"Finished in {results['runtime_sec']} s")
    print(f"Wrote {RESULTS_JSON_PATH}")
    print(f"Wrote {REPORT_MD_PATH}")


if __name__ == "__main__":
    main()
