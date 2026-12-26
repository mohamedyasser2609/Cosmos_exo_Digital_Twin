# M2-5 Same-Injury Divergence Proof

## Scope

- Measured and synthetic evidence are reported separately.
- The demonstration inspected two measured trajectories; individual identifiers, clinical values, and injury details are omitted from this publishing report.
- The deterministic software simulation uses a pair of profiles with a shared starting condition and divergent later trajectories. Exact simulated values are omitted.
- Synthetic profile, assessment, and session provenance remains `simulated`; it is not clinical evidence or proof of effectiveness.
- Forecast cells use a configurable, patient-local academic prototype fallback. These are assumptions, not evidence-gated research forecasts.

## Measured demonstration

- Numeric prototype forecasts are assumption-driven because no independent observation-noise model is available; evidence-gated research forecasts remain unavailable.
- The measured trajectories exercise the patient-local pipeline only; they do not estimate a cohort treatment effect.
- Required gait metrics and device telemetry are unavailable in this source bundle, so AI4 validation fails closed and no measured plan receives an approved rank.

## Deterministic synthetic twin pair

- The two deterministic profiles begin from the same simulated condition and their subsequent histories diverge.
- This is simulated software behavior, not a forecast or clinical evidence.
- The simulated profiles have no patient safety gait or telemetry records, so AI4 fails closed and no plan receives an approved rank. Any display-only simulation score is not an approved ranking score.

## Baseline and interim comparison summary (8 cases)

Across eight measured and simulated comparisons (four per provenance), all eight remain `safety_status=unavailable` / `ranking_status=not_ranked` because required gait metrics and device telemetry are absent. No approved ranking scores are produced. Any display-only simulation score is not an approved ranking score and never bypasses AI4.

## Chart

![Same-injury demonstration design](same_injury_divergence.svg)

## Blockers

- Calendar 4–8 week forecasts are unavailable without assessment dates.
- No independently supported prior/noise package is bundled.
- No validated 8-week plan-specific treatment effects are bundled.
- When required gait or telemetry inputs are absent, AI4 fails closed. The schedule-load proxy runs only after AI4 validates supplied safety context.
- 10MWT is not used for this LEMS-specific divergence demonstration.
- Missing required gait metrics or telemetry causes AI4 plan comparison to fail closed, even when a caller sets `complete=True`.

## Leakage and isolation

- Baseline-origin forecasts expose only baseline history.
- Interim-origin forecasts expose baseline and interim history only.
- Follow-Up values are used only as chart/truth values, never to produce earlier forecasts.
- Each forecast uses only the forecast subject's eligible history; there is no cross-patient training.
- The source SQLite database and clinical source records are not modified.
