# Track 6 handoff · M6-1 and M6-2

See [local Qwen setup and M6-5 verification](m6-5.md) for the configured launcher and patient-isolation tests.

See [M6-4 investigation and review](m6-4.md) for the current API and clinician workflow.

See [AI 2 personalized forecasting](ai2-personalized.md) for the simulation dashboard, eligibility rules and benchmark.

**22 December 2026** · Local branch `codex/track6-shared-contracts-and-patient-isolation` · Base `4bb806f`

Start with **EXOSTIM_S01**. Select the patient, read three assessments and compare the same record in the dashboard. Then select **SIM_P016** to see why a session and an assessment mean different things. The research database is read-only. Recording and review writes use a private sidecar. Use the [local credential setup](#4-m6-2--run-the-system) below before running examples. Keep it on the local machine with the project’s demonstration data.

## API 1.2 upgrade · 30 December 2026

### M6-1 measurement conversion

Use [the registry](../src/contracts/measurements.py) when a producer supplies a feature name,
protocol and unit. Existing SQLite rows and forecast contracts retain their canonical units.
Producers must explicitly call the converter. It cannot detect a plausible number labelled
with the wrong unit or verify that the stated protocol was followed.

| Protocol | Observation | Canonical field | Unit-neutral alias | Input units for aliases |
|---|---|---|---|---|
| 10MWT | Ten-meter walk test speed | `walk_10m_speed_ms` | `speed_10m`, `10mwt_speed`, `ten_meter_walk_speed` | m/s, km/h, cm/s |
| gait_trial | Speed during a gait trial | `walking_speed_ms` | `gait_speed` | m/s, km/h, cm/s |
| session_mean | Mean over a rehabilitation session | `mean_speed_ms` | `session_mean_speed` | m/s, km/h, cm/s |
| 6MWT | Distance during the six-minute walk test | `walk_6m_dist_m` | `6mwt_distance` | m, cm |
| TUG | Timed Up and Go duration | `tug_sec` | `tug_time` | s, ms |

Canonical names require the first listed unit. An unqualified `walking_speed` is ambiguous.
A missing observation uses explicit JSON `null`. Zero remains zero. The caller retains patient,
visit and sampling context and validates the full destination record after conversion.
Keep the original observation with its source and provenance for review.

With the local server running as described below, try these requests.

```bash
# After running the second-terminal setup in section 4
cosmos_request "$COSMOS_API_URL/measurements/features"
cosmos_request "$COSMOS_API_URL/measurements/normalize" -H 'Content-Type: application/json' \
  -d '{"protocol":"10MWT","feature":"speed_10m","unit":"km/h","value":4.32,"source":"demo","provenance":"simulated"}'
```

The POST returns `walk_10m_speed_ms`, `1.2`, `m/s` and the original observation.
It performs no database operations. In Python use `normalize_measurement(Measurement.model_validate(payload))`.
Changing the unit to `mph` returns HTTP 422. Read `detail[0].loc` for the field and
`detail[0].msg` for the reason. Stored-record errors remain generic.

### M6-2 focused patient reads

| GET path | Response |
|---|---|
| `/patients/{patient_id}/assessments` | Ordered clinical assessments only |
| `/patients/{patient_id}/sessions` | Ordered session records only |
| `/patients/{patient_id}/history/{stage}` | Overview through the recorded visit, excluding retrospective reports |

Stages are `baseline`, `interim`, `followup` and `single_visit`. An unknown stage returns 422.
A recognized stage without a unique recorded visit returns 404. The interim response contains
two checkpoint rows for EXOSTIM_S01 and eight session rows for SIM_P016.
The existing selector and overview routes remain available. Both route versions enforce client assignments.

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
| `patient_profiles` | 87 total, including 42 SCI, 25 stroke and 20 healthy controls | Only the 42 SCI profiles are eligible for the Phase 1 directory. Each API client sees its assigned subset. Of those, 27 are measured and 15 simulated. |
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
python -m pytest -q tests/test_contracts.py tests/test_track6_api.py tests/test_api_protection.py
# Issue once per credential. Choose the specific patients needed.
python -m src.api.access demo EXOSTIM_S01 SIM_P016
export COSMOS_GRANTS_DIR="$HOME/.config/cosmos/grants"
python -m src.api
```

The light installation covers the API, repository and dashboard data helpers. Two producer checks require the optional analysis dependencies or the local paper index. Install [requirements.txt](../requirements.txt) for the full dashboard and cross-track tests. Install packages before going offline.

The issuer uses POSIX file permissions and refuses existing credentials. Use a non-identifying client label. The client file holds a secret and the grant holds its digest, expiry and assigned IDs. Keep both outside Git. Expiry defaults to eight hours (`--hours` accepts 1–24). To revoke, stop the server, remove that client's grant and token files, then restart. To rotate, reissue before restarting. Grants load at startup and expiry is checked on every protected request.

In a second terminal from the same directory, use the same environment. The directory should show only EXOSTIM_S01 and SIM_P016. The following shell function passes the header through standard input to keep the token out of command arguments.

```bash
source .venv/bin/activate
export COSMOS_API_URL=http://127.0.0.1:8000/api/v1
export COSMOS_TOKEN_FILE="$HOME/.config/cosmos/clients/demo.token"
cosmos_request() {
    printf 'Authorization: Bearer %s\n' "$(cat "$COSMOS_TOKEN_FILE")" | curl -q --noproxy '*' -sS -H @- "$@"
}
curl -q --noproxy '*' -sS http://127.0.0.1:8000/health/ready
cosmos_request "$COSMOS_API_URL/patients"
python -m pip install -r requirements.txt
python -m streamlit run src/ui/app.py --server.address 127.0.0.1
```

Use the dashboard on a trusted single-user machine. All browser sessions share one server credential. Local files and Python repository access remain under OS permissions. For an unrestricted offline demo only, set `COSMOS_DIRECT_DEMO=1` in a clean shell with the three API variables above unset. API failures never trigger this mode. Both modes still need local configuration, prior files, maintenance data and prototype recording.

### Operating limits

- The launcher binds one worker to loopback, ignores proxy headers and disables raw access logs. JSON audit events on stderr include a request ID, client label, route template, status and elapsed time. Keep the service offline. Network deployment and individual browser logins are out of scope.
- Public `/health/live` checks the process. `/health/ready` requires a current grant and readable database schema. The schema at `/openapi.json` requires a token. Missing configuration returns 503 on protected requests. Invalid or expired credentials return 401. Unassigned records return the same 404 as missing records.
- Use `/api/v1` for new clients. The directory, sessions and assessments accept `limit` (1–100, default 100) and `offset` (0–1,000,000, default 0). The directory filters permissions before paging. Legacy routes reject query parameters.
- The process allows 600 requests per minute overall and 120 per authenticated client. Respect `Retry-After` for rate limits (429) and busy responses (503). Up to 24 requests enter the application concurrently. Request bodies have a 5-second deadline and a 16 KiB ceiling. POST requires uncompressed JSON.
- Reads use short-lived read-only SQLite connections with explicit cleanup, a 3-second lock timeout and a progress check against a 4-second deadline. Oversized results (over 5,000 rows per group or 2 MiB of rendered JSON) return 409. Prefer focused, paginated reads.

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

### Verification record before API 1.2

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

## M6-2.5 · Contextual data foundation

The [offline walkthrough](m6-2.5.md) covers session ownership, timestamped
snapshots, model eligibility, the preliminary report and integration boundaries.
Start with the [synthetic fixture](m6-2.5-example.json). The new Python service
uses separate storage. Existing v1 HTTP access and read-only SCI data stay intact.
See the M6-3 and M6-4 guides for the current bench recording and investigation workflow.

## M6-3 · Session analysis and recording

See [M6-3 setup, API and verification](m6-3.md). This supersedes the pending
M6-3 entries above. Read-only clinical imports and optional simulation storage
are separate. Recording requires both a device grant and COSMOS_RECORDINGS.
The live adapter is a local bench prototype. The manufacturer protocol is
unconfirmed. Physical integration, AI 2 integration and LLM execution remain open.
