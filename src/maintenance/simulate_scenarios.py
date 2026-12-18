from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml


# Find the project root folder (two levels up from src/maintenance/simulate_scenarios.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
LIMITS_PATH = PROJECT_ROOT / "config" / "device_limits.yaml"
SCENARIOS_DIR = PROJECT_ROOT / "data" / "simulated" / "scenarios"
OUTPUT_PATH = SCENARIOS_DIR / "normal.csv"


def load_device_limits(limits_path: Path = LIMITS_PATH) -> dict:
    """Load hardware and clinical safety limits from device_limits.yaml."""
    # Read the YAML file as text and parse it into a Python dictionary
    with limits_path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def make_normal_walk(patient_id: str = "SIM_NORM") -> pd.DataFrame:
    """Generate 10 seconds of 50 Hz normal walking telemetry (500 rows)."""
    # Set up time points for 10 seconds at 50 Hz (0.02 seconds per step, 500 rows total)
    sample_rate_hz = 50
    duration_sec = 10
    n_rows = sample_rate_hz * duration_sec
    dt = 1.0 / sample_rate_hz
    t = np.arange(n_rows) * dt

    # Load safe hardware limits from device_limits.yaml instead of hardcoding magic numbers
    limits = load_device_limits()
    hw_limits = limits["hardware_limits"]
    safe_temp_c = round(float(hw_limits["motor_temp_max_c"]) * 0.6, 2)       # 60% of 65.0 C -> 39.0 C
    safe_current_a = round(float(hw_limits["motor_current_peak_a"]) * 0.4, 2)  # 40% of 12.0 A -> 4.8 A
    safe_error_code = str(hw_limits["safe_error_codes"][0])                    # "NONE"

    # Compute gait phase at 1 stride per second (1 Hz); right leg is half a cycle (pi) behind left
    stride_freq_hz = 1.0
    phase_left = 2.0 * np.pi * stride_freq_hz * t
    phase_right = phase_left - np.pi

    # Create smooth sine-wave hip angles (-13 to +23 deg) and knee angles (0 to 50 deg)
    hip_l = np.round(18.0 * np.sin(phase_left) + 5.0, 2)
    hip_r = np.round(18.0 * np.sin(phase_right) + 5.0, 2)
    knee_l = np.round(25.0 * np.sin(phase_left) + 25.0, 2)
    knee_r = np.round(25.0 * np.sin(phase_right) + 25.0, 2)

    # Calculate left knee angular velocity (deg/s) and acceleration (deg/s^2)
    knee_vel_l = np.round(np.gradient(knee_l, dt), 2)
    knee_acc_l = np.round(np.gradient(knee_vel_l, dt), 2)

    # Generate supporting sensor signals that match cosmos_telemetry.csv
    encoder_ticks = (knee_l * 113.77).astype(int)
    foot_pressure_l = np.round(np.clip(600.0 * np.sin(phase_left), 0.0, None), 1)
    foot_pressure_r = np.round(np.clip(600.0 * np.sin(phase_right), 0.0, None), 1)
    imu_acc_z = np.round(1.0 + 0.1 * np.cos(2.0 * phase_left), 3)
    imu_gyro_y = np.round(45.0 * np.cos(phase_left), 2)
    operating_hours = np.round(120.0 + t / 3600.0, 4)

    # Build row IDs for a single simulated normal-walk session
    telemetry_ids = [f"SIM_NORM_S01_T{i:04d}" for i in range(n_rows)]

    # Assemble the DataFrame using the exact column names and order from cosmos_telemetry.csv
    df = pd.DataFrame(
        {
            "telemetry_id": telemetry_ids,
            "session_id": "SIM_NORM_S01",
            "patient_id": patient_id,
            "timestamp_sec": np.round(t, 2),
            "robot_hip_angle_l_deg": hip_l,
            "robot_hip_angle_r_deg": hip_r,
            "robot_knee_angle_l_deg": knee_l,
            "robot_knee_angle_r_deg": knee_r,
            "calc_knee_ang_vel_deg_s": knee_vel_l,
            "calc_knee_ang_acc_deg_s2": knee_acc_l,
            "motor_current_a": np.full(n_rows, safe_current_a),
            "motor_temp_c": np.full(n_rows, safe_temp_c),
            "measured_motor_torque_nm": np.full(n_rows, 15.0),
            "encoder_ticks": encoder_ticks,
            "foot_pressure_l_n": foot_pressure_l,
            "foot_pressure_r_n": foot_pressure_r,
            "imu_acc_z_g": imu_acc_z,
            "imu_gyro_y_dps": imu_gyro_y,
            "battery_voltage_v": np.full(n_rows, 48.2),
            "operating_hours": operating_hours,
            "error_code": safe_error_code,
            "source_dataset": "cosmos_telemetry_simulated_unverified_v1",
            "provenance": "simulated",
        }
    )

    return df


