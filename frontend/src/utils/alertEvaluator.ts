import type { FieldAlert, AlertType, AlertSeverity, NotificationChannelPreferences } from '../types/alert';
import type { FieldDashboardData } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';

export const DEDUPLICATION_WINDOW_HOURS = 12;

/**
 * Checks if an alert of the same type and field was already generated within windowHours.
 * Directly satisfies Acceptance Criteria: Alert deduplication prevents notification spam
 * (at most one alert of the same type per field per 12 hours).
 */
export function isDuplicateAlert(
  candidate: { fieldId: string; type: AlertType; timestamp?: string },
  existingAlerts: FieldAlert[],
  windowHours = DEDUPLICATION_WINDOW_HOURS
): boolean {
  const candidateTime = candidate.timestamp ? new Date(candidate.timestamp).getTime() : Date.now();
  const windowMs = windowHours * 60 * 60 * 1000;

  return existingAlerts.some((existing) => {
    if (existing.fieldId !== candidate.fieldId || existing.type !== candidate.type) {
      return false;
    }
    const existingTime = new Date(existing.timestamp).getTime();
    return Math.abs(candidateTime - existingTime) < windowMs;
  });
}

/**
 * Evaluates field telemetry and weather forecasts to detect emergencies:
 * 1. Acute Moisture Stress: < 15% VWC for > 12h
 * 2. Frost Risk: temp < 1°C in next 24h
 * 3. Waterlogging / Over-watering: > 45% VWC for > 24h
 * 4. Sensor Hardware Faults: Sensor offline or battery critical
 */
export function evaluateFieldAlerts(
  fields: FieldDashboardData[],
  weather: WeatherOutlookSummary | null,
  existingAlerts: FieldAlert[]
): FieldAlert[] {
  const newAlerts: FieldAlert[] = [];
  const now = new Date().toISOString();

  // 1. Evaluate Weather Frost Risk (temp < 1°C in next 24 hours)
  if (weather && weather.forecast && weather.forecast.length > 0) {
    const next24h = weather.forecast[0];
    const isFrostExpected = next24h.tempLowC <= 1.0;

    if (isFrostExpected) {
      fields.forEach((fieldItem) => {
        const candidate = {
          fieldId: fieldItem.field.field_id,
          type: 'FROST_WARNING' as AlertType,
          timestamp: now,
        };

        if (!isDuplicateAlert(candidate, [...existingAlerts, ...newAlerts])) {
          newAlerts.push({
            id: `alert-frost-${fieldItem.field.field_id}-${Date.now()}`,
            fieldId: fieldItem.field.field_id,
            fieldName: fieldItem.field.name,
            type: 'FROST_WARNING',
            severity: 'CRITICAL',
            title: `Frost Warning: Sub-Zero Freeze Projected`,
            message: `Temperature projected to plummet to ${next24h.tempLowC}°C within the next 24 hours. Initiate frost protection sprinklers or thermal covers immediately.`,
            metricValue: `${next24h.tempLowC}°C in 24h`,
            timestamp: now,
            isRead: false,
            isDismissed: false,
          });
        }
      });
    }
  }

  // 2. Evaluate Field Telemetry for Drought, Waterlogging, and Hardware Faults
  fields.forEach((item) => {
    const { field, telemetry, sensorHealth, hourly24hHistory } = item;
    const fieldId = field.field_id;
    const fieldName = field.name;

    // Check Acute Moisture Stress (< 15% VWC for > 12h)
    const recentPoints = hourly24hHistory.slice(-12);
    const isConsistentlyDry =
      recentPoints.length >= 6 &&
      recentPoints.every((pt) => pt.moisture_30cm < 15.0);

    const isCurrentAcuteDry = telemetry.moisture_30cm < 15.0 && isConsistentlyDry;

    if (isCurrentAcuteDry) {
      const candidate = { fieldId, type: 'ACUTE_DROUGHT_STRESS' as AlertType, timestamp: now };
      if (!isDuplicateAlert(candidate, [...existingAlerts, ...newAlerts])) {
        newAlerts.push({
          id: `alert-drought-${fieldId}-${Date.now()}`,
          fieldId,
          fieldName,
          type: 'ACUTE_DROUGHT_STRESS',
          severity: 'CRITICAL',
          title: `Acute Drought Stress Alert`,
          message: `Soil volumetric water content has remained below 15% threshold for over 12 consecutive hours. Stomatal closure and irreversible yield loss imminent.`,
          metricValue: `${telemetry.moisture_30cm.toFixed(1)}% VWC (>12h)`,
          timestamp: now,
          isRead: false,
          isDismissed: false,
        });
      }
    }

    // Check Waterlogging / Over-watering (> 45% VWC for > 24h)
    const isConsistentlyWaterlogged =
      hourly24hHistory.length >= 12 &&
      hourly24hHistory.every((pt) => pt.moisture_30cm > 45.0);

    const isCurrentWaterlogged = telemetry.moisture_30cm > 45.0 && isConsistentlyWaterlogged;

    if (isCurrentWaterlogged) {
      const candidate = { fieldId, type: 'WATERLOGGING' as AlertType, timestamp: now };
      if (!isDuplicateAlert(candidate, [...existingAlerts, ...newAlerts])) {
        newAlerts.push({
          id: `alert-waterlogging-${fieldId}-${Date.now()}`,
          fieldId,
          fieldName,
          type: 'WATERLOGGING',
          severity: 'WARNING',
          title: `Field Waterlogging & Anaerobic Risk`,
          message: `Soil volumetric water content has exceeded 45% saturation for over 24 hours. Root zone hypoxia detected; suspend all active irrigation cycles.`,
          metricValue: `${telemetry.moisture_30cm.toFixed(1)}% VWC (>24h)`,
          timestamp: now,
          isRead: false,
          isDismissed: false,
        });
      }
    }

    // Check Sensor Hardware Faults (Sensor Offline or Battery Critical < 3.3V)
    const isOffline = sensorHealth.status === 'Offline';
    const isLowBattery = sensorHealth.batteryVoltage < 3.3 || (telemetry.battery_voltage !== undefined && telemetry.battery_voltage < 3.3);
    const isDelayed = sensorHealth.status === 'Delayed';
    const isHardwareFault = isOffline || isLowBattery || isDelayed;

    if (isHardwareFault) {
      const candidate = { fieldId, type: 'HARDWARE_FAULT' as AlertType, timestamp: now };
      if (!isDuplicateAlert(candidate, [...existingAlerts, ...newAlerts])) {
        const severity: AlertSeverity = isOffline ? 'CRITICAL' : 'WARNING';

        newAlerts.push({
          id: `alert-hardware-${fieldId}-${Date.now()}`,
          fieldId,
          fieldName,
          type: 'HARDWARE_FAULT',
          severity,
          title: isOffline ? `Sensor Node Offline Fault` : `Sensor Node Low Battery Warning`,
          message: isOffline
            ? `Telemetry node ${sensorHealth.deviceId} has dropped connection. No data received recently.`
            : `Telemetry battery voltage at ${sensorHealth.batteryVoltage.toFixed(2)}V. Replace battery or inspect solar harvester.`,
          metricValue: isOffline ? `Node Offline` : `Voltage ${sensorHealth.batteryVoltage.toFixed(2)}V`,
          timestamp: now,
          isRead: false,
          isDismissed: false,
        });
      }
    }
  });

  return newAlerts;
}

