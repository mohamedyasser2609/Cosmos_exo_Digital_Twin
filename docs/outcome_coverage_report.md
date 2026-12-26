# A2 Outcome Coverage and Evidence Findings

## Sources

- 119 source files indexed in `evidence_inventory.csv`.
- SCI evidence table: 144 rows, 144 unique DOI entries; SCI=118, mixed SCI/stroke=14, other=12.
- Research DB: 4456 metadata rows, 4438 DOI values, 612 full-text path references; full papers located locally: 0.
- Main DB `data/exo_digital_twin.db`: 0 bytes. Populated snapshot: `D:/cosmos/external_data/github_snapshot/data/exo_digital_twin.db`. No paper/supplementary files beyond `papers/README.md`.
- Four online sources were opened for manual primary/full-text review: EXOSTIM 2025, HANK 2023 and its correction, WISE 2022, and the three-center EAW mobility-skills trial. They are listed in `evidence_registry.json`.
- Discovery snippets do not provide verified table locations or sufficient parameters for priors.

## Numeric evidence

- 27 EXOSTIM arm/outcome/timepoint summaries are retained. They overlap the measured cohort, so they are descriptive only.
- The supplied arm-summary JSON omits TUG, but this audit calculates source-status-filtered TUG change summaries from the linked patient records. These remain cohort-derived and forecast-ineligible.
- Other supplied EXOSTIM aggregate outcomes: LEMS, 10MWT, 6MWT, WISCI-II, SCIM-III, MAS.
- WISE reports 10MWT group mean changes and a common SD used in a power calculation; no group n is transcribed because the reviewed passage does not provide it. It is not a complete patient forecast likelihood.
- HANK supplies one reviewed SCI WISCI-II arm contrast. Its uncertainty pertains to the between-arm mean contrast, not individual measurement noise or a patient prior.
- WISCI-II and MAS are ordinal; their means/SDs do not authorize a Gaussian patient model.

## MCID interpretation

- M2-2 thresholds remain 10MWT 0.10 m/s, 6MWT 45.8 m, and LEMS 4 points. They are interpretation thresholds, not patient observations.
- Improvement, no change, and ambiguous zero remain distinct classifications. 10MWT/6MWT zero values are not interpreted as completed tests without source-status evidence.

## Outcome coverage

| Outcome | Measured patients with eligible values | Simulated patients with eligible values | Forecasts supported |
|---|---:|---:|---:|
| lems | 27 | 15 | 0 |
| walk_10m_speed_ms | 18 | 15 | 0 |
| walk_6m_dist_m | 18 | 15 | 0 |
| tug_sec | 18 | 15 | 0 |
| wisci_ii | 27 | 15 | 0 |
| scim_iii | 27 | 15 | 0 |
| mas_score | 26 | 15 | 0 |

## Forecast blockers and limits

- No target has both an independently supported prior and observation-noise likelihood for individual prediction intervals. Forecast outputs are unavailable with explicit reason codes.
- Simulated 10MWT histories remain available as simulated input. 4–8 week output slots are null until a defensible observation-noise specification exists.
- Source-status filtering excludes non-completion, carried-forward, and ambiguous-zero observations where they are ineligible.
- No cross-patient forecasts or LOPO learning. No Gaussian model for ordinal WISCI-II or MAS.
- The literature discovery table and SQLite metadata list studies but do not replace source paper tables; 612 database full-text paths point to absent local files.

## Prototype numeric output coverage

These outputs are assumption-driven prototype values; they are not literature-supported or clinically calibrated.

| Input provenance | Output | Outcome | Available patient outputs | Numeric values per output |
|---|---|---|---:|---:|
| measured | day1_prior_band | lems | 27 | 3 |
| measured | 4_8_week_forecast | lems | 27 | 6 |
| measured | day1_prior_band | walk_10m_speed_ms | 27 | 3 |
| measured | 4_8_week_forecast | walk_10m_speed_ms | 27 | 6 |
| measured | day1_prior_band | walk_6m_dist_m | 27 | 3 |
| measured | 4_8_week_forecast | walk_6m_dist_m | 27 | 6 |
| measured | day1_prior_band | tug_sec | 27 | 3 |
| measured | 4_8_week_forecast | tug_sec | 27 | 6 |
| measured | day1_prior_band | scim_iii | 27 | 3 |
| measured | 4_8_week_forecast | scim_iii | 27 | 6 |
| measured | wisci_ii_ordinal | wisci_ii | 27 | 46 |
| measured | mas_ordinal | mas_score | 27 | 16 |
| simulated | day1_prior_band | lems | 15 | 3 |
| simulated | 4_8_week_forecast | lems | 15 | 6 |
| simulated | day1_prior_band | walk_10m_speed_ms | 15 | 3 |
| simulated | 4_8_week_forecast | walk_10m_speed_ms | 15 | 6 |
| simulated | day1_prior_band | walk_6m_dist_m | 15 | 3 |
| simulated | 4_8_week_forecast | walk_6m_dist_m | 15 | 6 |
| simulated | day1_prior_band | tug_sec | 15 | 3 |
| simulated | 4_8_week_forecast | tug_sec | 15 | 6 |
| simulated | day1_prior_band | scim_iii | 15 | 3 |
| simulated | 4_8_week_forecast | scim_iii | 15 | 6 |
| simulated | wisci_ii_ordinal | wisci_ii | 15 | 46 |
| simulated | mas_ordinal | mas_score | 15 | 16 |