def make_asymmetry(patient_id: str = "SIM_NORM") -> pd.DataFrame:
    """Copy normal walk and reduce right-leg hip and knee swing amplitude to 78% of left."""
    # Start from an exact copy of normal walk and update session_id and telemetry_id
    df = make_normal_walk(patient_id=patient_id).copy()
    df["session_id"] = "SIM_ASYM_S01"
    df["telemetry_id"] = [f"SIM_ASYM_S01_T{i:04d}" for i in range(len(df))]

    # Scale right hip (centered at 5.0 deg) and right knee (centered at 25.0 deg) swing to 78%
    df["robot_hip_angle_r_deg"] = np.round((df["robot_hip_angle_r_deg"] - 5.0) * 0.78 + 5.0, 2)
    df["robot_knee_angle_r_deg"] = np.round((df["robot_knee_angle_r_deg"] - 25.0) * 0.78 + 25.0, 2)

    return df


def make_fatigue(patient_id: str = "SIM_NORM") -> pd.DataFrame:
    """Copy normal walk and shrink both legs' swing amplitude linearly from 100% to 70%."""
    # Start from an exact copy of normal walk and update session_id and telemetry_id
    df = make_normal_walk(patient_id=patient_id).copy()
    df["session_id"] = "SIM_FATIGUE_S01"
    df["telemetry_id"] = [f"SIM_FATIGUE_S01_T{i:04d}" for i in range(len(df))]

    # Create a linear scale factor from 1.00 at the start to 0.70 at the end (30% drop)
    scale = np.linspace(1.0, 0.70, len(df))

    # Shrink both left and right hip and knee swing amplitudes around their center angles
    df["robot_hip_angle_l_deg"] = np.round((df["robot_hip_angle_l_deg"] - 5.0) * scale + 5.0, 2)
    df["robot_hip_angle_r_deg"] = np.round((df["robot_hip_angle_r_deg"] - 5.0) * scale + 5.0, 2)
    df["robot_knee_angle_l_deg"] = np.round((df["robot_knee_angle_l_deg"] - 25.0) * scale + 25.0, 2)
    df["robot_knee_angle_r_deg"] = np.round((df["robot_knee_angle_r_deg"] - 25.0) * scale + 25.0, 2)

    return df


def make_thermal(patient_id: str = "SIM_NORM") -> pd.DataFrame:
    """Copy normal walk and ramp motor temperature linearly from 39 to 70 C."""
    # Start from an exact copy of normal walk and update session_id and telemetry_id
    df = make_normal_walk(patient_id=patient_id).copy()
    df["session_id"] = "SIM_THERMAL_S01"
    df["telemetry_id"] = [f"SIM_THERMAL_S01_T{i:04d}" for i in range(len(df))]

    # Ramp motor_temp_c linearly from 39.0 C to 70.0 C while leaving motor_current_a unchanged
    df["motor_temp_c"] = np.round(np.linspace(39.0, 70.0, len(df)), 2)

    return df


