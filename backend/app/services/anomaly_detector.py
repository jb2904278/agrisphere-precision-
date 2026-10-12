"""
Story 11: Sensor Telemetry Anomaly & Hardware Fault Detection Engine.
Sub-Issues:
  - 11.1: Statistical Anomaly Detection Algorithms (Rolling Std Dev & Z-Score)
  - 11.2: Battery Discharge Degradation & Remaining Lifetime Estimator
  - 11.3: Pure-Weather Fallback Water Balance Estimator Integration
  - 11.4: Synthetic Corrupted Telemetry Benchmark Suite
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from typing import List, Optional, Tuple, Dict, Any
import math


# ── Constants & Thresholds ─────────────────────────────────────────────────
BATTERY_CRITICAL_VOLTAGE = 3.20      # Below 3.2V is CRITICAL_BATTERY
BATTERY_DEGRADED_VOLTAGE = 3.50      # Between 3.2V and 3.5V is DEGRADED
BATTERY_NOMINAL_VOLTAGE = 4.20       # Full charge Li-ion/solar buffer
DEFAULT_DISCHARGE_RATE_V_PER_DAY = 0.015  # ~15 mV/day standard IoT soil probe drain

FLATLINE_MIN_SAMPLES = 24            # 24 samples @ 15 min = 6 hours
FLATLINE_STD_TOLERANCE = 1e-4        # Standard deviation below 0.0001 is static/flatline

Z_SCORE_SPIKE_THRESHOLD = 3.5        # |z| > 3.5 is anomalous spike
STEP_JUMP_SPIKE_THRESHOLD = 35.0     # +35% VWC sudden physical jump is anomalous

OSCILLATION_MIN_REVERSALS = 4        # Minimum directional sign changes
OSCILLATION_AMPLITUDE_THRESHOLD = 3.0 # Minimum amplitude swing for oscillation


@dataclass
class AnomalyResult:
    anomaly_type: str                # FLATLINE, SPIKE, RAPID_OSCILLATION, LOW_BATTERY
    severity: str                    # WARNING, CRITICAL
    metric_name: str                 # moisture_10cm, moisture_30cm, moisture_60cm, battery_voltage
    observed_value: float
    expected_baseline: Optional[float] = None
    z_score: Optional[float] = None
    details: str = ""
    troubleshooting_recommendation: str = ""


@dataclass
class BatteryEvaluationResult:
    current_voltage: float
    status: str                      # NORMAL, DEGRADED, CRITICAL_BATTERY
    severity: str                    # OK, WARNING, CRITICAL
    estimated_days_remaining: float
    discharge_rate_v_per_day: float
    is_critical: bool


@dataclass
class SensorHealthAssessment:
    device_id: str
    field_id: str
    timestamp: datetime
    health_index: float              # 0.0 to 100.0%
    status: str                      # HEALTHY, WARNING, ANOMALY_DETECTED, QUARANTINED
    battery_evaluation: BatteryEvaluationResult
    anomalies: List[AnomalyResult] = field(default_factory=list)
    is_quarantined: bool = False
    quarantine_reason: Optional[str] = None
    diagnostic_summary: str = ""


# ── 1. Statistical Anomaly Algorithms (Sub-Issue 11.1) ──────────────────────

def detect_flatline(
    series: List[float],
    min_samples: int = FLATLINE_MIN_SAMPLES,
    tolerance: float = FLATLINE_STD_TOLERANCE,
) -> Tuple[bool, float]:
    """
    Flags sensor flatlines when readings remain static across consecutive samples.
    24 consecutive readings at 15-minute intervals equals 6 hours of frozen readings.
    """
    if len(series) < min_samples:
        return False, 0.0

    recent_window = series[-min_samples:]
    mean_val = sum(recent_window) / len(recent_window)
    variance = sum((x - mean_val) ** 2 for x in recent_window) / len(recent_window)
    std_dev = math.sqrt(variance)

    is_flatline = std_dev <= tolerance
    return is_flatline, round(std_dev, 6)


def compute_z_score(
    value: float,
    baseline_mean: float,
    baseline_std: float,
) -> float:
    """Computes standard Z-Score: z = (x - mu) / sigma."""
    if baseline_std < 1e-6:
        # If baseline has zero variance, any deviation is effectively infinite
        return 0.0 if abs(value - baseline_mean) < 1e-4 else 10.0
    return (value - baseline_mean) / baseline_std


def detect_spike(
    current_value: float,
    recent_history: List[float],
    z_threshold: float = Z_SCORE_SPIKE_THRESHOLD,
    step_jump_threshold: float = STEP_JUMP_SPIKE_THRESHOLD,
    min_history: int = 8,
) -> Tuple[bool, float, float]:
    """
    Detects abnormal spikes using both Z-score against history and physical step-jump.
    Requires at least min_history samples before firing to avoid startup false positives
    caused by natural diurnal variance over very short windows.
    Acceptance Criteria: Z-score filter flags simulated +35% VWC spike in under 100ms.
    """
    if len(recent_history) < min_history:
        return False, 0.0, 0.0

    mean_val = sum(recent_history) / len(recent_history)
    variance = sum((x - mean_val) ** 2 for x in recent_history) / len(recent_history)
    std_dev = math.sqrt(variance)

    z = compute_z_score(current_value, mean_val, std_dev)
    delta = current_value - recent_history[-1]

    # Flag if Z-Score exceeds threshold OR sudden step jump exceeds +35% VWC
    is_spike = abs(z) >= z_threshold or abs(delta) >= step_jump_threshold
    return is_spike, round(z, 2), round(delta, 2)


def detect_rapid_oscillation(
    series: List[float],
    min_reversals: int = OSCILLATION_MIN_REVERSALS,
    amplitude_threshold: float = OSCILLATION_AMPLITUDE_THRESHOLD,
    window_size: int = 12,
) -> Tuple[bool, int]:
    """
    Detects rapid erratic electrical oscillations (frequent direction flips with high amplitude).
    """
    if len(series) < 5:
        return False, 0

    window = series[-window_size:] if len(series) >= window_size else series
    diffs = [window[i] - window[i - 1] for i in range(1, len(window))]

    reversals = 0
    for i in range(1, len(diffs)):
        if (diffs[i] * diffs[i - 1] < 0) and abs(diffs[i]) >= amplitude_threshold:
            reversals += 1

    is_oscillating = reversals >= min_reversals
    return is_oscillating, reversals


# ── 2. Battery Discharge & Lifetime Estimator (Sub-Issue 11.2) ──────────────

def evaluate_battery(
    current_voltage: float,
    voltage_history: Optional[List[Tuple[datetime, float]]] = None,
    cutoff_voltage: float = BATTERY_CRITICAL_VOLTAGE,
) -> BatteryEvaluationResult:
    """
    Calculates battery health status, severity, and linear discharge regression
    to estimate remaining operating days before shutdown.
    """
    discharge_rate = DEFAULT_DISCHARGE_RATE_V_PER_DAY

    # If historical voltage pairs are provided (timestamp, voltage), estimate slope via linear regression
    if voltage_history and len(voltage_history) >= 4:
        first_time, first_v = voltage_history[0]
        last_time, last_v = voltage_history[-1]
        elapsed_days = (last_time - first_time).total_seconds() / 86400.0

        if elapsed_days >= 0.25 and first_v > last_v:
            measured_rate = (first_v - last_v) / elapsed_days
            if measured_rate > 0.001:
                discharge_rate = measured_rate

    # Calculate days remaining until cutoff
    voltage_headroom = max(0.0, current_voltage - cutoff_voltage)
    estimated_days = round(voltage_headroom / discharge_rate, 1) if discharge_rate > 0 else 999.0

    # Determine status & severity
    if current_voltage < BATTERY_CRITICAL_VOLTAGE:
        status = "CRITICAL_BATTERY"
        severity = "CRITICAL"
        is_critical = True
        estimated_days = 0.0
    elif current_voltage < BATTERY_DEGRADED_VOLTAGE:
        status = "DEGRADED"
        severity = "WARNING"
        is_critical = False
    else:
        status = "NORMAL"
        severity = "OK"
        is_critical = False

    return BatteryEvaluationResult(
        current_voltage=round(current_voltage, 2),
        status=status,
        severity=severity,
        estimated_days_remaining=estimated_days,
        discharge_rate_v_per_day=round(discharge_rate, 4),
        is_critical=is_critical,
    )


# ── 3. Sensor Health Index & Troubleshooting Guidance (Sub-Issue 11.2 & 11.3)

def generate_troubleshooting_recommendation(anomaly_type: str, metric_name: str) -> str:
    """Provides actionable physical troubleshooting steps for field technicians."""
    if anomaly_type == "FLATLINE":
        return f"{metric_name} reading has remained static for > 6 hours. Check probe physical seating and soil contact. Recalibrate probe if soil has pulled away."
    elif anomaly_type == "SPIKE":
        return f"Abnormal {metric_name} spike detected. Inspect probe cable connection and electrical grounding for moisture ingress or transient short."
    elif anomaly_type == "LOW_BATTERY":
        return "Battery voltage is below critical threshold (< 3.2V). Replace or recharge probe battery immediately to prevent hardware blackout."
    elif anomaly_type == "RAPID_OSCILLATION":
        return f"Rapid erratic oscillation detected in {metric_name}. Inspect probe dielectric sensor electronics for hardware failure."
    return "Perform general sensor inspection and verify wireless telemetry reception."


def compute_health_index(anomalies: List[AnomalyResult], battery_result: BatteryEvaluationResult) -> float:
    """
    Computes Sensor Health Index on a 0 to 100% scale.
    Penalties are applied per detected fault.
    """
    score = 100.0

    # Battery penalties
    if battery_result.status == "CRITICAL_BATTERY":
        score -= 40.0
    elif battery_result.status == "DEGRADED":
        score -= 15.0

    # Anomaly penalties
    for a in anomalies:
        if a.anomaly_type == "FLATLINE":
            score -= 35.0
        elif a.anomaly_type == "SPIKE":
            score -= 25.0
        elif a.anomaly_type == "RAPID_OSCILLATION":
            score -= 20.0
        elif a.anomaly_type == "LOW_BATTERY":
            score -= 10.0  # Already counted above

    return max(0.0, min(100.0, round(score, 1)))


# ── 4. Main Telemetry Assessment Pipeline ──────────────────────────────────

def assess_telemetry_reading(
    device_id: str,
    field_id: str,
    current_reading: Dict[str, Any],
    recent_history: Optional[List[Dict[str, Any]]] = None,
    voltage_history: Optional[List[Tuple[datetime, float]]] = None,
) -> SensorHealthAssessment:
    """
    Full automated assessment of a telemetry packet:
      1. Evaluates battery voltage and lifetime.
      2. Checks for flatlines across all depths.
      3. Checks for spikes across all depths.
      4. Checks for rapid oscillations.
      5. Calculates sensor health index.
      6. Formulates quarantine decisions and diagnostic recommendations.
    """
    history = recent_history or []
    timestamp = current_reading.get("timestamp") or datetime.now(timezone.utc)
    anomalies: List[AnomalyResult] = []

    # 1. Battery Check
    voltage = float(current_reading.get("battery_voltage", 3.7))
    battery_res = evaluate_battery(voltage, voltage_history)
    if battery_res.is_critical:
        anomalies.append(AnomalyResult(
            anomaly_type="LOW_BATTERY",
            severity="CRITICAL",
            metric_name="battery_voltage",
            observed_value=voltage,
            expected_baseline=3.7,
            details=f"Battery voltage {voltage}V is below critical cutoff (<3.2V)",
            troubleshooting_recommendation=generate_troubleshooting_recommendation("LOW_BATTERY", "battery_voltage"),
        ))

    # 2. Depth Metrics Checks (10cm, 30cm, 60cm)
    depth_keys = ["moisture_10cm", "moisture_30cm", "moisture_60cm"]

    for key in depth_keys:
        curr_val = float(current_reading.get(key, 0.0))
        hist_vals = [float(h.get(key, 0.0)) for h in history]

        # Flatline detection
        series_with_current = hist_vals + [curr_val]
        is_flat, std_dev = detect_flatline(series_with_current)
        if is_flat:
            anomalies.append(AnomalyResult(
                anomaly_type="FLATLINE",
                severity="CRITICAL",
                metric_name=key,
                observed_value=curr_val,
                expected_baseline=None,
                details=f"Static reading across {len(series_with_current[-FLATLINE_MIN_SAMPLES:])} samples (std dev: {std_dev})",
                troubleshooting_recommendation=generate_troubleshooting_recommendation("FLATLINE", key),
            ))

        # Spike detection
        if hist_vals:
            is_spike, z, delta = detect_spike(curr_val, hist_vals)
            if is_spike:
                anomalies.append(AnomalyResult(
                    anomaly_type="SPIKE",
                    severity="WARNING" if abs(z) < 5.0 else "CRITICAL",
                    metric_name=key,
                    observed_value=curr_val,
                    expected_baseline=round(sum(hist_vals) / len(hist_vals), 2),
                    z_score=z,
                    details=f"Z-score {z} (jump of {delta:+}%) exceeds threshold",
                    troubleshooting_recommendation=generate_troubleshooting_recommendation("SPIKE", key),
                ))

        # Rapid oscillation detection
        is_osc, reversals = detect_rapid_oscillation(series_with_current)
        if is_osc:
            anomalies.append(AnomalyResult(
                anomaly_type="RAPID_OSCILLATION",
                severity="WARNING",
                metric_name=key,
                observed_value=curr_val,
                details=f"Detected {reversals} directional slope reversals over sliding window",
                troubleshooting_recommendation=generate_troubleshooting_recommendation("RAPID_OSCILLATION", key),
            ))

    # 3. Overall Health & Quarantine Assessment
    health_idx = compute_health_index(anomalies, battery_res)

    has_critical = any(a.severity == "CRITICAL" for a in anomalies)
    should_quarantine = has_critical or health_idx < 50.0

    if should_quarantine:
        status_label = "QUARANTINED"
        quarantine_reasons = [f"{a.anomaly_type} on {a.metric_name}" for a in anomalies]
        quarantine_reason_str = ", ".join(quarantine_reasons) if quarantine_reasons else "Low Health Index"
    elif anomalies:
        status_label = "ANOMALY_DETECTED"
        quarantine_reason_str = None
    else:
        status_label = "HEALTHY"
        quarantine_reason_str = None

    # Diagnostic summary
    if anomalies:
        diag = f"Detected {len(anomalies)} anomaly event(s). Primary issue: {anomalies[0].details}. Recommendation: {anomalies[0].troubleshooting_recommendation}"
    else:
        diag = f"All sensor probes operating within normal physical parameters. Battery: {battery_res.current_voltage}V ({battery_res.estimated_days_remaining} days remaining)."

    return SensorHealthAssessment(
        device_id=device_id,
        field_id=field_id,
        timestamp=timestamp,
        health_index=health_idx,
        status=status_label,
        battery_evaluation=battery_res,
        anomalies=anomalies,
        is_quarantined=should_quarantine,
        quarantine_reason=quarantine_reason_str,
        diagnostic_summary=diag,
    )
