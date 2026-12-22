# Track 6 handoff · M6-1 and M6-2

**22 December 2026** · Local branch `codex/track6-shared-contracts-and-patient-isolation` · Base `4bb806f`

Start with **EXOSTIM_S01**. Select the patient, read three assessments and compare the same record in the dashboard. Then select **SIM_P016** to see why a session and an assessment mean different things. The API is read-only. There is no login or access-control layer. Keep it on the local machine with the project’s demonstration data.

## 1. What the project does

Cosmos brings one rehabilitation history, gait analysis, device health and published evidence into a clinician’s review. The [decision history](CHAT_HISTORY_README.md) records the original product discussion in Phase 1, data audit in Phase 3, SCI-first decision in Phase 4, five analysis modules in Phase 5 and team dependencies in Phase 8. The physician or physiotherapist retains responsibility for decisions.

**M6-1** gives each producer and consumer a shared definition of its data. A contract answers questions such as “Is this the robot’s knee angle or the patient’s anatomical angle?” and “Is that number a speed or an elapsed time?”

**M6-2** controls how a patient is selected and read. The directory can show who is available. A detailed request can only identify one person. The API and dashboard use the same reader, so changing how the screen connects should leave the history unchanged.

### Follow one request

```mermaid
flowchart TD
    A["Measured EXOSTIM checkpoints"] --> C["data/exo_digital_twin.db"]
    B["Simulated longitudinal sessions"] --> C
    C --> D["v_sci_patients · v_sci_assessments · v_sci_sessions"]
    D --> E["src/db.py · PatientIsolatedRepository"]
    C --> F["Gait, telemetry and reports filtered by patient"]
    F --> E
    E --> G["src/contracts/schemas.py · validate IDs, values and sessions"]
    G --> H["src/api/main.py · GET /patients"]
    H --> I["Pick one ID"]
    I --> J["GET /patients/{patient_id}/overview"]
    G --> J
    J --> K["src/ui/data_access.py · validate response"]
    G -->|Local mode| K
    K --> L["Safety rules and plan filter"]
    K --> M["Observed changes and prior bands"]
    L --> N["src/ui/app.py · clinician review"]
    M --> N
    P["Separate simulated device recording"] --> Q["Gait and motor demonstrations"]
    Q -->|Bench preview only| N
    R["papers and research_documents"] --> S["Offline search and copilot"]
    G -->|History through selected checkpoint| S
    S -. Future report endpoint .-> N
```

The solid arrows show existing reads or calls. The dotted connection belongs to a later milestone. A direct dashboard connection skips the HTTP step. Both modes use local reference files and local bench data.

## 2. What is actually in the database

The [SQL schema](../schema/schema.sql) describes nine tables. Counts below come from the database checked on the base commit. They are a snapshot and may change after future imports.

| Data | Rows and interpretation | Use |
|---|---|---|
| `patient_profiles` | 87 total, including 42 SCI, 25 stroke and 20 healthy controls | Only the 42 SCI profiles appear in the Phase 1 directory. Of those, 27 are measured and 15 simulated. |
| `clinical_assessments` | 126 SCI assessments, including 81 measured and 45 simulated | Compare the same patient’s recorded outcomes at three checkpoints. |
| `rehabilitation_sessions` | 321 SCI rows, including 81 measured checkpoints and 240 simulated sessions | Use session number for order. Three measured rows do not describe every training visit. |
| `gait_measurements` | 40 rows outside SCI | The current SCI overview has an empty gait list. A future linked gait row is sorted by session number. |
| `exoskeleton_telemetry` | 2,400 simulated frames for `SIM_P001` | Replay a prototype separately. Never attribute those frames to the patient on screen. |
| `maintenance_events` | 461 device events | Device wear demonstrations use their own timeline. |
| `research_documents` | 4,456 records, 2,030 in `v_sci_research` | Literature supplies context. An evidence row is not an individual outcome. |
| `model_predictions` and `doctor_reports` | One row each in the snapshot | This milestone reads matching reports. It does not return prediction rows or persist decisions. |

[The preparation script](../scripts/prepare_sci_active.py) describes the EXOSTIM import and creates the SCI views. [The data dictionary](../DATA_DICTIONARY_AND_USAGE.md) and [active exports](../data/processed/sci_active/README.md) explain the source files. Opening the dashboard does not require reimporting the workbook. The database was left unchanged.

### Read the two timelines

