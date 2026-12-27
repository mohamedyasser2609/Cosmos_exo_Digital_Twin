# Cosmos Bionics Digital Twin — Clinical and Engineering Guide

## Project scope

The project is a software decision-support layer around an existing company's exoskeleton. The device is an external system. Our contribution is the processing of clinical assessments, device telemetry and published evidence into patient-specific summaries, alerts, visualizations and draft reports. We are not developing a new exoskeleton or establishing its clinical efficacy.

The intended workflow is backend-first. Given an identified patient's available records and session data, the system should produce outputs automatically. A clinician can inspect the results. The optional question-and-answer interface is an additional way to explore them. The clinician is not required to write a prompt for the core workflow.

The current repository contains working components for gait feature extraction, configurable safety checks, clinical hypothesis mapping, offline evidence retrieval, report synthesis, device-health scoring and a Unity data bridge. These components are at different stages of integration. A component returning a value is not evidence that the value is clinically validated. The current dashboard and report do not necessarily consume every available component output.

## Clinical reasoning behind the data

Spinal cord injury (SCI) affects motor, sensory and autonomic pathways. Its functional consequences depend on neurological level, completeness, time since injury, secondary complications and the person's circumstances. Two individuals with the same AIS grade can have different walking capacities. Conversely, the same walking distance can be achieved with different assistance and compensatory strategies.

A physiotherapist typically distinguishes several dimensions of recovery.

- **Neurological impairment** concerns voluntary motor and sensory findings. LEMS and the neurological examination inform this dimension.
- **Activity capacity** concerns performance of tasks such as walking, standing and transferring under specified conditions. Walking tests and WISCI-II describe different aspects of this capacity.
- **Independence** concerns the assistance needed for daily activities. SCIM-III covers more than locomotion.
- **Session response** concerns what happened during a particular exposure, including effort, discomfort, fatigue, assistance and changes in movement.
- **Participation and goals** concern what the person wants or needs to do in their own environment. The available fields do not fully represent this dimension.

These dimensions can change at different rates. Improved walking performance with powered assistance can coexist with unchanged voluntary strength. An improvement in independence may involve transfers or self-care without a change in walking speed. A clinician needs to know the testing conditions before interpreting a difference.

## Neurological classification and strength

The neurological level of injury describes findings from a standardized examination. Cervical, thoracic and lumbar labels locate the level. Some source records use D for thoracic notation. The recorded level is distinct from the AIS grade.

AIS is the ASIA Impairment Scale within the ISNCSCI examination framework. A is classified as complete, B as sensory incomplete, and C and D as motor incomplete. The distinction between C and D uses strength findings in key muscles below the neurological level. E denotes normal findings on the standardized examination in a person with prior deficits. Sacral sparing is central to classification. An AIS label does not encode the full examination, balance, endurance or safety for a specific device.

LEMS, the Lower Extremity Motor Score, sums strength grades for five key muscle functions on each side, from 0 to 50. It captures voluntary performance during the examination. A higher total may indicate stronger performance in tested muscles, but the same total can conceal different left/right patterns. A total alone cannot establish independent ambulation.

**Engineering interpretation** — Store the score with visit time, side-specific findings if available and provenance. Do not infer voluntary muscle strength from a powered joint trajectory. The robot can generate movement while the person's voluntary contribution remains unknown.

## Walking and independence measures

### 10MWT — walking speed

The 10-Meter Walk Test estimates walking speed, generally in m/s. Protocol details matter, including comfortable versus fast speed, acceleration distance, assistive devices and physical assistance. A change in speed is interpretable only in relation to those conditions.

For example, 0.455 m/s describes the recorded test performance. It does not establish community walking independence. A zero may indicate inability to complete the test, depending on the source convention. Treating it as an ordinary continuous value can distort deltas and forecasts.

### 6MWT — sustained walking performance

The 6-Minute Walk Test records distance over six minutes. It reflects sustained functional walking performance and can be influenced by pacing, rest, assistance, pain and cardiorespiratory factors. It is not a direct measurement of muscle fatigue or aerobic capacity.

