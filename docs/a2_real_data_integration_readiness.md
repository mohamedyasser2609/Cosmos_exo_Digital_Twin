# A2 Real-Clinical-Data Integration Readiness

**Assessment date:** 2026-12-31
**Scope:** acquired source files, normalized EXOSTIM sidecar, and the active read-only A2 SQLite snapshot. No forecast model, database, safety filter, or simulation path was modified.

## Recommendation

**No outcome is ready for generalizable or clinically validated model development.** EXOSTIM is suitable for limited exploratory forecasting research at its post-intervention-to-one-month horizon. Institut Guttmann supports a separate exploratory LEMS pre/post analysis around a 15-session block; it must not be pooled with EXOSTIM until cross-study identity and measure harmonization are resolved.

For the strongest EXOSTIM measures (LEMS, SCIM III, WISCI II, MAS), 24 of 27 participants have valid post-to-one-month pairs, but a patient-held-out test contains only 5 people. The walking tests have only 13 valid pairs and 3 test patients. These samples do not support stable performance estimates, calibration, subgroup analysis, or external validation. Confidence intervals are therefore not reported.

## Outcome-level readiness

| A2 outcome | Available genuine longitudinal data | Forecast evidence in this phase | Readiness |
|---|---|---|---|
| **LEMS** | EXOSTIM: 24 patients with post-to-one-month pairs. Guttmann: 44 pre/post condition pairs across 26 people, after 15-session blocks; 18 people completed both conditions. | EXOSTIM test n=5. Separate Guttmann test n=6 across 11 condition-pairs. | **Exploratory only.** Strongest coverage, but neither cohort supplies a sufficiently large independent test set; do not pool while identity overlap is unresolved. |
| **SCIM III** | EXOSTIM: 24 post-to-one-month pairs. Guttmann does not contain SCIM III. | Test n=5 at one month. | **Exploratory only; needs more independent longitudinal data.** |
| **WISCI II** | EXOSTIM: 24 post-to-one-month pairs. Guttmann does not contain WISCI II. | Test n=5; ordinal no-change baseline only. | **Exploratory ordinal analysis only.** Needs more patients and a separately validated ordinal model/metric plan. |
| **10MWT** | EXOSTIM: 13 post-to-one-month pairs; 10MWT time is source-measured, while speed is calculated. | Test n=3; both no-change and mean-change MAE/RMSE are reported in the evaluation file. | **Not enough for meaningful model development.** 41/81 expected stage cells are non-completions and 3/81 are carried-forward. |
| **6MWT** | EXOSTIM: 13 post-to-one-month pairs. Guttmann does not contain 6MWT. | Test n=3. | **Not enough for meaningful model development.** Needs more walk-capable participants with repeated measured distances. |
| **TUG** | EXOSTIM: 13 post-to-one-month pairs. Guttmann does not contain TUG. | Test n=3. | **Not enough for meaningful model development.** Needs more valid repeated timed tests. |
| **MAS** | EXOSTIM: 24 post-to-one-month pairs. Guttmann: six joint-level ratings at pre/post in 26 people; its `mas_overall` is a source-derived mean of ordinal joint scores. | EXOSTIM test n=5, ordinal no-change only. Guttmann test n=6, joint-category no-change baseline only. | **Exploratory ordinal analysis only.** Harmonize joints, scoring, and source-derived composites before multi-study use. |

No sample-size cutoff is invented here. A meaningful development and validation cohort should be sized prospectively for each outcome, horizon, and intended subgroup.

## Coverage and source inspection

The complete source/outcome table is [a2_real_data_coverage.csv](./a2_real_data_coverage.csv). In brief:

