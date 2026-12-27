# Clinical governance brief

**For Dr. Mina’s review · Phase 1 SCI prototype**

## Intended use

The digital twin summarizes a selected patient’s recorded assessments, session information and available sensor data. It presents rule-based alerts, research references and draft reports for clinical review. Outputs require a licensed clinician’s sign-off before any treatment decision. The system does not establish a diagnosis or authorize exoskeleton use.

## Patient information

The application is intended to load one selected patient’s records at a time. Review the patient ID and assessment stage before interpreting results. Use only approved patient data for demonstrations and share reports only with authorized reviewers. A stage selection can limit assessments; confirm that all other inputs refer to the same time point.

## Reading the output

- **Measured** means recorded source data. Check its original context and completeness.
- **Calculated** means a value derived from input data and the chosen method.
- **Simulated** means synthetic data or a demonstration scenario.
- **Published aggregate** means a summary from research, not a prediction for an individual.

A retrieved DOI identifies a paper. Its presence alone cannot establish that the paper supports a particular claim. Review the source and applicability to the patient. Generated reports and prototype forecasts may contain errors or omit relevant context.

## Limits and review

The configured 65 °C motor temperature and 12 A current thresholds are simulated demo limits pending manufacturer specifications. They must not be used as operational device limits. Missing telemetry and incomplete assessments reduce what can be concluded. A lack of alerts does not establish clinical clearance.

Dr. Mina should review the clinical rule thresholds and sources, handling of missing data, provenance labels, report wording and the proposed use of research evidence. Record approval or requested changes before clinical use. Device specifications and clinical validation remain outstanding.
