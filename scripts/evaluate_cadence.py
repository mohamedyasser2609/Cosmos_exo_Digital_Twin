"""Independent synthetic stress test. No patient records or device commands."""
from collections import defaultdict
from math import sqrt
from random import Random
from statistics import mean

from src.ai.history import forecast_cadence


def simulate(seed, coupled):
    """Create a repeatable sequence with occasional changes of bench conditions.

    The two scenarios share all draws. Only one adds a fictional dependence on
    vitals and delivery. These equations are test fixtures, never clinical priors.
    """
    rng = Random(seed)
    baseline = rng.uniform(75, 95)
    records = []
    for n in range(1, 33):
        if n == 1 or rng.random() < .25:
            hr = rng.randint(60, 100)
            rr = rng.randint(12, 22)
            fatigue = rng.randint(1, 9)
            requested = rng.choice([30, 50, 70])
            delivered = requested - rng.uniform(0, 10)
        cadence = baseline + 2 * sqrt(n) + rng.gauss(0, 2)
        if coupled:
            cadence += (delivered - 45) * (hr - 80) / 65 - .65 * (rr - 17) - fatigue
        walk = dict(latest_cadence=cadence, frames=100, assistance_observations=100,
                    assistance_sum=100 * delivered, initial_requested_pct=requested,
                    peak_current_a=4., peak_temperature_c=38., conditions_changed=False)
        records.append(dict(
            patient_id=f"SIM_P{seed:03d}", session_id=f"BENCH_{seed}_{n}",
            organization_id="test", clinician_id="bench", device_id="fixture",
            device={"device_id": "fixture"}, created=n, provenance="simulated",
            state="completed", alerts=[], gaps=0, missing=0, warnings=[],
            intake=dict(heart_rate_bpm=hr, respiratory_rate_bpm=rr, fatigue=fatigue),
            exercise_summary={"walking": walk},
        ))
    return records


def evaluate():
    for coupled in (False, True):
        scores = defaultdict(list)
        for seed in range(101, 117):
            history = simulate(seed, coupled)
            # The last eight outcomes enter a fit only after their visit passes.
            for end in range(24, 32):
                for name, options in (("trend", dict(contextual=False)),
                                      ("original", dict(extended=False)), ("extended", {})):
                    p = forecast_cadence(history[:end], **options)
                    f = p.forecast
                    if f.predicted_mean is None:
                        raise ValueError(f.reason_code)
                    actual = history[end]["exercise_summary"]["walking"]["latest_cadence"]
                    error = abs(actual - f.predicted_mean)
                    width = f.ci_upper_80 - f.ci_lower_80
                    hit = error <= width / 2
                    raw_hit = error <= width / (2 * p.interval_multiplier)
                    scores[name].append((error, raw_hit, hit, width))
        for name, rows in scores.items():
            mae, raw, adjusted, width = map(mean, zip(*rows))
            print(f"{coupled=} {name} n={len(rows)} MAE={mae:.3f} "
                  f"base={raw:.1%} adjusted={adjusted:.1%} width={width:.2f}")


if __name__ == "__main__":
    evaluate()
