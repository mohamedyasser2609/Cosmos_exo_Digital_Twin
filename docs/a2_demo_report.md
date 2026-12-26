# A2 Executable Demonstration Report (Measured SCI Only)

## Scope & Provenance

- Database: `external_data/github_snapshot/data/exo_digital_twin.db` (read-only)
- Measured SCI patients analyzed: `27` (81 assessment rows; `15` simulated patients excluded)
- Measured rows missing timestamps: `81`
- Numeric cohort aggregate records retained for reference: `13` (forecast-eligible models: `0`; keyed slots: `70`)
- Clinical validity claimed: `False`

## 1. Source-Status-Filtered Outcome Coverage

> The workbook status overlay excludes source-marked non-completion and carried-forward cells before counting eligible measured observations.

| Outcome | Eligible observations | Excluded recorded | Ordinal-ready patients |
|---|---:|---:|---:|
| 6MWT (`walk_6m_dist_m`) | 39 | 42 | 15 |
| TUG (`tug_sec`) | 81 | 0 | 27 |
| LEMS (`lems`) | 81 | 0 | 27 |
| SCIM-III (`scim_iii`) | 81 | 0 | 27 |
| WISCI-II (`wisci_ii`) | 81 | 0 | 27 |
| MAS (`mas_score`) | 68 | 13 | 24 |
| 10MWT (`walk_10m_speed_ms`) | 38 | 43 | 15 |

## 2. Patient Progress & Next-Visit Forecasts (80% Prediction Intervals)

- No evidence-gated measured forecast is supported because an independent prior and observation-noise model are not configured.
- Assumption-driven numeric outputs are separate prototype projections, not clinical evidence or calibrated research forecasts.
- Individual measured forecast examples are omitted from this publishing report.

### Simulated session histories and forecast availability

- The 15 simulated patients contain 10MWT histories for Sessions 1–16.
- Evidence-gated clinical/research forecast slots remain unavailable; explicit assumption-driven prototype projections are reported separately below.
- Session-origin slots stay unavailable because simulated session `mean_speed_ms` is not a standardized 10MWT assessment (`simulated_session_speed_not_standardized_10mwt`). Assumption-driven forecasts are separate.

### Assumption-driven prototype prediction outputs

- Prototype configuration: `config/a2_prototype_assumptions.json`; clinical validity claimed: `false`.
- Day-1 bands, 4/8-week continuous forecasts, and ordinal WISCI-II and MAS transition probabilities are available for measured and simulated patients under explicit configured assumptions.
- Aggregate output counts by input provenance and outcome are written to `docs/prototype_output_coverage.csv`. Per-patient payloads are not included in this publishing report.
- Model formulas, truncation, transition matrix, and limitations are documented in `docs/prototype_model_assumptions.md`.

## 3. MCID, Day-1 Prior Band & Plateau Behavior

- MCID thresholds are 0.10 m/s for 10MWT, 45.8 m for 6MWT, and 4 points for LEMS; these are interpretation thresholds, not patient observations.
- The workflow distinguishes meaningful improvement, no change, and ambiguous zero. Exact no change alone is not a clinical plateau, and zero-valued walking tests require source-status evidence before interpretation.
- Evidence-gated Day-1 80% prior band (no independent prior parameters): `status=unavailable`
- Simulated Day-1 80% prior band fallbacks (continuous outcomes): `5 / 5` finite numeric bands (`provenance=simulated`)
- AI4 plateau detection requires at least three forecast-versus-actual observations and supports higher-is-better walking progress; tests cover insufficient history and unsupported outcomes.

### Simulated calibration & LOPO coverage (all 7 outcomes)

- Simulated residual calibration rows: `7` / 7 (`provenance=simulated`)
- Simulated patient-local LOPO rows: `7` / 7 (`provenance=simulated`, zero cross-patient training)

## 4. AI4 Safety Filtering & Plan Ranking

- AI4 safety filtering runs before plan ranking; incomplete safety context fails closed and eligible plans still require clinician approval.
- Any numeric schedule-load score is a burden proxy, not efficacy, and cannot substitute for an AI4-approved clinical ranking.
- Safety-gate behavior, including rejected plans and caller-supplied validation cases, is covered by integration tests; individual case details are omitted here.

## 5. Reproduction Commands (Windows)

```powershell
.venv\Scripts\python.exe scripts\run_a2_demo.py
.venv\Scripts\python.exe -m pytest tests\test_a2_demo.py -v
```
