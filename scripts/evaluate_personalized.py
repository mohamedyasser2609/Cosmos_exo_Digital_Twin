"""Run with python -m scripts.evaluate_personalized. No serialized patient data."""
from collections import defaultdict
from statistics import mean

from src.ai.history import forecast_speed
from src.db import PatientIsolatedRepository


def evaluate(repo):
    scores = defaultdict(list)
    patients = 0
    for profile in repo.list_patients():
        if profile.provenance != "simulated" or profile.source_dataset != "synthetic_longitudinal_v1":
            continue
        rows = sorted(repo.get_sessions(profile.patient_id), key=lambda r:r.session_number)
        if [r.session_number for r in rows] != list(range(1,17)):
            raise ValueError("Expected 16 sequential visits")
        patients += 1
        for target in range(9,17):
            for name, origin in (("fixed",8),("rolling",target-1)):
                # Target values are read only after the predictions. Context is held
                # at the origin even if the actual later therapy dose is available.
                train = rows[:origin]
                for mode in ("context","trend","last"):
                    if mode == "last":
                        expected = train[-1].mean_speed_ms
                    else:
                        f = forecast_speed(profile, train, origin, horizon=target-origin,
                                           contextual=mode=="context").forecast
                        if f.predicted_mean is None:
                            raise ValueError(f.reason_code)
                        expected = f.predicted_mean
                    observed = rows[target-1].mean_speed_ms
                    hit = None if mode=="last" else f.ci_lower_80 <= observed <= f.ci_upper_80
                    scores[name,mode].append((abs(expected-observed),hit))
    if not patients:
        raise ValueError("No simulated longitudinal histories found")
    print(f"{patients} simulated patients. Session mean speed, m/s.")
    for (name,mode), results in scores.items():
        coverage = "n/a" if mode=="last" else f"{mean(h for _,h in results):.1%}"
        print(f"{name:8} {mode:8} n={len(results)} MAE={mean(e for e,_ in results):.5f} coverage={coverage}")


if __name__ == "__main__":
    evaluate(PatientIsolatedRepository())
