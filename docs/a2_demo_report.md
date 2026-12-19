# A2 Executable Demonstration Report (Measured SCI Only)

## Scope & Provenance

- Database: `data/exo_digital_twin.db` (read-only)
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

| Case | Horizon | Status | Point Estimate | 80% Prediction Interval | Reason / Note |
|---|---|---|---|---|---|
| EXOSTIM_S01 `lems` (interim origin) | next_recorded_visit | `unavailable` | unavailable | N/A | `no_independent_prior_and_noise_evidence_configured` |
| EXOSTIM_S01 `scim_iii` (interim origin) | next_recorded_visit | `unavailable` | unavailable | N/A | `no_independent_prior_and_noise_evidence_configured` |
| EXOSTIM_S03 `lems` (interim origin, FU carry-forward excluded) | next_recorded_visit | `unavailable` | unavailable | N/A | `no_independent_prior_and_noise_evidence_configured` |
| EXOSTIM_S01 `walk_10m_speed_ms` (interim origin) | next_recorded_visit | `unavailable` | unavailable | N/A | `10mwt_zero_requires_status_aware_model` |
| EXOSTIM_S01 `lems` (6 weeks) | calendar_weeks (6w) | `unavailable` | unavailable | N/A | `calendar_time_model_or_dates_unavailable` |

### Simulated patient session histories and forecast availability

- SIM_P016–SIM_P030 contain simulated 10MWT histories for Sessions 1–16.
- Evidence-gated clinical/research forecast slots remain unavailable; explicit assumption-driven prototype projections are reported separately below.
- SIM_P016: 16 session origins retained; forecast status `unavailable`.

### Assumption-driven prototype prediction outputs

- Prototype configuration: `config/a2_prototype_assumptions.json`; clinical validity claimed: `false`.
- Day-1 bands, 4/8-week continuous forecasts, and WISCI-II ordinal probabilities are available for measured and simulated patients under explicit configured assumptions.
- Output counts by input provenance and outcome are written to `docs/prototype_output_coverage.csv`; full patient outputs are in `docs/a2_demo_output.json` under `prototype_predictions`.
- Model formulas, truncation, transition matrix, and limitations are documented in `docs/prototype_model_assumptions.md`.

## 3. MCID, Day-1 Prior Band & Plateau Behavior

- `EXOSTIM_S01` LEMS `24.0 -> 34.0`: `status=meaningful_improvement`, `delta=10.0`, `meaningful_change=True`
- `EXOSTIM_S11` LEMS `4.0 -> 4.0`: `status=no_change`, `delta=0.0`, `meaningful_change=False` (note: Exact no change is not, by itself, a clinical plateau.)
- `EXOSTIM_S11` 10MWT `0.0 -> 0.0`: `status=ambiguous_zero`
- Day-1 80% prior band (no independent prior parameters): `status=unavailable`
- AI4 plateau check (`EXOSTIM_S01`, `walk_10m_speed_ms`, empty measured forecast history): `status=insufficient_history` (`AI4 requires at least three forecast-versus-actual observations.`)
- AI4 plateau check (`EXOSTIM_S11`, `lems`): `status=unsupported_outcome` (`AI4 plateau logic is specific to higher-is-better walking progress.`)

## 4. AI4 Safety Filtering & Plan Ranking

- **Tagged simulated plan ranking (`SIM_P016`):** `safety_status=validated_by_ai4`, `ranking_status=ranked_experimental`, ranked=['SCI_PLAN_01', 'SCI_PLAN_02', 'SCI_PLAN_03', 'SCI_PLAN_04', 'SCI_PLAN_05'] (prototype display ordering only; clinician sign-off required).
- **Rejected incomplete measured DB case (`EXOSTIM_S01` via `A2Service.rank_sci_plans`):** `safety_status=unavailable`, `ranking_status=blocked`, `allowed=0`, `blocked=5` (reason: `AI4 safety context is incomplete`).
- **Real measured DB spasticity trigger (`EXOSTIM_S15` interim, `MAS=3.0`):** AI4 alerts=['FLAG_SPASTICITY'], `allowed=['SCI_PLAN_01', 'SCI_PLAN_02', 'SCI_PLAN_03', 'SCI_PLAN_04', 'SCI_PLAN_05']`, `blocked=[]` (requires clinician sign-off; full ranking still blocked without gait/telemetry).
- **Caller-supplied API safety-gate check (`EXOSTIM_S04` `T4` + screening `sbp_rise_mmhg=25.0`, missing plan effects):** `safety_status=validated_by_ai4`, alerts=['CONTRA_05'], `allowed=['SCI_PLAN_05']`, `blocked=['SCI_PLAN_01', 'SCI_PLAN_02', 'SCI_PLAN_03', 'SCI_PLAN_04']`, `ranking_status=unavailable`, `clinical_recommendation=False`.

## 5. Reproduction Commands (Windows)

```powershell
.venv\Scripts\python.exe scripts\run_a2_demo.py
.venv\Scripts\python.exe -m pytest tests\test_a2_demo.py -v
```
