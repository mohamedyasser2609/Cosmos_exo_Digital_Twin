# A2 Step 3.2 — Real SCI Visit-Ordered Outcome Analysis

## Scope and method

This is a descriptive analysis only. It does not fit a model, estimate future outcomes, impute values, rank plans, or make treatment recommendations.

The recovered SQLite database was opened read-only. Cohort enumeration selected SCI profiles with `measured` provenance; each patient was then loaded independently with the [A2 Step 1 loader](../src/ai/a2_data.py) and prepared with the existing [A2 Step 2 rules](../src/ai/a2_preparation.py). Only assessment records whose own provenance is measured and whose target-specific Step 2 status is clinically eligible contribute to outcome changes. The analysis returns aggregate summaries only; it does not return patient IDs or row-level results.

The database contains 27 measured SCI patients and 81 measured SCI assessment rows. The separate 15 simulated SCI profiles and their 45 assessment rows were excluded. No non-measured assessment rows were found inside the measured profiles.

`baseline`, `interim`, and `followup` are treated as ordered visit labels (Pre, Post, and Follow-Up in the project documentation). No elapsed days or weeks are derived from those labels. The Step 2 ordinal readiness flag is used only as an ordering/data-sufficiency gate; it is not evidence that a forecast is statistically or clinically sufficient.

Outcome direction and units follow the [clinical assessment manual](./clinical_assessments_manual.json). “Improved” and “deteriorated” mean directionally favorable or unfavorable movement on the documented scale, not clinically meaningful change. “Unchanged” means exact stored-value equality. No MCID/MDC cutoff is applied. For the ordinal WISCI-II and MAS, only direction counts are reported; numeric deltas are not calculated.

## Outcome availability and exclusions

All 27 measured patients had a recorded value for each of the seven requested outcomes at all three visits (81 recorded values per outcome). Eligibility and readiness below are target-specific and follow Step 2.

| Outcome | Direction | Patients with recorded values | Recorded / missing | Eligible | Excluded recorded values | Patients with ≥2 eligible visits | Ordinal-ready patients |
|---|---|---:|---:|---:|---|---:|---:|
| 6MWT | Higher is better | 27 | 81 / 0 | 81 | 0 | 27 | 27 |
| TUG | Lower is better | 27 | 81 / 0 | 81 | 0 | 27 | 27 |
| LEMS | Higher is better | 27 | 81 / 0 | 81 | 0 | 27 | 27 |
| SCIM-III | Higher is better | 27 | 81 / 0 | 81 | 0 | 27 | 27 |
| WISCI-II | Higher is better; ordinal | 27 | 81 / 0 | 81 | 0 | 27 | 27 |
| MAS | Lower is better; ordinal | 27 | 81 / 0 | 68 | 13 outside the documented grade set | 24 | 24 |
| 10MWT | Higher is better for positive speeds | 27 | 81 / 0 | 38 | 43 zero values; interpretation unknown and source/clinician confirmation required | 15 | 15 |

The 43 zero 10MWT values are preserved but excluded from ordinary speed-change comparisons. They are **not** interpreted as inability to walk, nor as improvement or deterioration. The 13 MAS exclusions are values outside the documented scale and are not reinterpreted.

The reported `≥2 eligible visits` counts are based on distinct ordered visit stages. The `ordinal-ready` counts also require Step 2’s patient- and target-level ordinal readiness. They do not indicate calendar readiness.

## Within-patient changes by ordered visits

Each pair is calculated within a single measured patient before aggregation. `I/D/N` denotes improved / deteriorated / exact no-change counts. The median and range, where shown, are raw-scale changes (later visit minus earlier visit) and are not clinical thresholds. `Pre→Follow-Up` is included as a non-adjacent comparison; it is not substituted for either adjacent visit transition.

| Outcome | Pre→Post | Post→Follow-Up | Pre→Follow-Up |
|---|---|---|---|
| 6MWT (m) | n=27; I/D/N 15/0/12; median Δ +19.81 [0, 223] | n=27; 15/1/11; +2.00 [-15.5, 101] | n=27; 18/0/9; +47.00 [0, 251] |
| TUG (s) | n=27; 15/0/12; median Δ -14.00 [-115.4, 0] | n=27; 15/1/11; -1.90 [-106.7, 2.37] | n=27; 18/0/9; -21.51 [-125.4, 0] |
| LEMS (points) | n=27; 20/2/5; median Δ +4 [-2, 10] | n=27; 18/1/8; +1 [-3, 7] | n=27; 23/2/2; +5 [-2, 13] |
| SCIM-III (points) | n=27; 24/2/1; median Δ +6 [-2, 38] | n=27; 12/4/11; 0 [-7, 13] | n=27; 25/2/0; +8 [-5, 38] |
| WISCI-II (ordinal levels) | n=27; 12/0/15 | n=27; 8/1/18 | n=27; 18/0/9 |
| MAS (ordinal grades) | n=20; 4/2/14 | n=21; 2/3/16 | n=19; 5/3/11 |
| 10MWT (m/s; positive values only) | n=5; 5/0/0; median Δ +0.378 [0.064, 0.599] | n=15; 10/2/3; +0.059 [-0.036, 0.536] | n=5; 5/0/0; +0.599 [0.092, 0.994] |