A higher 10MWT speed with little change in 6MWT distance may indicate better short-distance performance without a comparable improvement in sustained performance. It could also reflect different test conditions. Ask about rest periods and assistance before proposing a mechanism.

### WISCI-II — walking assistance

The Walking Index for Spinal Cord Injury II ranks walking capacity across 0–20 levels using combinations of physical assistance, braces and walking aids for a defined walking task. It is ordinal. A two-level change at one part of the scale is not necessarily equivalent to a two-level change elsewhere.

WISCI-II and distance answer different questions. Someone may walk farther with the same support, or need less support while covering a similar distance. For modelling, preserve categories and avoid interpreting a numerical difference as a uniform physiological gain.

### SCIM-III — functional independence

The Spinal Cord Independence Measure III has a total score up to 100 covering self-care, respiration and sphincter management, and mobility. A change in the total can arise outside walking. Item or subscale information is needed to attribute the change to a particular activity.

### MAS — resistance to passive movement

The Modified Ashworth Scale grades resistance encountered during passive movement. Its categories include 1+. Resistance can reflect neural and non-neural factors, including tissue properties and joint limitations. MAS is often used in discussions of spasticity, but it does not capture all features of spasticity or establish its cause.

The configured threshold in the rule engine triggers review of a recorded score. A threshold is not a complete examination. Side, muscle group, testing technique and functional impact matter.

### TUG — functional mobility

The Timed Up and Go combines standing from a chair, walking, turning, returning and sitting. Time reflects several tasks. A faster result could arise from a more efficient transfer or turn as well as faster walking. Record the aid and assistance used and distinguish non-completion from an actual timed result.

### Interpreting change

A numerical delta is descriptive. Minimal detectable change concerns measurement error. A clinically important difference concerns a change that matters in a particular context. Thresholds depend on population and protocol. A configured threshold crossing should prompt interpretation alongside patient goals and testing conditions. It cannot establish that an intervention caused the change.

## Biomechanics and sensor interpretation

The gait pipeline processes a single session of timestamped signals. The implementation in `src/gait/telemetry_features.py` applies a fourth-order Butterworth low-pass filter with a default 8 Hz cutoff, estimates sampling frequency when needed, and derives joint excursions and angular velocities. It attempts pressure-based gait segmentation and falls back to knee-angle peaks when necessary.

A gait cycle runs between successive contacts of the same foot. Stance is the portion with that foot in contact with the ground; swing is the advancing portion. Cadence describes steps per minute. The code estimates cadence from mean stride duration using two steps per stride. Pressure contact and knee peaks are different event definitions, so the fallback can shift estimated timing.

The symmetry index is the absolute difference between left and right stance percentages divided by their mean, multiplied by 100. For example, stance values of 60% and 50% yield approximately 18.2%. This is a relative difference in the measured stance percentages. It does not identify the cause or tell us which side needs intervention. The configured 15% threshold is a review trigger.

Range of motion is computed from the maximum minus minimum filtered angle. The current summary averages left and right ROM into a combined value. That can conceal unilateral differences. The code distinguishes robot-actuator and anatomical angle domains, but consumers must preserve that distinction when interpreting the combined fields.

An actuator encoder measures the machine's joint angle. Anatomical joint motion can differ due to alignment, fit and movement between the frame and body. Motor current and torque also cannot independently establish muscle effort. A large device ROM may reflect assistance rather than increased voluntary control.

The fatigue-related feature compares early and late stride rates when enough events exist, otherwise it can use a decline in knee angular velocity. It returns a nonnegative drop. This is a session performance proxy. Changes in assistance, pauses or task conditions can produce the same pattern. A zero can also arise when evidence is insufficient, so it should not be interpreted as proof of no fatigue.

## Safety and clinical hypotheses

`src/clinical/safety_rules.py` evaluates recorded contraindications and flags against a rule catalog and `config/device_limits.yaml`. Some rules block exoskeleton plans when specified conditions are present. Other flags cover matters such as asymmetry, recorded muscle tone, fatigue and actuator conditions.