| Patient | Baseline | Interim | Follow-up | Interpretation |
|---|---|---|---|---|
| EXOSTIM_S01 | Visit 1, LEMS 24 | Visit 2, LEMS 30 | Visit 3, LEMS 34 | Measured trial checkpoints. Calendar dates are blank. The observed change is 10 points. |
| SIM_P016 | Session 1 | Session 8 | Session 16 | Simulated history. Only three of the sixteen visits have assessments. At interim the chart has eight sessions and two assessments. |

For S01 the recorded ten-metre speeds are **0.000, 0.323 and 0.455 m/s**. The importer maps the trial’s non-completion marker of 138.6 seconds to zero using a cutoff of 138.5 seconds. A missing time stays missing. Use the source status when modelling non-completion. Do not convert a blank date to a week number or an absent measurement to zero.

The older handoff describes S04 as a MAS 3 example. The checked database and [audited demo cases](demo_cases.md) give S04 a maximum of **2.5** and an injury level of **T4**. Use S04 for the high-level injury indicator and S15 for the **3.0** interim MAS example. The dashboard retains its historical maximum MAS rule. A checkpoint report uses the selected visit.

## 3. M6-1 · How to use the contracts

The [contract definitions](../src/contracts/schemas.py) are authoritative. [Sample JSON](track6_examples.json) contains twelve independent examples, including a session and a telemetry frame. They illustrate format only. The example paper is a placeholder and the demonstration forecast is synthetic.

| Producer or consumer | Model | What to preserve |
|---|---|---|
| Selector and patient reader | `PatientSummary`, `PatientProfile` | One exact ID, condition, source dataset and provenance. The selector omits notes, measurements and reports. |
| Clinical history | `ClinicalAssessment`, `RehabilitationSession` | Assessment stage, visit number, calendar date if known, score units, session minutes and assistance percentage. A session can exist without a new assessment. |
| Gait and device streams | `GaitMeasurement`, `TelemetryFrame`, `GaitSummary` | Sampling frequency in Hz, timestamp in seconds, angle domain, range of motion in degrees and bilateral stance percentages. Keep calculated metrics separate from their source provenance. |
| Safety rules | `SafetyAlert` | Rule ID, severity, blocking flag, explanation, source and mandatory sign-off. The plan gate uses the blocking flag. A warning can remain visible without blocking. |
| Recovery estimates | `ForecastResult` | Metric and matching unit, horizon, status, 80% bounds and one mean or median. A missing horizon means next recorded visit. Unavailable or blocked results require a reason and no estimate. |
| Dashboard plan preview | `TherapyPlanOption` | Plan ID, name, device requirement, evidence note, source, blocking rule IDs and clinician review. Four sample candidates illustrate the gate. |
| Actuator scoring | `HardwareHealth` | Four joints, 0–100 scores, peak current and temperature, error codes and sensor basis. Shared device input can yield identical joint scores. |
| Evidence search | `EvidenceChunk` | Passage ID, rank, document ID, publication details, tags and citation label. DOI verification happens in retrieval and citation checks. |
| Report synthesis | `CopilotAnswer` | Mode, owner, chart, safety findings, citation metadata, fallback status and review flags. The existing combined provenance label describes evidence plus clinical rules. |
| Future sign-off | `DoctorReportCreate`, `DoctorReport` | The create payload defaults to pending review. A stored row also has an ID and a timestamp with timezone. No write route is enabled. |
| API and dashboard | `PatientOverview` | One profile plus assessments, sessions, gait measurements, patient telemetry and doctor reports. Linked session IDs must belong to the same patient. |

**Unit conventions.** The legacy suffix `_speed_ms` means metres per second. Distance uses metres, elapsed time uses seconds, and session duration uses minutes. Robot signals use degrees, degrees/s, degrees/s², N·m, °C and A. Percentages use 0–100. LEMS and SCIM III are points. WISCI II uses levels. The [configuration](../config/device_limits.yaml) supplies demonstration thresholds.

**Origin of values.** `measured` identifies study records, `simulated` identifies generated inputs, `calculated` identifies derived results and `published_aggregate` identifies group evidence. Existing safety and copilot payloads also retain their specific rule or synthesis source. A computed label alone does not imply measured input.

**Changing a contract.** Models reject unrecognised fields and non-finite measurements. Fields are frozen after construction. Nested free-form metadata in copilot findings remains flexible. Change the producer, example and consumer together, then rerun the round-trip and rejection tests before proposing a new version.

```python
import json
from pathlib import Path
from src.contracts.schemas import ClinicalAssessment

samples = json.loads(Path("docs/track6_examples.json").read_text(encoding="utf-8"))
record = ClinicalAssessment.model_validate(samples["ClinicalAssessment"])
assert record.walk_10m_speed_ms == 0.0
assert record.walk_6m_dist_m is None
print(record.model_dump_json(exclude_none=True))
print(ClinicalAssessment.model_json_schema()["properties"]["walk_10m_speed_ms"])
```

