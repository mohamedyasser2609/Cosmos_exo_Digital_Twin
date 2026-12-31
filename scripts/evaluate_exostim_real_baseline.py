"""Patient-held-out, longitudinal baseline evaluation on measured EXOSTIM data."""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.ai.a2_real_data import load_real_sci_assessments, patient_level_split
from scripts.ingest_exostim_real_data import DEFAULT_OUTPUT


DEFAULT_RESULTS = (
    PROJECT_ROOT
    / "data"
    / "processed"
    / "real_sci"
    / "exostim_internal_evaluation.json"
)
ORDINAL_OUTCOMES = frozenset({"mas_score", "wisci_ii"})
OUTCOMES = (
    "lems",
    "scim_iii",
    "walk_10m_speed_ms",
    "walk_6m_dist_m",
    "tug_sec",
    "wisci_ii",
    "mas_score",
)


def _metric_values(actual: list[float], predicted: list[float]) -> dict[str, float]:
    errors = [prediction - truth for truth, prediction in zip(actual, predicted)]
    return {
        "mae": sum(abs(error) for error in errors) / len(errors),
        "rmse": math.sqrt(sum(error * error for error in errors) / len(errors)),
    }


def _bootstrap_metric_ci(
    actual: list[float],
    predicted: list[float],
    *,
    seed: int,
    iterations: int = 2000,
) -> dict[str, dict[str, float]] | None:
    if len(actual) < 10:
        return None
    generator = random.Random(seed)
    sample_count = len(actual)
    metric_samples: dict[str, list[float]] = {"mae": [], "rmse": []}
    for _ in range(iterations):
        indexes = [generator.randrange(sample_count) for _ in range(sample_count)]
        metrics = _metric_values(
            [actual[index] for index in indexes],
            [predicted[index] for index in indexes],
        )
        for metric, value in metrics.items():
            metric_samples[metric].append(value)
    result: dict[str, dict[str, float]] = {}
    for metric, samples in metric_samples.items():
        samples.sort()
        result[metric] = {
            "lower_95": samples[int(0.025 * (iterations - 1))],
            "upper_95": samples[int(0.975 * (iterations - 1))],
        }
    return result


