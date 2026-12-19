# A2 prototype prediction assumptions

These outputs are for an academic software demonstration. None are clinical predictions or empirically calibrated.

- Day-1 bands use configured normal gain distributions and equal-tail 80% intervals (`mean ± 1.2815515655 × SD`). The values are engineering assumptions, not published priors.
- Continuous forecasts use `y(t)=y0+beta*ln(1+t)` with weeks as `t`; current `beta=0` is a neutral drift assumption. Predictive standard deviation is `sqrt(noise_sd² + ln(1+t)² beta_sd²)`, truncated to configured outcome support.
- WISCI-II uses a first-order weekly Markov chain on categories 0–20. Stay/up-one/down-one probabilities are configurable prototype assumptions; boundary probability is retained at the edge.
- Each output reads only the requested patient’s eligible observations. If none exist, the explicitly tagged configured neutral anchor is used; no historical record is created.
- Simulated inputs remain `simulated`; measured inputs remain measured, while forecast parameter provenance is `prototype_assumption`. No accuracy or calibration claim is made.