The exact unchanged counts also identify repeated eligible outcome values between the compared visits. The analysis does not deduplicate them. A repeated value is not proof of a duplicate record, and a direction count does not account for measurement error or establish clinical significance.

### Post versus Follow-Up vector repetition

There were 27 measured Post/Follow-Up pairs with all seven selected outcome fields recorded. Three pairs had **exactly identical raw values across all seven fields**. This is a data-quality signal only: this check compares stored values for repetition and is separate from the clinically eligible transition analysis. In particular, raw zero 10MWT values and out-of-scale MAS values can participate in this equality check, but they remain excluded from clinical change comparisons. The repetition does not establish fabrication or error; the source records should be reviewed before any correction.

Across the 81 measured assessments, Step 2 flagged 81 missing assessment timestamps, zero assessment-order conflicts, and zero duplicate or invalid assessment IDs/visit numbers. No dates were added. Exact repeated measurements under different IDs cannot necessarily be detected as duplicates.

## Evidence review and model implications

| Source | What it provides | Limits for future forecasting |
|---|---|---|
| [SCI evidence table](../external_data/github_snapshot/data/processed/sci_active/sci_evidence_table.csv) | 144 source-linked rows: 118 tagged SCI, 14 stroke-and-SCI, and 12 other neurological records. Outcome tags occur in 30 rows for 6MWT, 21 for TUG, 27 for LEMS, 28 for SCIM-III, 33 for WISCI-II, 12 for MAS, and 33 for 10MWT (overlap is expected). `condition` and `recovery_stage` are populated throughout; `reported_effect_snippet` is populated throughout. | These are text summaries, not normalized effect estimates. `outcomes_measured` is populated for 96/144 rows and `dosage_mentions` for 55/144. The table has no structured sample-size, exact follow-up duration, variance, or observation-noise fields. Numeric text in a snippet is not enough to establish a usable prior or noise parameter without source-level extraction and verification. |
| [EXOSTIM arm summary](../external_data/github_snapshot/data/processed/sci_active/sci_exostim_priors_by_arm.json) and [dataset access guide](../external_data/github_snapshot/data/raw/DATASET_ACCESS_GUIDE.md) | The project identifies an incomplete-SCI EXOSTIM RCT with 27 measured participants. The arm summary provides per-arm sample sizes (n=14 and n=13), mean changes, and SDs of change for LEMS, 10MWT speed, 6MWT, WISCI-II, SCIM-III, and MAS at Post and Follow-Up. It provides no TUG estimate. | `Post` and `Follow-Up` are labels; the recovered assessment dates and summary do not supply calendar intervals in weeks. The arm-level SD is variability of participant change scores, not within-patient observation noise or a known Normal-Normal likelihood variance. The group mean change is an arm-level treatment-effect summary, not an individual prior. These same 27 participants are the analysis cohort, so using these summaries to construct priors and then evaluating on these patients risks leakage. The 10MWT summary also does not preserve the record-level zero interpretation gate. |
| [Clinical assessment manual](./clinical_assessments_manual.json) | Documents target applicability, units, scale direction, and selected MCID/MDC references. For example, it gives SCI-specific references for 10MWT, 6MWT, TUG, LEMS, SCIM-III, WISCI-II, and MAS. | MCID is a meaningful-change threshold; MDC is a detectable-change threshold. Neither is an expected treatment effect, a prior variance, nor an observation-noise variance. No measurement-error distribution is supplied. |

The project files therefore contain some external and arm-level outcome effect summaries, but do **not** establish defensible outcome-specific Normal-Normal prior parameters and observation-noise variances. Do not treat the arm-level summaries as patient-level priors or as independent validation evidence. A future validation should hold out whole patients, construct all priors without the held-out patient's information, compare against a no-change baseline, and assess predictive-interval coverage at the patient level. This analysis does not perform that validation.

## Calendar readiness and remaining blockers

- All 81 measured assessment rows lack usable assessment timestamps. Visit labels support only ordered-visit descriptions. Calendar-based 4–8 week forecasting is not supported by these records.
- `calendar_input_ready` in Step 2 only tests whether enough usable timestamps are recorded; it does not establish forecast sufficiency or predictive validity.
- No reliable, outcome-specific observation-noise variances or non-leaking Normal-Normal prior parameters have been established.
- Small cohort size, three assessment stages per patient, repeated values, target-specific exclusions, and absent dates limit validation and uncertainty assessment.
- MAS and WISCI-II are ordinal; a Gaussian model on their raw score differences would need separate justification.
- Zero 10MWT values require source/clinician clarification before they can be assigned a clinical meaning.
- Patient-level holdout evaluation, a no-change baseline, and predictive-interval coverage evaluation remain outstanding.

No Bayesian forecasting, prediction, imputation, model training, plan ranking, database write, schema change, or change to Step 1, Step 2, AI4, or RAG was made in this stage.
