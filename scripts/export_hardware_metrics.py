"""
M5-5 · Export Hardware ML Metrics & Evaluation Report (`docs/hardware_ml_metrics.md`).

Reads models/cwru_metrics.json and computes Joint Health Score summaries read-only
via src.maintenance.motor_health.score_joint_health(), writing a deterministic
markdown report (running twice produces an identical file).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

# Ensure repository root is on sys.path when executed directly as a script
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.maintenance.motor_health import (
    DEGRADATION_CSV_PATH,
    WEIGHT_CURRENT,
    WEIGHT_THERMAL,
    WEIGHT_WEAR,
    load_motor_model,
    score_joint_health,
)
from src.maintenance.simulate_scenarios import (
    make_asymmetry,
    make_fatigue,
    make_normal_walk,
    make_thermal,
)

METRICS_JSON_PATH = PROJECT_ROOT / "models" / "cwru_metrics.json"
OUTPUT_MD_PATH = PROJECT_ROOT / "docs" / "hardware_ml_metrics.md"


def _format_split_section(heading: str, split_data: dict) -> list[str]:
    """Format one CWRU evaluation split (Macro-F1, per-class table, confusion matrix)."""
    # Extract class names, per-class metrics, and confusion matrix from JSON
    classes = split_data["class_names"]
    per_class = split_data["per_class"]
    cm = split_data["confusion_matrix"]

    lines = [
        f"### {heading}",
        "",
        f"- **Macro-F1:** `{split_data['macro_f1']:.4f}`",
        f"- **Train / Test Totals:** `{split_data['train_files_total']}` train files (`{split_data['train_windows_total']}` windows) | "
        f"`{split_data['test_files_total']}` test files (`{split_data['test_windows_total']}` windows)",
        "",
        "| Class | Test Files | Test Windows | Precision | Recall | F1 |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]

    # Add one row per bearing class
    for cls in classes:
        c = per_class[cls]
        lines.append(
            f"| `{cls}` | {c['test_files']} | {c['test_windows']} | "
            f"{c['precision']:.4f} | {c['recall']:.4f} | {c['f1']:.4f} |"
        )

    # Add confusion matrix table (rows = true class, columns = predicted class)
    lines.extend(
        [
            "",
            "**Confusion Matrix** (rows = true class, columns = predicted class):",
            "",
            "| True \\ Pred | " + " | ".join(f"`{c}`" for c in classes) + " |",
            "| :--- | " + " | ".join("---:" for _ in classes) + " |",
        ]
    )
    for cls, row in zip(classes, cm):
        lines.append(f"| `{cls}` | " + " | ".join(str(v) for v in row) + " |")
    lines.append("")
    return lines


def build_metrics_markdown(
    metrics_path: Path = METRICS_JSON_PATH,
    degradation_csv_path: Path = DEGRADATION_CSV_PATH,
) -> str:
    """Build the full deterministic Markdown report from saved CWRU JSON and motor_health."""
    # Read CWRU benchmark metrics JSON
    metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
    feature_names = metrics["feature_names"]
    split_a = metrics["split_a"]
    split_b = metrics["split_b"]

    # Score the 4 simulated gait scenarios read-only using the saved IsolationForest bundle
    bundle = load_motor_model()
    scenario_rows = []
    for name, builder in [
        ("normal", make_normal_walk),
        ("asymmetry", make_asymmetry),
        ("fatigue", make_fatigue),
        ("thermal", make_thermal),
    ]:
        res = score_joint_health(builder(), model_bundle=bundle)["hip_l"]
        scenario_rows.append((name, res))

    # Score actuator_degradation.csv row-by-row across the 4 operating-hour segments
    bench_df = pd.read_csv(degradation_csv_path)
    row_scores = [
        score_joint_health(bench_df.iloc[[i]], model_bundle=bundle)["hip_l"]["score"]
        for i in range(len(bench_df))
    ]
    bench_df = bench_df.assign(health_score=row_scores)

    segment_defs = [
        ("0-360 h (normal fit)", 0.0, 360.0),
        ("362-418 h (late normal)", 362.0, 418.0),
        ("420-528 h (early wear / warning)", 420.0, 528.0),
        ("530-598 h (critical wear)", 530.0, 600.0),
    ]
    segment_rows = []
    for label, lo, hi in segment_defs:
        seg = bench_df[(bench_df["operating_hours"] >= lo) & (bench_df["operating_hours"] <= hi)]
        s = seg["health_score"]
        segment_rows.append(
            {
                "label": label,
                "n": len(seg),
                "mean": float(s.mean()),
                "min": float(s.min()),
                "max": float(s.max()),
                "frac_below_40": float((s < 40.0).mean()),
            }
        )

    # Assemble the Markdown document in fixed order (no timestamps so output is deterministic)
    lines: list[str] = [
        "# Track 5 Hardware ML Metrics & Evaluation (`M5-5`)",
        "",
        "## 1. Purpose",
        "",
        "This report documents the offline evaluation of Track 5 (`AI 3`) hardware models:",
        "- **What the bearing benchmark tests:** Whether a Random Forest trained on vibration features can classify bearing condition (`Normal`, `IR` inner race, `B` ball, `OR` outer race) on a rotating-machinery test rig.",
        "- **What it does not test:** It is a public industrial bearing test rig (Case Western Reserve University), **not** COSMOS Bionics exoskeleton hardware and **not** OEM actuator validation.",
        "",
        "## 2. CWRU Bearing Dataset & Feature Pipeline",
        "",
        "- **Files:** `161` `.mat` recordings across `4` classes (`Normal`, `IR`, `B`, `OR`).",
        "- **Channel selection:** `FE` (fan-end accelerometer) for `12k_Fan_End_Bearing_Fault_Data` files, and `DE` (drive-end accelerometer) for `12k_Drive_End_Bearing_Fault_Data`, `48k_Drive_End_Bearing_Fault_Data`, and `Normal` files (matching each variable key to the file's numeric ID).",
        "- **Sampling rate normalization:** Every `48 kHz` recording (`48k_Drive_End_Bearing_Fault_Data` and `Normal`) is downsampled to `12 kHz` with `scipy.signal.decimate(x, 4)` before windowing so all windows share the same duration and frequency axis.",
        f"- **Windowing:** Non-overlapping `{metrics['window_size']}`-sample windows at `{int(metrics['target_fs_hz']):,}` Hz.",
        f"- **{len(feature_names)} Extracted Features (`{metrics.get('model_version', 'v0')}`):** {', '.join(f'`{f}`' for f in feature_names)}.",
        "",
        "## 3. CWRU Bearing Classifier Results",
        "",
    ]

    lines.extend(_format_split_section("Split (a) - Stratified 80/20 by File", split_a))
    lines.extend(_format_split_section("Split (b) - Unseen Fault Size 0.014 in (Normal Split by File)", split_b))

    prev_v0 = metrics.get("previous_v0_baseline")
    if isinstance(prev_v0, dict) and prev_v0.get("split_a_macro_f1") is not None:
        lines.extend(
            [
                "### Previous V0 Baseline (12 Time + FFT Features, Archived Reference)",
                "",
                f"- **Split (a) Macro-F1:** `{float(prev_v0['split_a_macro_f1']):.4f}`",
                f"- **Split (b) Macro-F1:** `{float(prev_v0['split_b_macro_f1']):.4f}` "
                f"(unseen `0.014 in` inner-race `IR` F1: `{float(prev_v0.get('split_b_ir_f1', 0.0)):.4f}`, `0.00`)",
                "",
            ]
        )

    ir_f1_b = float(split_b["per_class"]["IR"]["f1"])
    norm_f1_a = float(split_a["per_class"]["Normal"]["f1"])
    norm_f1_b = float(split_b["per_class"]["Normal"]["f1"])
    lines.extend(
        [
            "## 4. Limitations",
            "",
            "- **Single `Normal` test file:** The `Normal` class has only `4` files total, so it was tested on a **single file** (`59` windows) in both Split (a) and Split (b).",
            f"- **Unseen fault size inner-race weakness:** In Split (b) (holding out fault size `0.014 in`), inner-race (`IR`) F1 is `{ir_f1_b:.4f}` (improved from `0.00` in V0, but still very low).",
            f"- **Fault detection vs. fault naming:** The model separates faulty from healthy bearings well (`Normal` F1 `{norm_f1_a:.4f}` in Split (a) and `{norm_f1_b:.4f}` in Split (b)), but names the exact fault type poorly on an unseen bearing.",
            "- **Untested mechanism hypothesis:** The likely reason (different physical bearing installations per fault size shifting vibration spectra) is a hypothesis that was not tested.",
            f"- **Small test set:** The `0.90` Macro-F1 target was reached (`{split_a['macro_f1']:.4f}`) on a small `{split_a['test_files_total']}`-file test set.",
            "- **Rig scope:** The classifier has not been shown to work outside the CWRU rig.",
            "",
            "## 5. Joint Health Score (`M5-3`)",
            "",
            "The Joint Health Score (`0-100%` per joint: `hip_l`, `hip_r`, `knee_l`, `knee_r`) combines three components read from `src/maintenance/motor_health.py`:",
            f"- **Wear (`IsolationForest` on `0-360 h` normal bench data):** weight `{WEIGHT_WEAR:.2f}` (`{int(WEIGHT_WEAR * 100)}%`)",
            f"- **Thermal margin (against `65.0 °C` limit):** weight `{WEIGHT_THERMAL:.2f}` (`{int(WEIGHT_THERMAL * 100)}%`)",
            f"- **Current margin (against `12.0 A` limit):** weight `{WEIGHT_CURRENT:.2f}` (`{int(WEIGHT_CURRENT * 100)}%`)",
            "",
            "- **Peak-based scoring:** Evaluates the peak (`max`) temperature and current over a bout rather than the mean so transient thermal/current spikes are not hidden.",
            "- **Safety ceiling:** Whenever peak temperature exceeds `65.0 °C`, peak current exceeds `12.0 A`, or an unsafe `error_code` is active, a safety ceiling caps the score into `Critical` (`< 40%`).",
            "- **Validation status:** This score is a **demo heuristic calibrated on simulated bench data, not clinically validated**.",
            "",
            "### Four Simulated 50 Hz Scenarios",
            "",
            "| Scenario | Score (%) | Status | Wear (%) | Thermal (%) | Current (%) | Safety Ceiling |",
            "| :--- | ---: | :--- | ---: | ---: | ---: | :---: |",
        ]
    )

    for name, res in scenario_rows:
        lines.append(
            f"| `{name}` | {res['score']:.2f} | {res['status']} | {res['wear_pct']:.2f} | "
            f"{res['thermal_pct']:.2f} | {res['current_pct']:.2f} | {res['safety_ceiling_applied']} |"
        )

    lines.extend(
        [
            "",
            "### Four Bench Degradation Segments (`data/simulated/actuator_degradation.csv`)",
            "",
            "| Segment | Rows | Mean (%) | Min (%) | Max (%) | Fraction < 40% |",
            "| :--- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )

    for seg in segment_rows:
        lines.append(
            f"| {seg['label']} | {seg['n']} | {seg['mean']:.2f} | {seg['min']:.2f} | "
            f"{seg['max']:.2f} | {seg['frac_below_40']:.3f} |"
        )

    lines.extend(
        [
            "",
            "## 6. External checks (exploratory, not used to tune any model)",
            "",
            "The following were **one-off exploratory runs on external datasets and are not reproducible from this repository** (the external files are not tracked in Git):",
            "",
            "- **Paderborn K001 (healthy, 80 files, 64 kHz):** 10 files were resampled to 12 kHz and scored with the unchanged CWRU Random Forest; all 230 windows (10 of 10 files) were predicted as inner race instead of Normal.",
            "- **NASA IMS second test, bearing 1 (run-to-failure with no per-file labels; stages chosen by position in the run and by RMS level, not by annotation):** 20 files per stage, 20 kHz downsampled to 12 kHz, 120 windows per stage. Early: 70.8% Normal, 29.2% outer race. Mid: 72.5% Normal, 27.5% outer race. A later stage where RMS had risen: 96.7% outer race. Last 20 files: 90% flagged faulty, but only 22.5% as outer race and 65% as ball.",
            "- **Kaggle Electric Motor Temperature:** Not meaningful (a high-power traction motor running at 139 to 361 A, so every session scored 0 percent against the 12 A exoskeleton limit); not used.",
            "- **Conclusion:** The classifier transfers inconsistently across rigs; these are single-bearing, single-run checks with limited sample size.",
            "",
            "## 7. How to Reproduce",
            "",
            "Run these commands from the repository root in Windows PowerShell:",
            "",
            "```powershell",
            "# 1. Retrain the CWRU bearing classifier and regenerate models/cwru_metrics.json",
            r".\.venv\Scripts\python.exe src\maintenance\bearing_classifier.py",
            "",
            "# 2. Regenerate this metrics report",
            r".\.venv\Scripts\python.exe scripts\export_hardware_metrics.py",
            "",
            "# 3. Run the full test suite",
            r".\.venv\Scripts\python.exe -m pytest -q",
            "```",
            "",
        ]
    )

    return "\n".join(lines)


def export_hardware_metrics(
    metrics_path: Path = METRICS_JSON_PATH,
    output_path: Path = OUTPUT_MD_PATH,
) -> Path:
    """Write the generated hardware metrics Markdown document to disk."""
    # Generate Markdown and write deterministically with UTF-8 encoding
    content = build_metrics_markdown(metrics_path=metrics_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path


if __name__ == "__main__":
    out = export_hardware_metrics()
    print(f"Wrote {out}")