def compute_asymmetry_pct(df: pd.DataFrame) -> float:
    """Compute |ROM_L - ROM_R| / max(ROM_L, ROM_R) * 100 from knee range of motion."""
    # Measure total left and right knee range of motion (max - min) across the recording
    rom_l = float(df["robot_knee_angle_l_deg"].max() - df["robot_knee_angle_l_deg"].min())
    rom_r = float(df["robot_knee_angle_r_deg"].max() - df["robot_knee_angle_r_deg"].min())

    # Return percentage difference relative to the larger side (0.0 if both are flat)
    max_rom = max(rom_l, rom_r)
    if max_rom == 0.0:
        return 0.0
    return round(abs(rom_l - rom_r) / max_rom * 100.0, 2)


def compute_fatigue_drop_pct(df: pd.DataFrame) -> float:
    """Compare left knee ROM in the first stride (first 50 rows) vs the last stride (last 50 rows)."""
    # Compare the first 1-second stride (50 rows at 50 Hz) with the last 1-second stride
    window = 50
    start_slice = df.iloc[:window]
    end_slice = df.iloc[-window:]

    # Calculate knee range of motion at the start and at the end of the recording
    rom_start = float(start_slice["robot_knee_angle_l_deg"].max() - start_slice["robot_knee_angle_l_deg"].min())
    rom_end = float(end_slice["robot_knee_angle_l_deg"].max() - end_slice["robot_knee_angle_l_deg"].min())

    # Return percentage drop from start to end (0.0 if start ROM is zero)
    if rom_start == 0.0:
        return 0.0
    return round((rom_start - rom_end) / rom_start * 100.0, 2)


def plot_scenario(df: pd.DataFrame, title: str, plot_path: Path, temp_limit_c: float) -> None:
    """Save a two-panel PNG showing joint angles and motor temperature over time."""
    # Create a figure with two stacked plots: joint angles on top, motor temperature below
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True)

    # Plot left and right hip and knee angles over time
    ax1.plot(df["timestamp_sec"], df["robot_hip_angle_l_deg"], label="Hip L (deg)")
    ax1.plot(df["timestamp_sec"], df["robot_hip_angle_r_deg"], label="Hip R (deg)", linestyle="--")
    ax1.plot(df["timestamp_sec"], df["robot_knee_angle_l_deg"], label="Knee L (deg)")
    ax1.plot(df["timestamp_sec"], df["robot_knee_angle_r_deg"], label="Knee R (deg)", linestyle="--")
    ax1.set_ylabel("Angle (deg)")
    ax1.set_title(f"Scenario: {title}")
    ax1.legend(loc="upper right", ncol=2, fontsize=8)
    ax1.grid(True, alpha=0.3)

    # Plot motor temperature and draw a dashed reference line at the YAML max temperature limit
    ax2.plot(df["timestamp_sec"], df["motor_temp_c"], color="tab:red", label="Motor Temp (C)")
    ax2.axhline(temp_limit_c, color="black", linestyle="--", label=f"Max Limit ({temp_limit_c} C)")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Temp (C)")
    ax2.legend(loc="upper left", fontsize=8)
    ax2.grid(True, alpha=0.3)

    # Save the figure and close it to free memory
    fig.tight_layout()
    fig.savefig(plot_path, dpi=120)
    plt.close(fig)


if __name__ == "__main__":
    # Make sure the scenarios output directory exists
    SCENARIOS_DIR.mkdir(parents=True, exist_ok=True)
    temp_limit = float(load_device_limits()["hardware_limits"]["motor_temp_max_c"])

    # Build all four scenarios (normal walk plus the three fault scenarios)
    scenarios = {
        "normal": make_normal_walk(),
        "asymmetry": make_asymmetry(),
        "fatigue": make_fatigue(),
        "thermal": make_thermal(),
    }

    # Save each scenario as a CSV and a PNG plot, then print a short summary
    for name, scenario_df in scenarios.items():
        csv_path = SCENARIOS_DIR / f"{name}.csv"
        png_path = SCENARIOS_DIR / f"{name}.png"
        scenario_df.to_csv(csv_path, index=False)
        plot_scenario(scenario_df, name, png_path, temp_limit)
        print(f"Saved {name}: {len(scenario_df)} rows -> {csv_path.name}, {png_path.name}")
