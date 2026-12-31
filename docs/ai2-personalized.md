# AI 2 · Patient-specific forecasting experiment

This Track 6 implementation estimates assisted performance on simulated data. It has no clinical validation. It cannot establish neurological recovery, choose a therapy, or issue hardware commands. The forecasting code runs locally without an LLM or external service.

## Try it

1. Use the [Track 6 setup](track6-handoff.md) and select SIM_P016 in Streamlit.
2. In **3. Recovery Forecast & Therapy Plans**, set **Fit using visits through** to 8. The chart projects visits 9–16. The cutoff applies only to this experiment.
3. Enable **Include recorded assistance setting, duration and mode**. The example next-visit estimate is 0.321 m/s. Expand the accuracy panel to compare reconstructed one-step predictions for visits 7 and 8 against observations. Each prediction uses only preceding visits.
4. Select EXOSTIM_S01. The model withholds predictions because measured assessment checkpoints lack a validated session model.
5. For a separate cadence experiment, use [M6-3](m6-3.md) in **1. Overview & Safety**. Complete at least six comparable simulated walking sessions with the same patient, clinician, organization and device profile. Review the completed session for the next-visit estimate or the withholding reason.

## What the model learns

[The adapters](../src/ai/history.py) keep two targets separate.

- Session mean walking speed in m/s uses synthetic_longitudinal_v1. The optional context includes assistance setting, session duration and mode. Recorded settings do not establish actual delivered assistance. Step counts derived from speed and response labels in notes are excluded to avoid leaking the answer.
- Final walking-window cadence in steps/min uses the most recent 100 scoped M6-3 recordings through the selected session, before eligibility filtering. It can use intake pain, fatigue, sleep, heart rate and respiratory rate, requested and delivered assistance, peak current and temperature. The recorder skips incompatible profiles and sessions with recording gaps, incomplete walking data, inconsistent delivery, specified signal warnings, blocking alerts or adverse events. An ineligible selected session cannot generate a prediction.

[The estimator](../src/ai/personalized.py) refits Bayesian linear regression independently for one patient on each request. It requires six eligible visits as a prototype design choice. It uses log visit number, standardizes complete varying context columns on the training history, and shrinks their coefficients toward zero. It holds context at the last observed values. Static patient characteristics cannot have their effects learned within a single history. No patient weights persist between calls.

The normal-inverse-gamma prior uses shape 2 and rate equal to the squared noise scale (0.012 m/s or 3 steps/min). The Student t predictive interval includes observation noise. An interval reaching below zero causes abstention. The forecast contract records visit horizons separately from weeks. The projection reports source sessions, active and omitted factors, and change from the last observation.

## Reproduce the speed benchmark

From the repository root with the demo database and project dependencies installed, run

```bash
python -m scripts.evaluate_personalized
python -m pytest -q tests/test_personalized.py
```

Each comparison uses visits 9–16 from 15 simulated patients, giving 120 predictions per method. Fixed fits use visits 1–8. Rolling fits refit through the preceding visit. Lower mean absolute error (MAE) is better.

| Method | Fixed MAE (m/s) | Rolling MAE (m/s) | Fixed / rolling coverage |
|---|---:|---:|---:|
| Repeat last speed | 0.02473 | 0.01252 | — |
| Individual trend | 0.01117 | 0.01012 | 70.0% / 74.2% |
| Trend with context | 0.01161 | 0.01013 | 70.0% / 74.2% |

The dashboard defaults to the individual trend because adding context did not reduce average error. The simulator itself includes logarithmic trends. Both models fell short of nominal 80% coverage. Before considering clinical use, collect longitudinal measured sessions with matched hardware context, independently evaluate errors and calibration across patients and sites, and review failure cases with clinicians. See [M6-4](m6-4.md) for the session investigation and review workflow.

## Version 2 · Physiological context and interval adjustment

Enter optional heart rate (beats/min) and respiratory rate (breaths/min) during simulated intake in Tab 1. Observations entered later stay in the journal. Only intake values are used in forecasting. The UI limits check numeric inputs and have no clinical meaning. These observations are manually entered and cannot verify sensor quality.

The cadence model adds separate interactions between delivered assistance and each of fatigue, heart rate and respiratory rate. It multiplies standardized values and standardizes the product again. A missing or constant input excludes its term and associated interaction. This also handles recordings made before the new fields existed. The speed dataset has no corresponding vital signs. Device assistance percentages cannot establish mechanical efficiency or patient effort.

For each horizon, AI 2 reconstructs forecasts from earlier visits using the same model variant. Each score is the absolute error divided by that forecast's original half-width. After eight eligible errors, it multiplies the current half-width by the larger of one and the score at rank ceil(0.8 × (n + 1)), sorted ascending. This leaves the mean unchanged. With consecutive visits, adjustment first applies at visit 14 for a one-step prediction. Each horizon has its own error count, so the dashboard can include adjusted and unadjusted intervals in one chart. This heuristic cannot guarantee coverage on dependent time series. Rolling speed coverage was 71.7% before adjustment.

## Separate cadence stress test

Run `python -m scripts.evaluate_cadence`. The script generates 16 fictional histories per scenario, each with 32 visits, independent of the application simulator. It evaluates the last eight visits in chronological order, refitting one history at a time. Each row summarizes 128 predictions. MAE and adjusted interval width are in steps/min.

| Scenario | Model | MAE | Base coverage | Adjusted coverage | Mean width |
|---|---|---:|---:|---:|---:|
| No context effect | Trend | 1.781 | 78.1% | 83.6% | 6.31 |
| No context effect | Original context | 1.785 | 77.3% | 82.0% | 6.28 |
| No context effect | Extended | 1.771 | 76.6% | 81.2% | 6.39 |
| Simulated interaction | Trend | 4.105 | 71.1% | 91.4% | 15.38 |
| Simulated interaction | Original context | 3.303 | 75.8% | 86.7% | 12.87 |
| Simulated interaction | Extended | 2.709 | 78.1% | 86.7% | 10.74 |

Both scenarios use identical random draws. The second adds a fictional relationship involving heart rate, assistance, breathing and fatigue. This tests whether the model can recover a deliberately introduced pattern. Broader intervals can overshoot the coverage target. Neither the stress test nor the fixed-rhythm recording simulator establishes accuracy in real patients.