A contraindication represents a reason the configured workflow should stop or require review. For example, recorded fracture risk, cardiovascular instability or skin breakdown can be relevant to suitability. A missing field is not a negative clinical finding. An absence of alerts cannot establish clearance. The current rule engine does not replace a clinical examination or manufacturer operating instructions.

Higher SCI levels can be associated with autonomic dysreflexia, a potentially serious autonomic response. The software uses level and available blood-pressure information for configured checks. A level-based flag indicates context for vigilance. Suspected symptoms require prompt assessment under the clinical team's protocol. The software cannot diagnose an episode from injury level alone.

`src/clinical/diagnosis_support.py` maps available findings into physiotherapy hypotheses and retrieves relevant research passages. Its name refers to support for reasoning. It does not establish diagnoses. Limited knee excursion, for example, can have several explanations including device settings, restricted joint mobility or the task being performed. The next clinical question is what was observed and under what conditions.

The hardware thresholds of 65 °C and 12 A in the configuration are simulated demo limits. They require manufacturer confirmation before operational use. They cannot certify the existing device as safe.

## Device health and visualization

The maintenance component combines temperature/current margins, error codes and an anomaly score into a prototype health summary. The anomaly model uses bench data. Its score is an engineering heuristic, not a probability of failure or an approved operating limit. Shared device-level readings can appear in multiple joint displays without representing independent joint measurements.

The CWRU bearing dataset provides a separate example of vibration-pattern classification. Performance on bearing data does not establish accuracy on the company's actuators. Validation would require representative device measurements and known fault conditions.

The Unity bridge exports session frames and alert information for visualization. A rendered pose is a representation of supplied data. It is not an independent estimate of anatomical movement. The current Streamlit workflow keeps the old browser viewer out of the visible interface. Unity playback and its final integration should be assessed separately from the export code.

## Evidence retrieval and report generation

The RAG pipeline is an offline, lexical retrieval system. `src/rag/chunk_papers.py` extracts text from available paper sections and abstracts. Long paragraphs are split around a target of 210 words with approximately 35 words of overlap, favoring sentence boundaries where possible. Chunk size is a word-based target, not a fixed model-token count. A passage can exceed the target when a sentence is long.

`src/rag/retriever.py` uses BM25 to rank passages by term relevance. Clinical abbreviations are expanded to improve matching, and condition, year, journal quartile and DOI metadata constrain the eligible set. Evidence type can affect ranking. The default selection limits duplicate papers. This is a local indexed collection, so it cannot discover a paper absent from the corpus.

The language model receives selected chart information and retrieved passages through `src/rag/copilot.py`. The automatic report path builds a query from available patient context, retrieves evidence, then asks the local model to synthesize a draft. A cache or extractive fallback can also supply an output. The language model does not independently browse the web or verify clinical claims.

A DOI passing the citation check means it matches an allowed identifier. It does not prove the associated sentence is supported by that paper. Journal quartile also does not establish study quality for a specific claim. Check the population, intervention, comparator, outcomes, duration and limitations against the passage. A trial showing a group-level improvement after eight weeks cannot establish that this individual will improve after eight weeks.

The primary report function accepts optional gait, forecast, plan and hardware summaries. The dashboard does not necessarily pass every summary into it. A report generated without a component's output cannot claim to have incorporated that component.

## Forecasts and treatment planning

Observed change and future prediction are different outputs. A forecast range depends on a model, its training data or assumptions, and the prediction horizon. An 80% interval is a nominal model interval. Calibration would require checking coverage on appropriate held-out observations.

The earlier forecasting prototype described in team work uses assumed parameters. Its existence in a separate branch does not establish that it is integrated into the current checkout. Verify the branch and data path before presenting forecast values as current functionality.

Patient isolation and validation are separate issues. Processing only one patient's record at inference does not prove a model was trained without cross-patient leakage. Evaluation should keep visits from the same person together where the goal is generalization to unseen patients. A baseline forecast should not use later visits to construct its inputs. A retrospective comparison using follow-up data must be labelled as such.

A ranked therapy option is a candidate for clinician review. Ranking by assumed benefit and constraints does not establish a causal treatment effect. Missing safety or device information should be represented explicitly. The system should avoid presenting an unavailable assessment as clearance.