- `source_measured_observations` counts source-recorded clinical values; `source_derived_observations` keeps transparent calculated values separate (notably EXOSTIM 10MWT speed and Guttmann's `mas_overall`). For Guttmann MAS, the measured count is the six joint-level scores, not the derived mean.
- `missingness_pct` is calculated only where the source supplies expected measurement slots. For EXOSTIM, carried-forward and non-completion cells are unavailable as new observations, even when a numeric value is stored. For Guttmann, the denominator is the delivered condition/timepoint slots; a condition not received is structural absence, not missing measurement. HNPT's absent A2 outcomes and thoracic aggregate-only data are marked not collected/not patient-indexed rather than assigned a misleading 100% missingness.
- EXOSTIM is the only acquired cohort with normalized patient and assessment CSVs. Guttmann, HNPT, and the thoracic source remain in original source formats; this phase did not create harmonized patient-level outputs for them.
- **EXOSTIM:** 27 unique SCI participants; the normalized sidecar contains 567 patient/outcome/stage rows. It includes 423 observed eligible cells, 123 non-completion cells, and 21 carried-forward cells. The latter 144 cells are not new measured follow-ups.
- **Institut Guttmann:** 88 rows are 26 people repeated across condition/timepoint, not 88 participants. There are 44 complete condition-level pre/post pairs; 18 participants have both conditions, 4 tSCS-only, and 4 control-only. `start_month` is incomplete and does not provide exact assessment dates.
- **HNPT Rehab-Immersive:** six SCI participants at T0/T1, but the available measures are upper-limb, cognition, fatigue, and usability—not A2 locomotor outcomes.
- **Thoracic SCI rehabilitation:** the source description reports 15 people, but the workbook is figure/source-data material without a validated patient-ID-by-visit table. It contributes no patient-level observations; no records were reconstructed.

## Patient overlap and existing project records

The active database for this workspace is the read-only snapshot at `external_data/github_snapshot/data/exo_digital_twin.db` (the root `data/exo_digital_twin.db` is zero bytes, so the existing loader selects the snapshot).

- It contains **27 measured EXOSTIM profiles**, each with three stage records, and **15 records** from `synthetic_longitudinal_v1`.
- The 27 measured project identifiers match the 27 normalized EXOSTIM identifiers exactly, and both use source key `zenodo_10995944_exostim_sci_rct`. These are the **same cohort**, not an additional 27-person cohort. Do not count or train on the sidecar plus database mirror as independent observations.
- The project database has no Guttmann source rows. Exact string-ID intersections between its IDs and Guttmann's numeric subject codes are zero. EXOSTIM and Guttmann also have no exact identifier-string match, but their independently pseudonymized IDs do **not** prove that the underlying people are independent. There is no cross-study identity key or linkage. Keep studies separate; do not combine them in a training/test split or count their combined participant totals as unique.
- The synthetic 15-person source is explicitly `simulated` and was excluded from every real-data coverage count and evaluation.

### Existing EXOSTIM mirror quality

The project assessment view stores values for all 81 patient/stage rows and each of the seven outcome fields. Consequently, it also contains numeric values corresponding to the source's 123 non-completion and 21 carry-forward cells; those are not eligible new measurements. The default `A2Service` enables the EXOSTIM source-status overlay, and its source workbook has the same SHA-256 as the acquired workbook. The preparation logic excludes non-completions and carry-forwards and rejects mismatched observed values. Any direct database consumer must preserve this filtering; reading `provenance=measured` alone is not sufficient.

One of the 37 source-observed EXOSTIM 10MWT speed values in the database mirror differs from the normalized workbook-derived value by 0.072 m/s, beyond the overlay tolerance. It should be excluded as a source-mapping mismatch unless reconciled against the original assessment record. This report does not repair or overwrite the database.

## Leakage-safe use and integration conditions

1. Use only `source_status=observed` rows with valid values; retain `source_file`, `source_sha256`, and `source_cell`. Keep 10MWT speed labeled as calculated from measured seconds.
2. Keep EXOSTIM and Guttmann in separate analyses until an authorized identity-linkage process establishes overlap status and clinical harmonization is complete.
3. Assign all visits and all Guttmann conditions for a participant to the same split. For repeated-condition summaries, weight evaluation by participant rather than treating condition rows or joint ratings as independent patients.
4. Keep simulated project records outside real-data training and evaluation. Do not derive or impute patient observations from aggregate thoracic results.
5. Before any future model work, reconcile the flagged 10MWT database value and verify that every direct database consumer applies the source-status overlay.
6. Preserve the existing A2 model and simulation path. This assessment adds no predictions, treatment recommendations, or clinical-validity claim.

## Additional data needed

- Independent, larger cohorts with person-level repeated measurements at matched horizons (including 2, 4, 8, 12, and 24 weeks where available), actual assessment dates, source dictionaries, and explicit observation status.
- More valid 10MWT, 6MWT, and TUG follow-ups, with clear handling of non-completion and walking eligibility.
- Comparable SCIM III totals, WISCI II levels, and MAS joint-specific values/coding; do not merge Guttmann's averaged MAS composite with an incompatible score.
- A documented, privacy- and ethics-approved process to establish whether pseudonymous cohorts overlap. Until then, treat cross-study independence as unknown.
- External validation cohorts and sufficient outcome-specific sizes for prospectively justified precision, subgroup analysis, and calibration.
