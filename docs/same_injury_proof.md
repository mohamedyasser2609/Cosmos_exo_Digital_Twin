# M2-5 Same-Injury Divergence Proof

## Scope

- Measured and synthetic evidence are reported separately.
- The measured comparison uses EXOSTIM S01 and S03.
- Both are measured SCI patients in the EXOSTIM tSCS arm and documented AIS D (injury levels T9 and D10).
- Their baseline LEMS values are 24 and 19, so this is a comparable-injury comparison rather than a claim of identical injury/baseline profiles.
- The synthetic twin pair is deterministic software data: baseline LEMS 24 for both, then 28 versus 34 at interim and 32 versus 38 at Follow-Up.
- Synthetic profile, assessment, and session provenance remains `simulated` throughout; observed scenario trajectories are shown without unsupported forecast curves.
- Synthetic divergence does not prove clinical effectiveness.

## Measured EXOSTIM S01/S03

| Patient | Baseline | Interim | Follow-Up | Baseline-origin forecast | Interim-origin forecast | Interim plan result |
|---|---:|---:|---:|---|---|---|
| EXOSTIM_S01 | 24 | 30 | 34 | unavailable | unavailable | not ranked |
| EXOSTIM_S03 | 19 | 24 | 24 (carried forward; not observed) | unavailable | unavailable | not ranked |

Measured conclusion:

- Forecasts are unavailable because the source bundle has no independent observation-noise model.
- The measured baseline-to-interim LEMS trajectories differ; this is descriptive patient progress and does not establish a causal treatment effect.
- No plans are ranked: measured gait metrics and device telemetry are not available in this source bundle, so AI4 validation fails closed.

## Deterministic synthetic twin pair

| Twin | Baseline | Interim | Follow-Up | Baseline-origin forecast | Interim-origin forecast | Interim plan result |
|---|---:|---:|---:|---|---|---|
| M2_5_TWIN_A | 24 | 28 | 32 | unavailable | unavailable | not ranked |
| M2_5_TWIN_B | 24 | 34 | 38 | unavailable | unavailable | not ranked |

Synthetic conclusion:

- The pair begins with the same baseline and deterministic subsequent histories diverge.
- The displayed divergence is the simulated observed trajectory (baseline 24 for both; interim 28 versus 34), not a forecast or clinical evidence.
- Simulated inputs pass the same AI4 rules only when each gait and telemetry record is tagged simulated; safe plans receive prototype display ordering, not efficacy ranking, and require clinician sign-off.

## Chart

![Same-injury forecast divergence](same_injury_divergence.svg)

## Blockers

- Calendar 4-8 week forecasts are unavailable without assessment dates.
- No independently supported prior/noise package is bundled.
- Five-plan SCI FITT catalog exists (knowledge/fitt_plans_sci.json), but no validated 8-week plan-specific outcome effects exist; plan ranking remains unavailable/blocked.
- 10MWT is not used for this LEMS-specific divergence demonstration.
- Missing required gait metrics or telemetry causes AI4 plan comparison to fail closed, even when a caller sets `complete=True`.

## Leakage and isolation

- Baseline-origin forecasts expose only baseline history.
- Interim-origin forecasts expose baseline and interim history only.
- Follow-Up values are used only as chart/truth values, never to produce earlier forecasts.
- Each forecast uses only that named patient's eligible history; there is no cross-patient training.
- The source SQLite database and clinical source records are not modified.