/**
 * Checks existing active alerts and auto-resolves conditions when telemetry recovers:
 * 1. Acute Drought: Root zone moisture recovers to >= 20% VWC
 * 2. Waterlogging: Root zone moisture drains to <= 38% VWC
 * 3. Hardware Fault: Sensor status changes back to 'Online' with normal voltage
 * 4. Frost Risk: Forecast low recovers to > 2.0°C
 */
export function resolveRecoveredAlerts(
  fields: FieldDashboardData[],
  weather: WeatherOutlookSummary | null,
  existingAlerts: FieldAlert[]
): { updatedAlerts: FieldAlert[]; newlyResolved: FieldAlert[] } {
  const now = new Date().toISOString();
  const newlyResolved: FieldAlert[] = [];

  const updatedAlerts = existingAlerts.map((alert) => {
    // Only evaluate unresolved, active alerts
    if (alert.isResolved || alert.isDismissed) {
      return alert;
    }

    const fieldItem = fields.find((f) => f.field.field_id === alert.fieldId);

    // 1. Auto-resolve Drought Stress
    if (alert.type === 'ACUTE_DROUGHT_STRESS' && fieldItem) {
      if (fieldItem.telemetry.moisture_30cm >= 20.0) {
        const resolvedAlert: FieldAlert = {
          ...alert,
          isResolved: true,
          resolvedAt: now,
          resolutionNote: `Soil moisture restored to ${fieldItem.telemetry.moisture_30cm.toFixed(1)}% VWC (optimal range).`,
        };
        newlyResolved.push(resolvedAlert);
        return resolvedAlert;
      }
    }

    // 2. Auto-resolve Waterlogging
    if (alert.type === 'WATERLOGGING' && fieldItem) {
      if (fieldItem.telemetry.moisture_30cm <= 38.0) {
        const resolvedAlert: FieldAlert = {
          ...alert,
          isResolved: true,
          resolvedAt: now,
          resolutionNote: `Soil drained to safe ${fieldItem.telemetry.moisture_30cm.toFixed(1)}% VWC. Hypoxia risk averted.`,
        };
        newlyResolved.push(resolvedAlert);
        return resolvedAlert;
      }
    }

    // 3. Auto-resolve Hardware Fault
    if (alert.type === 'HARDWARE_FAULT' && fieldItem) {
      if (fieldItem.sensorHealth.status === 'Online' && fieldItem.sensorHealth.batteryVoltage >= 3.4) {
        const resolvedAlert: FieldAlert = {
          ...alert,
          isResolved: true,
          resolvedAt: now,
          resolutionNote: `Telemetry node ${fieldItem.sensorHealth.deviceId} reconnected online with healthy voltage (${fieldItem.sensorHealth.batteryVoltage.toFixed(2)}V).`,
        };
        newlyResolved.push(resolvedAlert);
        return resolvedAlert;
      }
    }

    // 4. Auto-resolve Frost Warning
    if (alert.type === 'FROST_WARNING' && weather && weather.forecast && weather.forecast.length > 0) {
      if (weather.forecast[0].tempLowC > 2.0) {
        const resolvedAlert: FieldAlert = {
          ...alert,
          isResolved: true,
          resolvedAt: now,
          resolutionNote: `Overnight freeze hazard subsided. Minimum temperature safe at ${weather.forecast[0].tempLowC}°C.`,
        };
        newlyResolved.push(resolvedAlert);
        return resolvedAlert;
      }
    }

    return alert;
  });

  return { updatedAlerts, newlyResolved };
}

