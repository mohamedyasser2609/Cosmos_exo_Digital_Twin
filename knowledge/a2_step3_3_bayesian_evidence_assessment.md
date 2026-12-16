# A2 Step 3.3 — Outcome-Specific Bayesian Evidence Assessment

## Decision

**No outcome is ready for a clinical Bayesian forecasting prototype.** The measured SCI records support descriptive, within-patient comparisons across ordered visit labels for several outcomes, but none has all of the following: a defensible, independent prior for the intended target and horizon; a separately evidenced observation-noise variance; a justified likelihood; and usable patient-level calendar times for a 4–8 week forecast.

The continuous-scale candidates for a future *research-only* prototype are LEMS, SCIM-III, 6MWT, and TUG. They remain blocked pending parameter and time-axis evidence. WISCI-II and MAS are ordinal outcomes and should not be put into a Gaussian Normal-Normal likelihood without a separate, justified model. 10MWT is additionally blocked by 43 zero values whose clinical meaning is unknown.

This is an evidence review, not a model, training run, prediction, or clinical validation.

## Scope, data classes, and method

The local evidence inventory was the SCI evidence table, the EXOSTIM arm summary, the assessment manual, the Step 3.2 measured-SCI analysis, and source records accessible by DOI/Crossref or Zenodo. The evidence table is a literature lead list, not source verification: it has 144 rows, including duplicate DOI entries; outcome tags overlap; and its effect-snippet field is usually a title-like description rather than a normalized estimate. It has no structured sample-size, variance, or observation-noise fields. A “full text available” flag was not treated as proof that a source was read.

The evidence table contains 76 distinct DOI entries tagged to one or more requested outcomes, including 35 distinct RCT-tagged DOI entries. The table’s year/title/outcome fields are useful for locating candidate sources, but unaccessed entries are **unverified** and were not used to derive parameters. Crossref records and abstracts were accessible for selected sources; that is metadata/abstract verification, not full-text extraction.

Data classes are kept separate:

| Class | Available information | Permitted role here |
|---|---|---|
| Measured individual observations | 27 measured SCI patients, 81 assessment records, with three ordered visit labels per patient. Dates are absent. | Descriptive within-patient analysis only; the same cohort is not independent prior evidence. |
| EXOSTIM arm-level aggregates | `n=14` tSCS and `n=13` sham; arm-level mean changes and SDs for six outcomes. No TUG estimate. | Describe the published/project summary; not individual priors, measurement noise, or independent validation. These aggregates come from the same 27-person cohort. |
| External published aggregates | RCT/review/guideline abstracts with varying population, intervention, follow-up, and outcome detail. | Candidate evidence only when independently verified and matched to a narrowly specified target. Abstract-only estimates are not silently completed with inferred statistics. |
| Simulated observations | A separate 15-profile simulated SCI cohort. | Excluded from clinical evidence, parameter calibration, and clinical conclusions. May be used for software testing only. |

Step 2 eligibility/applicability rules are retained. The Step 3.2 database analysis found 81 eligible measured observations for LEMS, SCIM-III, 6MWT, TUG, and WISCI-II; 68 for MAS (13 outside the documented grade set); and 38 positive 10MWT speed observations (43 recorded zeros preserved, excluded from ordinary speed comparisons because meaning is unknown). The numbers of patients with at least two eligible visits were respectively 27, 27, 27, 27, 27, 24, and 15.

## Outcome-by-outcome feasibility matrix

“Ordinal trend” below means descriptive change across the recorded visit order only; it does not mean elapsed time is known or that a forecast is supported. Every measured assessment timestamp is missing. Accordingly, none supports calendar-based 4–8 week forecasting from this dataset.