## 4. M6-2 · Run the system

Work from the repository root. Use the team’s Python 3.11+ environment where available. The commands below use a fresh environment on Linux or macOS.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-track6.txt
python -m pytest -q tests/test_contracts.py tests/test_track6_api.py
python -m uvicorn src.api.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

The light installation covers the API, repository and dashboard data helpers. Two producer checks require the optional analysis dependencies or the local paper index. Install [requirements.txt](../requirements.txt) for the full dashboard and cross-track tests. Install packages before going offline.

In a second terminal, inspect the directory and select a patient. These commands print only a count and an abbreviated timeline. The full overview includes free text and should stay local.

```bash
source .venv/bin/activate
python - <<'PY'
import httpx
from src.contracts.schemas import PatientOverview

with httpx.Client(base_url="http://127.0.0.1:8000", trust_env=False) as client:
    print(len(client.get("/patients").raise_for_status().json()))
    for pid in ("EXOSTIM_S01", "SIM_P016"):
        response = client.get(f"/patients/{pid}/overview").raise_for_status()
        view = PatientOverview.model_validate_json(response.content)
        print(pid, len(view.sessions), [(a.session_number, a.lems) for a in view.assessments])
PY
```

Expected output for this database

```text
42
EXOSTIM_S01 3 [(1, 24.0), (2, 30.0), (3, 34.0)]
SIM_P016 16 [(1, 29.8), (8, 33.9), (16, 35.3)]
```

To run the dashboard against the API, keep Uvicorn open and run the following in the second terminal.

```bash
python -m pip install -r requirements.txt
COSMOS_API_URL=http://127.0.0.1:8000 python -m streamlit run src/ui/app.py --server.address 127.0.0.1
```

Leave `COSMOS_API_URL` unset for an in-process read. In API mode validation or connection failure stops the patient panel. It does not silently substitute another record. Both modes still need the local configuration, prior files, maintenance data and prototype recording.

| Request or failure | Result |
|---|---|
| `GET /patients` | 200 with selector metadata only. The UI puts the four showcase cases first. |
| `GET /patients/EXOSTIM_S01/overview` | 200 with one validated history and `Cache-Control: no-store`. |
| Unknown ID, healthy control or `SIM_P001` | 404 with no detailed record. |
| Wildcards, comma-separated IDs or extra query parameters | 422. An omitted path segment has no matching route. |
| Missing database | 503. SQLite opens the file in read-only mode and cannot create a substitute. |
| Inconsistent ownership or invalid stored record | 500 with a generic response. The invalid row stays out of the error body. |

For internal use, `PatientIsolatedRepository().get_history_through("SIM_P016", "interim")` returns the history through session 8. It excludes unlinked gait and telemetry rows and retrospective reports. An unknown stage fails closed. The Python-only `include_phase2_stroke=True` switch adds stroke profiles while excluding controls. The public routes never enable it.

## 5. Engineering log and review guide

| Step | Action and evidence | Why it matters |
|---|---|---|
| 1. Verify the starting point | Fetched origin, compared `main` with `origin/main` and found zero commits ahead or behind at `4bb806f8fe8087378514a53f9c2543dfd46c16d8`. Created a dedicated branch before editing files. | The working baseline includes the merged project inventory. No changes were made on main. |
| 2. Reconcile the brief | Compared the [history](CHAT_HISTORY_README.md), [team plan](TEAM_TASKS_README.md), [engineering handoff](AGENT_CONTEXT.md), older planning notes and current code. Used the ten-model list and current two GET routes. | Earlier notes proposed session writes. The current milestone is read-only. Separate AI 2 branch work is deferred. |
| 3. Audit the data | Checked SQLite integrity, foreign keys, cohort counts, session links, source labels and the four showcase patients. Integrity returned `ok` and the foreign-key check returned zero rows. | A valid foreign key alone cannot prove that a report and its linked session belong to the same person. |
| 4. Define contracts | Added [schemas](../src/contracts/schemas.py), [examples](track6_examples.json) and [contract tests](../tests/test_contracts.py). Added light and full dependency lists. | Each teammate can validate sample inputs, inspect JSON Schema and detect unexpected keys without starting a server. |
| 5. Connect producers | [Gait](../src/gait/telemetry_features.py), [motor health](../src/maintenance/motor_health.py), [safety](../src/clinical/safety_rules.py), [search](../src/rag/retriever.py) and [copilot](../src/rag/copilot.py) validate outputs. | Existing dictionary callers retain their return shapes. The safety demonstration no longer attaches a different patient’s hardware faults to S04. |
| 6. Centralize patient reads | Added [the repository](../src/db.py). [Clinical analysis](../src/clinical/diagnosis_support.py), the copilot, gait and the [Unity reader](../src/gait/unity_bridge.py) now use it. The [scenario loader](../src/maintenance/load_scenarios.py) checks the owner when loading and reading a simulated session. | The clinical path defaults to SCI. The offline gait and Unity readers retain the explicit SIM_P001 demonstration. [Scenario tests](../tests/test_simulate_scenarios.py) use a separate schema-only database. |
| 7. Correct time order | Applied the session-order idea from `feat/ui-streamlit-fix` with a patient-and-session join. Replaced a fixed 1/2/3 cutoff with each patient’s recorded stage. The copilot checks cached identity and chart equality. | Alphabetical gait IDs can mislead the safety panel. The old interim logic could omit simulated visit 8 and expose later session details. |
| 8. Expose and consume the API | Added [FastAPI routes](../src/api/main.py), updated [dashboard data access](../src/ui/data_access.py) and connected [Streamlit](../src/ui/app.py). | The directory and overview use a common schema. A response for the wrong ID is rejected before rendering. |
| 9. Verify behavior | Ran [API tests](../tests/test_track6_api.py), expanded [stress tests](../tests/test_stress_edge_cases.py), rebuilt the local evidence index in a disposable copy and exercised live Uvicorn. | Mutations and generated test assets stay outside the tracked database. |