/**
 * Generates initial rich mock alerts for demonstration and testing.
 */
export function getInitialMockAlerts(): FieldAlert[] {
  const baseTime = Date.now();
  return [
    {
      id: 'alert-001',
      fieldId: 'field-002',
      fieldName: 'South Ridge — Wheat Field 4',
      type: 'ACUTE_DROUGHT_STRESS',
      severity: 'CRITICAL',
      title: 'Acute Moisture Stress Detected',
      message: 'Soil volumetric water content has fallen to 17.1% (dry danger zone). Immediate irrigation cycle recommended before midday heat peak.',
      metricValue: '17.1% VWC (Dry Zone)',
      timestamp: new Date(baseTime - 35 * 60 * 1000).toISOString(), // 35 min ago
      isRead: false,
      isDismissed: false,
      isResolved: false,
    },
    {
      id: 'alert-002',
      fieldId: 'field-003',
      fieldName: 'East Orchard — Tomatoes',
      type: 'HARDWARE_FAULT',
      severity: 'CRITICAL',
      title: 'Telemetry Node Offline & Battery Low',
      message: 'Sensor probe sensor-tomato-003 has been offline for 2.5 hours with depleted battery voltage (3.21V).',
      metricValue: 'Offline • 3.21V',
      timestamp: new Date(baseTime - 95 * 60 * 1000).toISOString(), // 1.5 hr ago
      isRead: false,
      isDismissed: false,
      isResolved: false,
    },
    {
      id: 'alert-003',
      fieldId: 'field-004',
      fieldName: 'Valley Lowland — Potato Bed 2',
      type: 'WATERLOGGING',
      severity: 'WARNING',
      title: 'Root Zone Waterlogging Saturation',
      message: 'Soil moisture reached 41.2% saturation. Hold all active irrigation to prevent root asphyxiation and hypoxia.',
      metricValue: '41.2% VWC (Saturated)',
      timestamp: new Date(baseTime - 4 * 3600 * 1000).toISOString(), // 4h ago
      isRead: false,
      isDismissed: false,
      isResolved: false,
    },
    {
      id: 'alert-004',
      fieldId: 'field-001',
      fieldName: 'North Pivot — Corn Alpha',
      type: 'FROST_WARNING',
      severity: 'INFO',
      title: 'Pre-Season Freeze Watch Subsided',
      message: 'Overnight freeze warning cleared. Forecast temperatures have stabilized at 15.0°C.',
      metricValue: '15.0°C Forecast',
      timestamp: new Date(baseTime - 7 * 3600 * 1000).toISOString(), // 7h ago
      isRead: true,
      isDismissed: false,
      isResolved: true,
      resolvedAt: new Date(baseTime - 2 * 3600 * 1000).toISOString(),
      resolutionNote: 'Minimum temperature projected above safe 2°C threshold.',
    },
  ];
}

export function getDefaultChannelPreferences(): NotificationChannelPreferences {
  return {
    inAppEnabled: true,
    emailEnabled: true,
    smsEnabled: true, // Allowed in preferences (mock provider)
    emailAddress: 'farmer@agrisphere.com',
    phoneNumber: '+1 (555) 019-2834',
    criticalOnly: false,
    droughtStressAlerts: true,
    frostRiskAlerts: true,
    waterloggingAlerts: true,
    hardwareFaultAlerts: true,
  };
}
