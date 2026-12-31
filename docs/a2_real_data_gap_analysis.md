# A2 Real-Data Outcome Coverage and Gap Analysis

## Acquired and validated data

Four source records were acquired from their official Zenodo download endpoints and their file hashes were checked against Zenodo metadata. Three contain individual-level measured clinical records:

- EXOSTIM: 27 pseudonymous SCI participants.
- Institut Guttmann: 26 pseudonymous SCI participants.
- HNPT: 6 pseudonymous cervical-SCI participants (plus 5 controls in the full record; controls are excluded from A2).

These are study-specific counts, not a deduplicated person count. No cross-study linkage was attempted. The fourth acquired source, the thoracic-SCI workbook, is aggregate/figure data and contributes no patient-level records.

## Outcome / horizon coverage

The EXOSTIM workbook reports three labeled assessments: baseline, post-intervention after 20 Lokomat sessions, and one-month follow-up. No exact dates or day intervals are supplied. Its workbook contains 27 × 7 = 567 patient/outcome/stage cells: 423 `observed`, 123 `non_completion`, and 21 `last_result_carry_forward`. Only `observed` cells with valid values enter the separate real-data evaluation. The 10MWT target is speed calculated from measured seconds.

The table below reports actual eligible post-to-one-month pairs, split by patient. The 21/6 split is fixed by deterministic patient-level hashing; all observations from a person remain in one partition. This is one internal holdout, not cross-validation.

| Outcome | Acquired EXOSTIM patients with eligible post→follow-up pairs | Train pairs | Test patients with eligible target | Outcome type |
|---|---:|---:|---:|---|
| LEMS | 24 | 19 | 5 | Continuous points (bounded score) |
| SCIM III | 24 | 19 | 5 | Bounded score |
| 10MWT speed | 13 | 10 | 3 | Calculated m/s from measured test seconds |
| 6MWT distance | 13 | 10 | 3 | Meters |
| TUG | 13 | 10 | 3 | Seconds |
| WISCI II | 24 | 19 | 5 | Ordinal levels |
| MAS | 24 | 19 | 5 | Ordinal categories |

The Guttmann dataset supplies repeated pre/post LEMS and MAS values around 15-session treatment blocks in 26 people. It has no one-month or longer A2 gait-outcome follow-up and should remain a separate cohort/condition. HNPT provides six cervical-SCI people at T0/T1 but only upper-limb, cognition, fatigue, and usability measures. The thoracic workbook cannot be used as person-level validation. The credentialed PhysioNet release has gait signals and one clinical table per participant, but no longitudinal clinical outcome target series.

## Measured-data baseline results

The separate evaluator used observed EXOSTIM post-intervention values as the no-change forecast. For continuous outcomes it also compared a deliberately simple training-cohort mean post→follow-up change, learned only from the 21 training patients. Each test patient contributed at most one follow-up per outcome. These are real held-out observations, but the test n is only 3–5.

| Outcome | Test n | No-change MAE / RMSE | Training mean-change MAE / RMSE | CI |
|---|---:|---:|---:|---|
| LEMS | 5 | 3.80 / 4.45 points | 2.12 / 2.66 points | Not estimated; n < 10 |
| SCIM III | 5 | 5.00 / 6.31 points | 5.06 / 5.86 points | Not estimated; n < 10 |
| 10MWT speed | 3 | 0.093 / 0.109 m/s | 0.108 / 0.156 m/s | Not estimated; n < 10 |
| 6MWT distance | 3 | 30.38 / 36.98 m | 27.23 / 29.24 m | Not estimated; n < 10 |
| TUG | 3 | 9.13 / 10.75 s | 8.90 / 9.90 s | Not estimated; n < 10 |
| WISCI II (ordinal) | 5 | 40% exact-category accuracy; 3.40 mean absolute category error | Not evaluated; no ordinal transition model | Not estimated |
| MAS (ordinal) | 5 | 80% exact-category accuracy; 0.20 mean absolute category error | Not evaluated; no ordinal transition model | Not estimated |

The output is in `data/processed/real_sci/exostim_internal_evaluation.json`. The mean-change predictor is stratified by the source-recorded tSCS/sham assignment; this is a predictive grouping choice, not an intervention-effect comparison. Bootstrap confidence intervals were withheld because every test outcome had fewer than 10 independent patients. Calibration cannot be estimated from these counts. No SCI subgroup analysis is reported, as each would be smaller still. The mean-change predictor is a simple internal benchmark, not the existing A2 forecasting model.

**Interpretation:** these metrics are genuine internal holdout errors on observed source measurements and may be used to debug the research pipeline. Their tiny test sample, one-trial provenance, source-status exclusions, limited horizon, and lack of an external cohort make them highly unstable. They are not clinical validation, do not establish treatment effectiveness, and should not be used to guide care.

## Gaps before a real-data-driven A2 system

1. **More independent patients and sites.** A2 needs substantially larger cohorts and external validation. No dataset here supports calibration or robust subgroup performance.
2. **More repeated timepoints.** EXOSTIM has three labels and one follow-up at approximately one month. It does not supply 2-, 4-, 8-, 12-, and 24-week clinical trajectories or actual assessment dates. Guttmann is pre/post only.
3. **Outcome-specific usable follow-ups.** Only 13 of 27 EXOSTIM subjects have eligible post-to-follow-up pairs for the walking tests; only 24 for LEMS/SCIM/WISCI/MAS. Source statuses must remain respected.
4. **Comparable definitions and units.** Harmonize LEMS, SCIM III (total vs mobility subscale), WISCI II and MAS coding before any multi-study analysis. The PhysioNet table reports grouped LEMS/SCIM/MAS; those bands are not the same as exact scores.
5. **Session-level treatment dose.** EXOSTIM provides 20 sessions but no precise frequency/dates in the supplied description; Guttmann provides 15-session blocks with incomplete calendar dates. Intensities, attendance, and dose variation are insufficient for detailed dose-response forecasting.
6. **Access to stronger longitudinal cohorts.** Apply through FITBIR/SCIMS/NSCISC for a suitable data product and through PhysioNet for its DUA-governed gait dataset. Require per-person repeat assessments, data dictionaries, and explicit legal approval.
7. **Ordinal forecasting.** WISCI II and MAS require ordinal methods and metrics; this change evaluates only a no-change ordinal baseline.
8. **External calibration and clinical governance.** Do not claim calibrated prediction intervals, clinical validity, or treatment recommendations until a larger prospective/external evaluation with valid follow-up, subgroup precision, and formal governance is complete.

## A2 readiness decision

- **Suitable for acquisition/normalization and limited exploratory internal evaluation:** EXOSTIM.
- **Potential auxiliary training/research source after harmonization, but not a stand-alone A2 dataset:** Institut Guttmann tSCS.
- **Not suitable for A2 gait forecasting:** HNPT upper-limb study; Dryad community psychometric sample.
- **Aggregate-only and excluded from patient-level work:** thoracic SCI figure workbook; any published means/SDs or plots.
- **Potential gait-method validation after approval, not outcome forecasting:** PhysioNet SCAI-SCI Gait.
- **No existing A2 model is replaced or declared clinically validated.**
