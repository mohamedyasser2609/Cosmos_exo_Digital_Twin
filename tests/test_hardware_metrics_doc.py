"""Tests for M5-5 hardware ML metrics export script and generated Markdown doc."""

import json
from pathlib import Path

from scripts.export_hardware_metrics import (
    METRICS_JSON_PATH,
    OUTPUT_MD_PATH,
    export_hardware_metrics,
)


def test_export_is_deterministic_across_two_runs(tmp_path: Path):
    # Verify running export_hardware_metrics twice produces byte-for-byte identical output
    out_file = tmp_path / "hardware_ml_metrics.md"
    export_hardware_metrics(output_path=out_file)
    first_bytes = out_file.read_bytes()

    export_hardware_metrics(output_path=out_file)
    second_bytes = out_file.read_bytes()
    assert first_bytes == second_bytes


def test_generated_doc_contains_macro_f1_caveats_and_valid_confusion_matrices():
    # Verify docs/hardware_ml_metrics.md matches models/cwru_metrics.json values and caveats
    export_hardware_metrics()
    assert OUTPUT_MD_PATH.is_file()

    text = OUTPUT_MD_PATH.read_text(encoding="utf-8")
    metrics = json.loads(METRICS_JSON_PATH.read_text(encoding="utf-8"))

    f1_a = f"{metrics['split_a']['macro_f1']:.4f}"
    f1_b = f"{metrics['split_b']['macro_f1']:.4f}"
    assert f1_a in text
    assert f1_b in text
    assert "single file" in text
    assert "0.00" in text

    # Verify every confusion matrix in models/cwru_metrics.json sums to its split's test_windows_total
    for split_key in ("split_a", "split_b"):
        split = metrics[split_key]
        cm_sum = sum(sum(row) for row in split["confusion_matrix"])
        assert cm_sum == split["test_windows_total"]
