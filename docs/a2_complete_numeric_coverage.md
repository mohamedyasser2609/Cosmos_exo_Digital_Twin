# A2 Complete Numeric Coverage Audit

- Database: `external_data/github_snapshot/data/exo_digital_twin.db` (read-only)
- Cohort: `42` SCI patients (`27` measured, `15` simulated)
- Cross-patient reads: `0` (`single_patient_only`)
- AI4 bypassed: `False` | `safety_rules.py` modified: `False` | Clinical validity claimed: `False`

## 1. Measured Outputs

| Measure | Count |
|---|---:|
| Eligible measured observations | 409 |
| Measured patient forecast anchors | 161 |
| Measured anchors used in simulated LOPO | 152 |
| Measured Follow-Up targets used in simulated LOPO | 139 |
| Evidence-gated clinical forecasts scored | 0 |
| Evidence-gated registry Day-1 bands | 0 |
| Approved AI4 rankings without telemetry | 0 |

## 2. Simulated Outputs (Clearly Labeled Display Fallbacks)

| Category | Numeric coverage |
|---|---:|
| 4-week forecasts & 80% intervals (42 × 7) | `294 / 294` |
| 4- & 8-week horizon forecasts (42 × 7 × 2) | `588 / 588` |
| Simulated session-origin horizon fallbacks (15 × 16 × 5) | `1200 / 1200` |
| Day-1 prior bands (continuous outcomes) | `5 / 5` |
| Day-1 prior bands per patient (42 × 5) | `210 / 210` |
| Calibration metrics (MAE, RMSE, coverage) | `7 / 7` |
| Simulated LOPO metrics (all 7 outcomes × 27 patients) | `7 / 7` |
| 0–100 plan display scores (42 × 5) | `210 / 210` |
| Same-injury forecast means & 80% intervals | `8 / 8` |
| Same-injury comparison display scores | `8 / 8` |
| Same-injury per-plan display scores (8 × 5) | `40 / 40` |
| Eligible simulated observations | 307 |
| Simulated patient anchors | 105 |
| Configured neutral prototype anchors (no eligible obs) | 28 |
| Simulated fallback anchors used in LOPO | 37 |
| Simulated fallback targets used in LOPO | 50 |

### Simulated LOPO summary (all 7 outcomes, 27 patients each)

| Outcome | Measured/Sim anchors | Measured/Sim targets | MAE | RMSE | Coverage | Status |
|---|---:|---:|---:|---:|---:|---|
| LEMS | 27/0 | 24/3 | 2.434 points | 3.216 points | 66.67% | `simulated_lopo_display` |
| SCIM-III | 27/0 | 24/3 | 3.991 points | 5.561 points | 70.37% | `simulated_lopo_display` |
| 6MWT | 15/12 | 16/11 | 36.997 meters | 58.844 meters | 70.37% | `simulated_lopo_display` |
| TUG | 15/12 | 16/11 | 12.308 seconds | 22.600 seconds | 66.67% | `simulated_lopo_display` |
| WISCI-II | 27/0 | 24/3 | 1.926 ordinal_category | 3.496 ordinal_category | 66.67% | `simulated_lopo_display` |
| MAS | 26/1 | 19/8 | 0.500 ordinal_category | 0.788 ordinal_category | 59.26% | `simulated_lopo_display` |
| 10MWT | 15/12 | 16/11 | 0.122 m/s | 0.205 m/s | 66.67% | `simulated_lopo_display` |

## 3. Safety-Blocked Recommendations

- AI4-blocked patients (incomplete gait/telemetry): `42`
- AI4-blocked candidate plan instances (42 × 5): `210`
- Same-injury AI4-blocked comparisons: `8`
- Clinical recommendations emitted without AI4 approval: `0`
- Approved ranking scores emitted without AI4 approval: `0`
- Reason: Missing patient-specific gait metrics and/or device telemetry causes AI4 to fail closed; display scores never bypass AI4 or imply approval.

## 4. Remaining Missing Outputs

- Missing numeric display results across required combinations: **`0`**

Intentionally withheld clinical / evidence-gated fields (safety and scientific integrity):

- Evidence-gated measured EXOSTIM forecasts (no independent prior+noise package configured; numerical fallbacks supplied separately).
- Evidence-gated Day-1 registry bands (no independent eligible registry record; simulated prototype bands supplied separately).
- Approved AI4 ranking scores when gait/telemetry inputs are missing (AI4 fails closed; 0–100 simulation display scores supplied separately).
- Validated 8-week plan-specific treatment effects (none bundled; never invented).
- Exoskeleton assist % range for non-exoskeleton plan SCI_PLAN_05 (not applicable).
- Simulated session-level `mean_speed_ms` fields are not standardized 10MWT observations; separate `simulation_fallback` projections are supplied for all 1,200 horizons.