## Reading the example records

### EXOSTIM_S01

The recorded LEMS values are 24, 30 and 34 across baseline, interim and follow-up. The 6MWT field is 0, 83.5 and 118 m, and WISCI-II is 0, 8 and 16. The recorded 10MWT speed reaches 0.455 m/s at follow-up.

The records show changes across voluntary motor scoring, walking distance and assistance categories. They do not establish that the device caused those changes. Before interpreting the baseline zeros, confirm whether they mean non-completion. Before comparing walking performance, check the assistance, aids and test protocol at each visit. A clinician may also ask about time since injury and concurrent rehabilitation.

### EXOSTIM_S03

The recorded LEMS values are 19, 24 and 24. The 6MWT field is 0, 19 and 19 m, and WISCI-II is 3, 9 and 9. The later recorded values are unchanged for these measures.

This is an observed plateau over the recorded interval. It does not establish permanent cessation of recovery. The interval between assessments, measurement sensitivity, assistance and patient goals can affect interpretation. The rule engine's plateau trigger depends on its configured history requirements, so two equal values alone should not automatically be described as a triggered rule.

### Patient records versus simulated device sessions

The EXOSTIM clinical records do not automatically contain matching 50 Hz device telemetry. The dashboard can show a separately labelled simulated bench session for demonstration. That session must not be attributed to the selected real participant. SIM_P016 is a synthetic example and cannot establish real clinical effectiveness.

## Questions worth discussing with a physiotherapist

**If the patient walks farther but LEMS is unchanged, what might that mean?**  
The activity result improved without a change in the measured strength total. Assistance, coordination, endurance, task familiarity or measurement conditions may differ. Ask which conditions were held constant and which specific functions changed.

**If the robot knee ROM improves, has the patient's knee mobility improved?**  
We can describe a change in device excursion. To infer anatomical mobility or voluntary control, we need corresponding clinical examination or validated anatomical measurements and information about assistance.

**Why might a symmetry alert be misleading?**  
The index summarizes timing differences. A difference may be a compensatory strategy, a consequence of impairment, a sensor artifact or a device-setting effect. Review event detection and the clinical observation before interpreting it as a treatment target.

**Can an increase in WISCI-II be used as a continuous prediction target?**  
It can be modelled, but the ordinal categories do not have equal spacing. A category-aware prediction and evaluation can preserve the meaning better than interpreting every point as an equal gain.

**What would make a paper relevant to this patient?**  
Compare injury characteristics, time since injury, intervention and assistance, dose, outcome measures and follow-up period. A paper on a different population or a device-only outcome may provide context without supporting a specific recommendation.

**What does a normal dashboard mean?**  
It means the supplied values did not trigger the implemented checks. It does not establish clinical clearance, complete data collection or device certification.

**What should be clarified before interpreting a forecast?**  
Ask about the target outcome, time horizon, training population, baseline information, uncertainty and validation. Separate an observed trend from an assumed future range.

## Reference material

- [SCIRE — Walking following spinal cord injury](https://scireproject.com/evidence/lower-limb-and-walking/key-points/)
- [SCIRE — WISCI and WISCI-II](https://scireproject.com/outcome/wisci-and-wisci-ii/)
- [SCIRE — Lower Extremity Motor Score](https://scireproject.com/outcome/lower-extremity-score-lems/)
- [SCIRE — Timed Up and Go](https://scireproject.com/outcome/timed-up-and-go-test-tug/)
- [Shirley Ryan AbilityLab — SCIM](https://www.sralab.org/rehabilitation-measures/spinal-cord-independence-measure)
- [Shirley Ryan AbilityLab — Modified Ashworth Scale](https://www.sralab.org/rehabilitation-measures/ashworth-scale-modified-ashworth-scale)
- [Paralyzed Veterans of America — Autonomic dysreflexia guideline](https://pva.org/wp-content/uploads/2023/01/Autonomic-Dysreflexia-CPG-COMBINED_v2.pdf)

These references provide clinical context. Individual decisions require the complete clinical assessment and applicable device instructions.
