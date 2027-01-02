# CWRU Easy Split Check: V0 vs V1 (Original 80/20 By-File Split)

## Acceptance Rule (Fixed Before Running)
- **Split & Model:** Original Split (a) (`make_split_a`, stratified 80/20 by file, `random_state=42`) and `RandomForestClassifier(n_estimators=200, class_weight='balanced', random_state=42)` from `src/maintenance/bearing_classifier.py`.
- **Reproducibility Gate:** `V0` (original 12 features) must reproduce `macro_f1 = 0.9039` before evaluating `V1` (`V0` + 8 envelope-spectrum features from `scripts/bearing_improvement_experiment.py`).
- **Rule:** V1 is acceptable if its macro-F1 is no more than 0.02 below V0's.

## Results

| Variant | Macro-F1 | Normal F1 | IR F1 | B F1 | OR F1 | Delta vs V0 | Verdict |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | :--- |
| `V0` | 0.9039 | 1.0000 | 0.9184 | 0.8082 | 0.8890 | — | baseline |
| `V1` | 0.9310 | 1.0000 | 0.9639 | 0.8400 | 0.9203 | +0.0271 | **acceptable** |

## Test Files & Windows per Class
- Test files: `Normal=1`, `IR=8`, `B=8`, `OR=16`
- Test windows: `Normal=59`, `IR=473`, `B=442`, `OR=885`