### Verification record

- **Live service.** All 42 dashboard bundles matched their in-process equivalents. S01 returned 200, the stroke fixture returned 404 and wildcard or comma-separated IDs returned 422.
- **Isolation.** Changed S01 session durations to 9,999 minutes in a temporary copy. Confirmed S01 changed and S03’s serialized overview remained byte-for-byte identical. A deliberately cross-linked report failed with a generic error. A mismatched dashboard response was rejected.
- **Coverage.** Validated all 42 SCI profiles and all 67 profiles under explicit stroke opt-in. Checked all three stored copilot responses. Rebuilt 23,059 evidence passages, including 9,848 SCI-eligible passages, from the repository inputs in the test copy.
- **Final Track 6 result.** All **82 tests** in `test_contracts.py` and `test_track6_api.py` passed, including the real gait, motor, retrieval and cached copilot checks. The source files and JSON examples used for testing match implementation commit `f56aad5`.
- **Wider regression result.** **227 tests passed**, including those 82. The first combined run had passed 173 while the scientific dependencies were installing. For the wider run, the existing local CWRU files were copied into the temporary project and the bearing model was rebuilt there. No training outputs were added to Git.
- **Verification limits.** Seven Streamlit rendering tests remain unverified. Repeated package transfer failures prevented installation of Streamlit and its full dependency set. The HTTP and direct dashboard data paths were exercised independently of rendering. The available Python 3.10.12 environment used system SciPy 1.8.0 and Matplotlib 3.5.1. SciPy warned about NumPy 1.26.4 compatibility and several dependencies reported deprecations. Repeat the full suite in a fresh environment with the listed requirements before release.
- **Git check.** A second direct check of GitHub main after testing still returned `4bb806f`. The implementation is local to the Track 6 branch. No push or merge was performed.

### Repeat the wider checks

Run the following from a disposable copy of the project root with the full dependencies installed. Some existing tests build models and regenerate files. The bearing tests require the 161 CWRU MAT files described in the [dataset guide](../data/raw/DATASET_ACCESS_GUIDE.md) under `data/raw/maint_bearing/cwru_dataset/`. The data and generated models stay outside the commit.

```bash
python -m src.rag.chunk_papers
python -m src.maintenance.bearing_classifier
python -m pytest -q tests/test_contracts.py tests/test_track6_api.py
python -m pytest -q --ignore=tests/test_tab_hardware.py -k 'not streamlit_app'
python -m pytest -q
```

The first pytest command checks Track 6, the second reproduces the wider non-rendering selection and the last includes all seven Streamlit checks.

### Where to continue

1. **M6-3** can use `get_session_telemetry(patient_id, session_id)` for session analysis. Return an explicit data-unavailable state for SCI cases without frames. Keep the bench demo separate.
2. **M6-4** covers forecasting, copilot and device endpoints plus reviewed report writes. Confirm authorization, review state transitions and ownership again at the write boundary. The current dashboard’s prior bands are illustrations derived from group statistics.
3. **M6-5** must check that another patient’s forecast and plan ranking stay unchanged after a mutation. This delivery verifies isolation at the record and overview level only. It does not establish forecast accuracy, clinical validity or deployment readiness.