def evaluate(input_path: Path, *, seed: int = 20261231) -> dict[str, Any]:
    rows = load_real_sci_assessments(input_path)
    patient_ids = tuple(sorted({row["patient_id"] for row in rows}))
    train_ids, test_ids = patient_level_split(patient_ids, seed=seed)
    eligible: dict[str, dict[str, dict[str, float]]] = defaultdict(
        lambda: defaultdict(dict)
    )
    intervention_by_patient: dict[str, str] = {}
    for row in rows:
        patient_id = row["patient_id"]
        intervention = row["intervention_group"].strip()
        if not intervention:
            raise ValueError("An EXOSTIM patient has no recorded intervention arm.")
        previous_intervention = intervention_by_patient.setdefault(
            patient_id, intervention
        )
        if previous_intervention != intervention:
            raise ValueError(
                "A patient has conflicting intervention assignments; refusing to score."
            )
        if row["eligible_for_forecasting"] != "true":
            continue
        if row["source_status"] != "observed":
            continue
        if not row["value"]:
            raise ValueError(
                "A row marked eligible has no normalized value; refusing to score."
            )
        value = float(row["value"])
        if not math.isfinite(value):
            raise ValueError("A non-finite value was found; refusing to score.")
        outcome = row["target_field"]
        stage = row["assessment_stage"]
        if stage in {"interim", "followup"}:
            eligible[outcome][patient_id][stage] = value

    outcome_results: list[dict[str, Any]] = []
    for outcome in OUTCOMES:
        train_pairs = [
            (
                patient_id,
                intervention_by_patient[patient_id],
                values["interim"],
                values["followup"],
            )
            for patient_id, values in eligible[outcome].items()
            if patient_id in train_ids
            and {"interim", "followup"} <= set(values)
        ]
        test_pairs = [
            (
                patient_id,
                intervention_by_patient[patient_id],
                values["interim"],
                values["followup"],
            )
            for patient_id, values in eligible[outcome].items()
            if patient_id in test_ids
            and {"interim", "followup"} <= set(values)
        ]
        result: dict[str, Any] = {
            "outcome": outcome,
            "horizon": "post_intervention_to_one_month_followup",
            "test_patient_count": len(test_pairs),
            "training_patient_count_with_eligible_pairs": len(train_pairs),
            "test_patient_count_by_intervention": {
                arm: sum(pair[1] == arm for pair in test_pairs)
                for arm in sorted({pair[1] for pair in test_pairs})
            },
            "patient_level_split": True,
            "ordinal_outcome": outcome in ORDINAL_OUTCOMES,
            "status": "insufficient_test_followups",
        }
        if not test_pairs:
            outcome_results.append(result)
            continue

        test_actual = [followup for _, _, _, followup in test_pairs]
        test_no_change = [interim for _, _, interim, _ in test_pairs]
        if outcome in ORDINAL_OUTCOMES:
            result.update(
                {
                    "status": "ordinal_no_change_baseline_only",
                    "no_change_exact_category_accuracy": sum(
                        prediction == actual
                        for prediction, actual in zip(test_no_change, test_actual)
                    )
                    / len(test_pairs),
                    "no_change_mean_absolute_category_error": sum(
                        abs(prediction - actual)
                        for prediction, actual in zip(test_no_change, test_actual)
                    )
                    / len(test_pairs),
                    "mean_change_model_status": (
                        "not_evaluated_no_validated_ordinal_transition_model"
                    ),
                    "confidence_interval": None,
                }
            )
            outcome_results.append(result)
            continue

        no_change_metrics = _metric_values(test_actual, test_no_change)
        result["no_change_baseline"] = no_change_metrics
        result["no_change_baseline_ci"] = _bootstrap_metric_ci(
            test_actual, test_no_change, seed=seed
        )
        training_deltas: dict[str, list[float]] = defaultdict(list)
        for _, intervention, interim, followup in train_pairs:
            training_deltas[intervention].append(followup - interim)
        training_changes = {
            arm: sum(changes) / len(changes)
            for arm, changes in training_deltas.items()
            if len(changes) >= 2
        }
        missing_arms = sorted(
            {intervention for _, intervention, _, _ in test_pairs}
            - set(training_changes)
        )
        if missing_arms:
            result.update(
                {
                    "status": "insufficient_training_pairs_within_intervention_arm",
                    "mean_change_model_unavailable_arms": missing_arms,
                }
            )
            outcome_results.append(result)
            continue

        model_predictions = [
            interim + training_changes[intervention]
            for _, intervention, interim, _ in test_pairs
        ]
        result.update(
            {
                "status": "exploratory_internal_patient_holdout",
                "training_mean_followup_change_by_intervention": {
                    arm: {
                        "training_patient_count": len(training_deltas[arm]),
                        "mean_change": training_changes[arm],
                    }
                    for arm in sorted(training_changes)
                },
                "mean_change_forecast_patient_count": len(test_pairs),
                "mean_change_forecast": _metric_values(
                    test_actual, model_predictions
                ),
                "mean_change_forecast_ci": _bootstrap_metric_ci(
                    test_actual, model_predictions, seed=seed
                ),
            }
        )
        outcome_results.append(result)

    return {
        "evaluation_type": "real_measured_data_internal_holdout",
        "source_dataset": "zenodo_10995944_exostim_sci_rct",
        "source_status_filter": "observed only; carried-forward/noncompletion excluded",
        "outcome_origin": "post_intervention",
        "target_timepoint": "one_month_followup",
        "split_method": "deterministic SHA-256 patient-level 80/20 split",
        "seed": seed,
        "patients_total": len(patient_ids),
        "training_patients": len(train_ids),
        "test_patients": len(test_ids),
        "patient_overlap_between_splits": 0,
        "repeated_assessments_kept_in_one_split": True,
        "intervention_arms_kept_separate_for_mean_change": True,
        "confidence_interval_method": (
            "2,000 patient bootstrap samples; 95% percentile interval for test "
            "MAE/RMSE only when n>=10; conditional on fixed training predictions"
        ),
        "clinical_validation_claimed": False,
        "external_validation": False,
        "outcomes": outcome_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULTS)
    parser.add_argument("--seed", type=int, default=20261231)
    args = parser.parse_args()
    result = evaluate(args.input, seed=args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    print(
        f"Evaluated genuine EXOSTIM follow-ups for {result['test_patients']} "
        f"held-out patients; clinical validation is not claimed."
    )
    print(f"Results: {args.output}")


if __name__ == "__main__":
    main()
