-- Unified 9-Table Relational Schema for Cosmos Bionics Digital Twin
-- Enforces provenance tracking (measured | calculated | simulated | published_aggregate)
-- and strict patient-level isolation via patient_id partitioning.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS patient_profiles (
    patient_id TEXT PRIMARY KEY,
    condition TEXT NOT NULL CHECK (condition IN ('stroke', 'sci', 'healthy_control')),
    age INTEGER,
    sex TEXT,
    height_cm REAL,
    weight_kg REAL,
    -- Stroke-specific fields
    stroke_type TEXT,
    affected_side TEXT,
    time_since_onset_days INTEGER,
    -- SCI-specific fields
    injury_level TEXT,
    ais_grade TEXT,
    -- Provenance
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate')),
    license TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS clinical_assessments (
    assessment_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id),
    session_number INTEGER,
    assessment_date TEXT,
    assessment_stage TEXT CHECK (assessment_stage IN ('baseline', 'interim', 'followup', 'single_visit')),
    -- Stroke scores
    fma_le REAL,          -- Fugl-Meyer Lower Extremity (0-34)
    bbs REAL,             -- Berg Balance Scale (0-56)
    mas_score REAL,       -- Modified Ashworth Scale (0-4)
    fac INTEGER,          -- Functional Ambulation Category (0-5)
    -- SCI scores
    lems REAL,            -- Lower Extremity Motor Score (0-50)
    scim_iii REAL,        -- Spinal Cord Independence Measure III (0-100)
    wisci_ii INTEGER,     -- Walking Index for Spinal Cord Injury II (0-20)
    sensory_score REAL,
    -- Shared functional mobility tests
    walk_10m_speed_ms REAL,
    walk_6m_dist_m REAL,
    tug_sec REAL,
    assistance_level TEXT,
    -- Provenance
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate'))
);

CREATE TABLE IF NOT EXISTS rehabilitation_sessions (
    session_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id),
    session_number INTEGER NOT NULL,
    session_date TEXT,
    duration_min REAL,
    therapy_type TEXT,
    dosage_intensity TEXT,
    exo_mode TEXT,
    exo_assist_pct REAL,
    step_count INTEGER,
    mean_speed_ms REAL,
    adverse_events TEXT,
    clinician_notes TEXT,
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate'))
);

CREATE TABLE IF NOT EXISTS gait_measurements (
    gait_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id),
    session_id TEXT REFERENCES rehabilitation_sessions(session_id),
    trial_name TEXT,
    activity TEXT,
    sensor_type TEXT,
    sampling_hz REAL,
    -- Spatiotemporal parameters
    walking_speed_ms REAL,
    cadence_steps_min REAL,
    step_length_l_m REAL,
    step_length_r_m REAL,
    stance_pct_l REAL,
    stance_pct_r REAL,
    symmetry_index REAL,
    -- Anatomical joint ROM (degrees) - distinct from robot joint angles
    hip_rom_deg REAL,
    knee_rom_deg REAL,
    ankle_rom_deg REAL,
    -- Derived kinematics (calculated from joint angles)
    peak_knee_ang_vel_deg_s REAL,
    peak_knee_ang_acc_deg_s2 REAL,
    raw_file_path TEXT,
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate')),
    measurement_protocol TEXT,
    license TEXT
);

CREATE TABLE IF NOT EXISTS exoskeleton_telemetry (
    telemetry_id TEXT PRIMARY KEY,
    session_id TEXT REFERENCES rehabilitation_sessions(session_id),
    patient_id TEXT REFERENCES patient_profiles(patient_id),
    timestamp_sec REAL NOT NULL,
    -- Robot actuator angles (distinct from anatomical angles)
    robot_hip_angle_l_deg REAL,
    robot_hip_angle_r_deg REAL,
    robot_knee_angle_l_deg REAL,
    robot_knee_angle_r_deg REAL,
    -- Actuator electrical & mechanical telemetry
    motor_current_a REAL,
    motor_temp_c REAL,
    measured_motor_torque_nm REAL,
    encoder_ticks INTEGER,
    foot_pressure_l_n REAL,
    foot_pressure_r_n REAL,
    imu_acc_z_g REAL,
    imu_gyro_y_dps REAL,
    battery_voltage_v REAL,
    operating_hours REAL,
    error_code TEXT,
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate'))
);

CREATE TABLE IF NOT EXISTS maintenance_events (
    event_id TEXT PRIMARY KEY,
    device_id TEXT NOT NULL,
    timestamp_sec REAL,
    operating_hours REAL,
    signal_source TEXT,
    vibration_rms REAL,
    motor_current_a REAL,
    motor_temp_c REAL,
    fault_label TEXT NOT NULL,
    severity TEXT CHECK (severity IN ('normal', 'warning', 'critical')),
    maintenance_action TEXT,
    source_dataset TEXT NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('measured', 'calculated', 'simulated', 'published_aggregate'))
);

CREATE TABLE IF NOT EXISTS research_documents (
    uid TEXT PRIMARY KEY,
    doi TEXT,
    pmid TEXT,
    pmcid TEXT,
    title TEXT NOT NULL,
    authors TEXT,
    year INTEGER,
    journal TEXT,
    journal_quartile TEXT CHECK (journal_quartile IN ('Q1', 'Q2', 'guideline_manual')),
    sjr_score REAL,
    domain_focus TEXT,
    evidence_level TEXT,
    citations INTEGER,
    query_tags TEXT,
    fulltext_path TEXT,
    provenance TEXT NOT NULL DEFAULT 'published_aggregate'
);

CREATE TABLE IF NOT EXISTS model_predictions (
    prediction_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id),
    generated_at TEXT NOT NULL,
    model_name TEXT NOT NULL,
    target_metric TEXT NOT NULL,
    horizon_weeks INTEGER,
    predicted_mean REAL,
    ci_lower_80 REAL,
    ci_upper_80 REAL,
    evidence_refs TEXT,
    provenance TEXT NOT NULL DEFAULT 'calculated'
);

CREATE TABLE IF NOT EXISTS doctor_reports (
    report_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patient_profiles(patient_id),
    session_id TEXT REFERENCES rehabilitation_sessions(session_id),
    created_at TEXT NOT NULL,
    summary_text TEXT,
    recommended_plan TEXT,
    clinician_status TEXT CHECK (clinician_status IN ('pending_review', 'approved', 'modified', 'rejected')),
    clinician_notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_assessments_patient ON clinical_assessments(patient_id);
CREATE INDEX IF NOT EXISTS idx_sessions_patient ON rehabilitation_sessions(patient_id);
CREATE INDEX IF NOT EXISTS idx_gait_patient ON gait_measurements(patient_id);
CREATE INDEX IF NOT EXISTS idx_telemetry_session ON exoskeleton_telemetry(session_id);
CREATE INDEX IF NOT EXISTS idx_docs_quartile ON research_documents(journal_quartile);
