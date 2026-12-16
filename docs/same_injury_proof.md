# M2-5 Same-Injury Divergence Proof

## Scope

- Measured and synthetic evidence are reported separately.
- The measured comparison uses EXOSTIM S01 and S03.
- Both are measured SCI patients in the EXOSTIM tSCS arm and documented AIS D (injury levels T9 and D10).
- Their baseline LEMS values are 24 and 19, so this is a comparable-injury comparison rather than a claim of identical injury/baseline profiles.
- The synthetic twin pair is deterministic software data: baseline LEMS 24 for both, then 28 versus 34 at interim and 32 versus 38 at Follow-Up.
- Synthetic profile, assessment, and session provenance remains `simulated` throughout; synthetic forecasts are labeled software-demo-only.
- Synthetic divergence does not prove clinical effectiveness.

## Measured EXOSTIM S01/S03

| Patient | Baseline | Interim | Follow-Up | Baseline-origin forecast | Interim-origin forecast | Interim plan result |
|---|---:|---:|---:|---|---|---|
| EXOSTIM_S01 | 24 | 30 | 34 | unavailable | 33.000 | not ranked |
| EXOSTIM_S03 | 19 | 24 | 24 (carried forward; not observed) | unavailable | 27.000 | not ranked |

Measured conclusion:

- Only the Interim-origin follow-up forecast was supported by the existing three-visit fold model; baseline-origin history is insufficient.
- If the two interim forecasts differ, the divergence is patient-history sensitive. It does not establish a causal treatment effect.
- No plans are ranked: measured gait metrics and device telemetry are not available in this source bundle, so AI4 validation fails closed.

## Deterministic synthetic twin pair

| Twin | Baseline | Interim | Follow-Up | Baseline-origin forecast | Interim-origin forecast | Interim plan result |
|---|---:|---:|---:|---|---|---|
| M2_5_TWIN_A | 24 | 28 | 32 | unavailable | 32.000 | not ranked |
| M2_5_TWIN_B | 24 | 34 | 38 | unavailable | 42.154 | not ranked |

Synthetic conclusion:

- The pair begins with the same baseline and deterministic subsequent histories diverge.
- Any differing forecast is a simulated software-behavior demonstration, not clinical evidence or treatment effectiveness.
- No synthetic plan rankings are produced; simulated provenance does not satisfy measured-patient safety validation.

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
- Held-out measured patients are excluded from training in the existing fold forecaster.
- The source SQLite database and clinical source records are not modified.