| Outcome | Measured availability and Step 2 eligibility | Visit-ordered analysis | Calendar horizon | Prior mean / variance evidence | Observation noise and likelihood | Decision |
|---|---|---|---|---|---|---|
| **LEMS** (0–50 points; higher is better) | 27 patients; 81 eligible observations; 27 patients with ≥2 eligible visits. | Descriptive ordered-visit changes are available. | **No**: no patient-level dates. | EXOSTIM arm changes and the 2025 trial abstract provide intervention-specific group effects. HANK full text reports change means/SDs (IG +4.45/5.37; CG +3.00/2.66), but these are not an individual trajectory prior. The EXOSTIM cohort overlaps the evaluation cohort; no independent, target-matched prior mean and variance established. | No separately established measurement-error/noise variance. Bounded integer score; a Gaussian likelihood requires evidence about residual distribution, ceiling/floor effects, and repeatability. | **Blocked**; research-only candidate after independent parameters and noise are sourced. |
| **SCIM-III** (0–100 points; higher is better) | 27; 81 eligible; 27 with ≥2 visits. | Descriptive ordered-visit changes are available. | **No**. | EXOSTIM arm-level changes are available but overlap the evaluation cohort. HANK full text reports changes of +2.18 (SD 3.37) IG and +2.4 (SD 2.7) CG; these are aggregate trial changes, not an individual trajectory prior. No independent, horizon-matched prior mean/variance established. | No outcome-specific observation-noise variance. Bounded, integer-valued total score; Gaussian adequacy and score ceiling/floor behavior are not established. | **Blocked**; research-only candidate after parameter/noise evidence. |
| **6MWT** (meters; higher is better) | 27; 81 eligible; 27 with ≥2 visits. | Descriptive ordered-visit changes are available. | **No**. | EXOSTIM arm-level means/SDs are change-score summaries and not independent. HANK full text reports +68.79 (SD 67.55) m IG and +48.10 (SD 48.58) m CG; these are not independent-patient noise estimates or individual trajectory priors. No general trajectory prior is established. | No separate test-retest/measurement-noise variance established. Nonnegative distance and possible skew/heteroscedasticity make a Normal likelihood an assumption, not a sourced fact. | **Blocked**; research-only candidate after independent parameters, noise, and likelihood checks. |
| **TUG** (seconds; lower is better) | 27; 81 eligible; 27 with ≥2 visits. | Descriptive ordered-visit changes are available. | **No**. | EXOSTIM arm summary has no TUG parameter. HANK full text reports changes of -13.23 (SD 7.71) s IG and -6.9 (SD 7.22) s CG; these do not supply test-retest noise or an individual trajectory prior. No independent prior mean/variance established. | No noise variance established. TUG is strictly positive and may be skewed; a Normal likelihood is not justified by the accessible evidence. A systematic review is a source lead, not a numeric noise estimate here. | **Blocked**; research-only candidate after independent parameters and measurement-error evidence. |
| **WISCI-II** (0–20 ordinal levels; higher is better) | 27; 81 eligible; 27 with ≥2 visits. | Ordered categorical/ordinal direction counts are available. Numeric differences are descriptive only; equal score steps are not established as equal clinical intervals. | **No**. | HANK full text and its correction report arm change summaries (IG 3.54, SD 2.65, n=11; CG 0.70, SD 1.49, n=10), yielding a separate research-only aggregate contrast of +2.84 points. It is not a generic patient prior; no AIS-specific estimate or A2 plan mapping exists. EXOSTIM evidence remains separate. | No measurement-noise estimate. A Gaussian Normal-Normal likelihood on ordinal levels is not supported; ceiling/floor and transition probabilities need separate evidence. | **Blocked** for the specified Gaussian model; the aggregate contrast is recorded separately, not activated as an A2 prior. |
| **MAS** (documented ordinal grades; lower is better) | 27 recorded patients; 68 eligible observations; 24 with ≥2 eligible visits; 13 recorded values are outside the documented grade set and remain excluded. | Eligible ordinal grade movements can be described across visit labels. | **No**. | EXOSTIM arm change summaries overlap the local cohort. A small chronic incomplete SCI RCT abstract reports no change in spasticity but provides no numeric MAS change distribution in the abstract. No prior mean/variance established. | No observation-noise variance. Ordinal grades are not Gaussian measurements; a discrete ordinal likelihood and repeatability evidence would be required. | **Blocked** for Normal-Normal; retain the Step 2 exclusions. |
| **10MWT** (project value in m/s; positive values higher is better) | 27 recorded patients; 38 positive eligible values; 15 with ≥2 positive eligible visits. The 43 zeros are preserved, have unknown interpretation, and are not ordinary Gaussian speed observations. | Positive values support limited descriptive ordered-visit comparisons only. Do not infer the meaning of zero or include it as a numeric speed. | **No**. | EXOSTIM arm summaries show speed changes but overlap the measured cohort and do not preserve Step 2 zero eligibility. HANK full text reports speed changes (+0.19, SD 0.16 m/s IG; +0.12, SD 0.17 m/s CG); these do not resolve the project’s zero semantics or establish patient-level forecast parameters. The 2025 trial abstract’s seconds wording is not converted to m/s. | No measurement-noise variance. Positive-only values do not resolve the zero-status process; an ordinary Normal likelihood over all records is specifically unsupported. | **Blocked** pending source/clinician clarification of zeros, measure/unit reconciliation, and independent noise/parameter evidence. |

### Interpretation of MCID, MDC, variability, and treatment effects

The assessment manual documents selected MCID/MDC values and measure definitions. These are clinically meaningful-change or detectable-change thresholds; they are **not** expected treatment effects, prior means, prior variances, or observation-noise variances.

An SD of change across participants describes dispersion in the observed changes under that study’s population/intervention/period. It is not automatically within-patient measurement error. Measurement noise would require test-retest or repeated-measurement evidence under the relevant protocol, including conditions such as assessor, assistive device, test protocol, and timing. None of the reviewed project aggregates supplies that noise parameter.

## Source-level extraction

The following source details are available from the source records/abstracts accessed for this review. “Not reported in accessible abstract” means no statistic was inferred. Abstract-level extraction is not equivalent to full-text appraisal.

| Source | Population, sample and timing | Outcome information available | What it can and cannot inform |
|---|---|---|---|
| Comino-Suárez et al., *Journal of NeuroEngineering and Rehabilitation* (2025), [DOI 10.1186/s12984-025-01545-8](https://doi.org/10.1186/s12984-025-01545-8); related public dataset [Zenodo 10995944](https://zenodo.org/records/10995944) | Abstract: 27 subacute iSCI participants randomized to tSCS/sham; 40 Lokomat sessions overall, including 20 active/sham sessions. LEMS, 10MWT, TUG, 6MWT, SCIM-III and WISCI-II. Methods text says a 3-week follow-up, while results text says 1-month follow-up; the Zenodo description also says 1 month. | Abstract reports between-group effects at follow-up for LEMS 3.4 points, 10MWT 37.5 s, TUG 47.7 s, WISCI-II 3.4 points, with p-values; no confidence intervals, standard errors, or noise estimates in the accessible abstract. The 10MWT seconds wording does not match the project’s processed speed in m/s. | Relevant intervention-specific evidence for the same/similar EXOSTIM study. The 27-person sample, intervention and outcome set strongly suggest overlap with the recovered records, but exact row-to-publication linkage was not independently confirmed. Do not count the publication and Zenodo dataset as independent cohorts; do not use its aggregate effects both to construct priors and evaluate these 27 patients. Reconcile timepoint and 10MWT measure from full protocol/source before use. |
| EXOSTIM project arm summary, [JSON](../external_data/github_snapshot/data/processed/sci_active/sci_exostim_priors_by_arm.json) | Same measured cohort, arm counts 14 tSCS / 13 sham; post and follow-up labels. No patient-level dates. | Arm-level mean change (SD of change): LEMS tSCS +4.143 (3.207) post, +7.143 (4.074) follow-up; sham +2.615 (3.380), +3.769 (3.678). 6MWT: +39.336 (39.861), +69.015 (61.011); sham +43.065 (72.150), +56.262 (86.668). 10MWT speed: +0.156 (0.155), +0.267 (0.259); sham +0.120 (0.189), +0.185 (0.263). WISCI-II: +2.929 (3.562), +5.357 (4.601); sham +1.385 (2.501), +1.923 (2.532). SCIM-III: +9.214 (9.234), +12.357 (8.758); sham +9.000 (10.901), +10.154 (13.171). MAS: -0.179 (0.696), -0.071 (0.584); sham -0.115 (0.506), -0.269 (0.753). TUG is absent. | Published/project arm aggregates, not individual observations. SDs are between-participant change-score spread, not measurement noise or prior variance for a patient parameter. Same-cohort leakage prevents using these values as prior calibration for evaluation on the 27 patients. The 10MWT summary cannot override Step 2’s zero-status gate. |
| Edwards et al., WISE RCT (2022), [DOI 10.1038/s41393-022-00751-8](https://doi.org/10.1038/s41393-022-00751-8) | Chronic iSCI (>1 year, AIS C/D, residual stepping ability); 12 weeks / 36 sessions; 25 completed assigned assessments (9 Ekso, 10 active-control, 6 passive-control). | Primary 10MWT gait-speed change was not statistically significant; secondary TUG, 6MWT and WISCI-II improvements were not significant. Accessible abstract does not provide usable mean changes or their uncertainty. | Independently sourced intervention evidence, but chronic ambulatory participants and 12-week regimen do not directly match subacute EXOSTIM. No numeric prior/noise parameter can be extracted from the abstract. |
| Xiang et al., SCI pilot RCT (2021), [DOI 10.1186/s12984-021-00880-w](https://doi.org/10.1186/s12984-021-00880-w) | 18 SCI participants, randomized 9/9; 16 sessions over four weeks. | Abstract reports a median 6MWT of 17.3 m while wearing the exoskeleton and no LEMS difference. It does not report a usable 6MWT change distribution or LEMS change/noise estimates. | Independent but small intervention study; the reported 17.3 m is not an inferred change or model parameter. |
| Gil-Agudo et al., HANK exoskeleton RCT (2023), [DOI 10.1186/s12984-023-01158-z](https://doi.org/10.1186/s12984-023-01158-z) | 23 randomized; 12 assigned to HANK and 11 to conventional gait training. Two dropped out; 21 analyzed (11 intervention, 10 control). AIS C/D combined, <1 year since injury, C2–L4. Fifteen 30-minute walking sessions over five weeks; each HANK visit lasted about one hour including setup/rest. | Corrected full text reports WISCI-II change 3.54 (SD 2.65) in the intervention arm and 0.70 (SD 1.49) in control. The derived unadjusted change contrast is +2.84 points, approximate SE 0.928, Welch df 16.013, approximate 95% CI +0.874 to +4.806. The correction updates baseline/post WISCI-II table values, not the change summaries. | Stored as a separate research-only aggregate treatment-contrast record at [`knowledge/research_evidence/hank_wisci_ii_treatment_contrast.json`](./research_evidence/hank_wisci_ii_treatment_contrast.json). Not an individual trajectory prior, observation-noise estimate, active A2 prior, evaluation datum, or plan-ranking input. No AIS-specific effect or A2 plan mapping is available. WISCI-II is ordinal, so this mean contrast does not validate a Gaussian forecast model. |
| Shackleton et al., chronic SCI pilot RCT (2023), [DOI 10.3389/fresc.2023.1003360](https://doi.org/10.3389/fresc.2023.1003360) | 16 chronic motor-incomplete tetraplegia participants; activity-based or robotic locomotor training, 60 minutes three times weekly for 24 weeks. | MAS included; abstract says neither intervention altered spasticity. No numeric MAS change distribution, variance, or repeatability estimate is supplied in the accessible abstract. | Supports that a small study examined MAS under these interventions; does not supply usable prior/noise parameters. Population and intervention differ from this cohort. |
| Christopher et al., TUG reliability/validity systematic review (2019), [DOI 10.1080/09638288.2019.1682066](https://doi.org/10.1080/09638288.2019.1682066) | Review spans populations with and without disabilities, including SCI. | Crossref metadata verified; the accessible record did not provide SCI-specific repeatability/noise values for extraction here. | Candidate source for a focused full-text reliability review; not a current numeric TUG-noise estimate. |
| Hornby et al. locomotor clinical practice guideline (2020), [DOI 10.1097/npt.0000000000000303](https://doi.org/10.1097/npt.0000000000000303); Moore et al. outcome-measure guideline (2018), [DOI 10.1097/npt.0000000000000229](https://doi.org/10.1097/npt.0000000000000229) | Guidelines/reviews; not a single patient cohort. Hornby et al. review ambulatory chronic stroke, incomplete SCI, and TBI evidence. | Supports measure/intervention context and outcome selection, not the parameters for the proposed individual Normal-Normal likelihood. | Do not convert guideline recommendations or MCID/MDC thresholds into forecast priors or measurement noise. |

The evidence-table entries for other tagged RCTs and reviews remain **unverified at source level** unless listed above. In particular, a table row’s title, DOI, outcome tag, or `fulltext_available=yes` is not evidence that the underlying study supplies an extractable estimate. Before using any additional entry, verify the DOI/source, SCI population/stage, intervention, score definition/units, exact assessment time, sample size, estimate and uncertainty, and whether it is an individual cohort or a review of overlapping cohorts.

### M2-1 HANK evidence-record status

The HANK source and its correction were inspected at full-text level. The aggregate contrast record stores the reported arm means, SDs, analyzed sample sizes, five-week protocol, combined AIS C/D population, DOI provenance, and an approximate Welch standard error, degrees of freedom, and 95% confidence interval. It is explicitly excluded from active A2 priors, forecasts, calibration/evaluation, and plan ranking; it is also kept separate from EXOSTIM.

**M2-1 evidence-record component: complete. The exact keyed prior builder remains blocked.** This evidence does not supply an AIS-C-only or AIS-D-only WISCI-II estimate, does not map to an established A2 `plan_id`, and does not provide an ordinal patient-forecast model or observation-noise estimate. Therefore no `(sci, ais_grade, outcome, plan_id)` prior is created from this record.

### Remaining RCT-tagged source leads

These are the other RCT-tagged DOI entries found by outcome-tag search in the local evidence table. They are listed to make the source-review boundary explicit; **each is unverified at source level in this assessment**, and no population, timing, result, parameter, or null effect is inferred from its title or tag.

| DOI | Evidence-table outcome tags |
|---|---|
| [10.2340/jrm.v55.4375](https://doi.org/10.2340/jrm.v55.4375) | LEMS |
| [10.1038/s41598-022-23556-4](https://doi.org/10.1038/s41598-022-23556-4) | 10MWT, 6MWT, TUG |
| [10.1089/neu.2023.0667](https://doi.org/10.1089/neu.2023.0667) | SCIM-III |
| [10.1371/journal.pone.0267013](https://doi.org/10.1371/journal.pone.0267013) | SCIM-III, WISCI-II; protocol |
| [10.1016/j.apmr.2025.04.015](https://doi.org/10.1016/j.apmr.2025.04.015) | 10MWT, SCIM-III, WISCI-II |
| [10.1007/s10548-024-01072-0](https://doi.org/10.1007/s10548-024-01072-0) | LEMS, SCIM-III, WISCI-II |
| [10.1186/s12938-026-01532-7](https://doi.org/10.1186/s12938-026-01532-7) | 10MWT, 6MWT, LEMS, SCIM-III, TUG, WISCI-II |
| [10.1016/j.clinph.2025.03.027](https://doi.org/10.1016/j.clinph.2025.03.027) | WISCI-II |
| [10.2340/jrm.v57.42353](https://doi.org/10.2340/jrm.v57.42353) | MAS, SCIM-III |
| [10.1371/journal.pone.0318039](https://doi.org/10.1371/journal.pone.0318039) | 10MWT, 6MWT, TUG |
| [10.1109/tnsre.2022.3215652](https://doi.org/10.1109/tnsre.2022.3215652) | 6MWT |
| [10.1177/15459683251352556](https://doi.org/10.1177/15459683251352556) | SCIM-III |
| [10.1002/ana.78144](https://doi.org/10.1002/ana.78144) | 10MWT, 6MWT, LEMS, SCIM-III, WISCI-II |
| [10.23736/s1973-9087.26.09085-4](https://doi.org/10.23736/s1973-9087.26.09085-4) | 10MWT |
| [10.1177/15459683251399158](https://doi.org/10.1177/15459683251399158) | 6MWT |
| [10.1002/cns.70932](https://doi.org/10.1002/cns.70932) | LEMS, SCIM-III, WISCI-II |
| [10.1186/s12984-026-01977-w](https://doi.org/10.1186/s12984-026-01977-w) | 10MWT, 6MWT, LEMS, TUG, WISCI-II |
| [10.1186/s12916-026-04697-z](https://doi.org/10.1186/s12916-026-04697-z) | 10MWT, TUG, WISCI-II |
| [10.3390/biomedicines14061214](https://doi.org/10.3390/biomedicines14061214) | 10MWT, LEMS, SCIM-III, TUG, WISCI-II |
| [10.1080/09638288.2025.2599840](https://doi.org/10.1080/09638288.2025.2599840) | WISCI-II |
| [10.1038/s41393-026-01274-2](https://doi.org/10.1038/s41393-026-01274-2) | MAS, SCIM-III |
| [10.1136/bmjopen-2026-116779](https://doi.org/10.1136/bmjopen-2026-116779) | 10MWT, 6MWT, WISCI-II; protocol |
| [10.1038/s41598-026-79998-7](https://doi.org/10.1038/s41598-026-79998-7) | 10MWT, 6MWT, SCIM-III, TUG, WISCI-II |
| [10.2340/jrm.v57.43423](https://doi.org/10.2340/jrm.v57.43423) | 6MWT |
| [10.1186/s12883-019-1361-z](https://doi.org/10.1186/s12883-019-1361-z) | SCIM-III, WISCI-II |
| [10.1186/s13063-024-08412-2](https://doi.org/10.1186/s13063-024-08412-2) | 10MWT, 6MWT; protocol |
| [10.2196/93234](https://doi.org/10.2196/93234) | 10MWT, SCIM-III; protocol |
| [10.3389/fnins.2026.1773917](https://doi.org/10.3389/fnins.2026.1773917) | 10MWT, LEMS, MAS, SCIM-III; protocol |
| [10.46292/sci25-00057](https://doi.org/10.46292/sci25-00057) | WISCI-II |
| [10.1186/s13063-026-10040-x](https://doi.org/10.1186/s13063-026-10040-x) | 10MWT, LEMS, SCIM-III, WISCI-II; protocol |

## Bayesian formulation and assumptions to resolve

A conjugate Normal-Normal update is possible only after defining the estimand and obtaining defensible variances. For one outcome and a fixed, specified interval, let the parameter of interest be a patient’s expected change \(\theta\). Under a prior \(\theta \sim N(\mu_0,\tau_0^2)\) and observations \(x_i \mid \theta \sim N(\theta,\sigma^2)\), with **known** observation variance \(\sigma^2\):

\[
\tau_n^2 = \left(\tau_0^{-2} + n\sigma^{-2}\right)^{-1},
\qquad
\mu_n = \tau_n^2\left(\mu_0\tau_0^{-2} + \sum_i x_i\sigma^{-2}\right).
\]

An 80% posterior credible interval for the parameter is \(\mu_n \pm z_{0.90}\tau_n\). For a future observation, the predictive variance is \(\tau_n^2+\sigma^2\), so its 80% prediction interval is wider: \(\mu_n \pm z_{0.90}\sqrt{\tau_n^2+\sigma^2}\), under the stated model. The first interval describes uncertainty about the latent mean/change parameter; the second includes future observation noise. Neither is an empirical claim of 80% coverage.

This formula does not itself solve the clinical modeling problem. It assumes a fixed observation interval, exchangeable observations for the same parameter, a known and relevant noise variance, and a suitable Normal likelihood. A calendar forecast further needs actual dates and a time-scaled trajectory model; one cannot substitute Pre/Post/Follow-Up labels for weeks. A separate prior for each outcome and explicitly defined population, injury stage, treatment context, test protocol, and horizon would be required.

Bounded sums (LEMS, SCIM-III), nonnegative distance/time values (6MWT, TUG), ordinal WISCI-II/MAS, and the 10MWT zero-status process do not share one validated Gaussian likelihood. A normal distribution can assign probability outside bounded scales and may mishandle skew, ceiling/floor effects, or ordinal categories. These are model adequacy questions, not issues that can be fixed by choosing an arbitrary variance.

## Leakage-safe validation proposal

1. Prespecify one outcome, estimand, time horizon, clinical population, and analysis of censoring/sentinels before looking at holdout results.
2. Keep all records for a patient together. For leave-one-patient-out evaluation, hold out every record for one patient from any cohort-level prior calibration, noise estimation, transformations, and tuning. The held-out patient’s earlier observations may be used only as they would be available at the prediction cutoff; later held-out outcomes remain unseen until evaluation.
3. Use only independently sourced, non-overlapping cohorts for external prior/noise calibration. Do not use the EXOSTIM arm JSON or any EXOSTIM participant’s later values to build priors for evaluation on that cohort. Never include simulated records in clinical training or reported validation.
4. Compare with a no-change baseline at the **same observed horizon** and on the same held-out patients. For ordered-visit evaluation, label the target as “next recorded visit,” not as a number of weeks. Calendar-horizon evaluation must wait for actual dates.
5. Report point error and the proportion of held-out observations inside the prespecified 80% predictive intervals, with uncertainty around the coverage estimate and per-patient accounting. With only 27 patients (24 MAS-eligible and 15 with ≥2 positive 10MWT visits), coverage estimates will be imprecise; repeated visits are not independent patients. A small sample cannot establish reliable 80% calibration.

The current three ordered assessments per patient could support a carefully labeled, exploratory **visit-ordered** holdout exercise once valid priors/noise and likelihoods exist. Missing dates make calendar-based 4–8 week validation impossible. No meaningful empirical predictive-interval coverage can be claimed from this assessment alone.

## Exact blockers and minimum prerequisites

Before any forecast is emitted, all of the following are needed:

- Verified source-level outcome definitions, units, direction, protocol, condition applicability, and provenance for each record.
- Patient-specific actual assessment timestamps for any calendar forecast; no date or elapsed week may be inferred from visit labels.
- Source/clinician clarification of the 10MWT zero values and reconciliation of the published “seconds” statistic with the processed m/s measure.
- An independent, target- and horizon-matched prior mean **and prior variance**, with population/stage/intervention and source cohort clearly described.
- A separately justified observation-noise variance (not an MCID, MDC, or between-patient SD of change), plus evidence that the likelihood is adequate for that outcome and protocol.
- A prespecified patient-level validation protocol, no-change baseline, uncertainty reporting, and sufficient independent patients to assess calibration with meaningful precision.
- For WISCI-II and MAS, a justified ordinal model instead of the proposed Gaussian likelihood, or an explicitly approved reason to change target/model scope.
- For 10MWT, a status-aware approach that does not convert an unknown zero into an ordinary speed measurement and excludes unresolved zeros from Gaussian observations.

If any prerequisite is missing or a patient/target fails Step 2’s eligibility, the safe behavior is **no forecast for that target** with the reason surfaced. `calendar_input_ready` only indicates that timestamp inputs are present; it is not evidence of statistical sufficiency, validated prediction, or clinical utility.

## Limitations

- Several other source records were accessible only as Crossref metadata/abstracts. No unavailable statistic was reconstructed from a p-value, narrative conclusion, title, arm summary, or range.
- The project’s evidence table has incomplete and potentially duplicated metadata and cannot establish that all cited full texts were inspected. Remaining entries are marked unverified rather than treated as negative evidence.
- The accessible EXOSTIM article abstract has an internal follow-up wording discrepancy; the public dataset description and paper do not independently establish the exact timestamp of each database visit.
- Same-cohort arm aggregates are not external evidence. The 27-person dataset is too small to both calibrate priors and independently evaluate them without strict patient-level holdout; it does not provide actual assessment dates.
- No source supports a claim of clinical validation, 80% coverage, or treatment benefit for an individual.

The isolated HANK evidence record and its calculation tests do not alter any forecasting model, prediction, model training, plan ranking, clinical data, SQLite database, schema, Step 1, Step 2, Step 3.2, AI4, or RAG behavior.
