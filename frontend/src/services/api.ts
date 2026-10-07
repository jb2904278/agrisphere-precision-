import type { FieldDashboardData, FarmOverviewStats } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';
import {
  MOCK_FIELDS_DASHBOARD,
  MOCK_WEATHER_OUTLOOK,
  computeOverviewStats,
  generate24HourPoints,
  computeSensorHealth,
} from './mockData';

export async function fetchFarmerDashboardData(): Promise<{
  fields: FieldDashboardData[];
  weather: WeatherOutlookSummary;
  stats: FarmOverviewStats;
}> {
  try {
    // Attempt to query FastAPI backend if active
    const response = await fetch('/api/v1/fields', { credentials: 'omit' });
    if (response.ok) {
      const backendFields = await response.json();
      if (Array.isArray(backendFields) && backendFields.length > 0) {
        // Map backend fields to dashboard format
        const fields: FieldDashboardData[] = backendFields.map((f, idx) => {
          const matchedMock =
            MOCK_FIELDS_DASHBOARD.find((m) => m.field.field_id === f.field_id) ||
            MOCK_FIELDS_DASHBOARD[idx % MOCK_FIELDS_DASHBOARD.length];
          return {
            field: {
              ...matchedMock.field,
              ...f,
            },
            telemetry: {
              ...matchedMock.telemetry,
              field_id: f.field_id,
            },
            sensorHealth: matchedMock.sensorHealth,
            hourly24hHistory: matchedMock.hourly24hHistory,
            irrigationStatus: matchedMock.irrigationStatus,
          };
        });

        return {
          fields,
          weather: MOCK_WEATHER_OUTLOOK,
          stats: computeOverviewStats(fields),
        };
      }
    }
  } catch {
    // Backend offline or running in mock/demo mode
  }

  // Graceful realistic simulated network latency
  await new Promise((resolve) => setTimeout(resolve, 350));

  return {
    fields: [...MOCK_FIELDS_DASHBOARD],
    weather: { ...MOCK_WEATHER_OUTLOOK },
    stats: computeOverviewStats(MOCK_FIELDS_DASHBOARD),
  };
}

export function simulateLiveTelemetryTick(
  currentData: FieldDashboardData[]
): FieldDashboardData[] {
  return currentData.map((fieldData) => {
    // For online/delayed sensors, add tiny natural live sensor variance
    if (fieldData.sensorHealth.status === 'Offline') {
      return fieldData;
    }

    const variance10 = (Math.random() - 0.5) * 0.4;
    const variance30 = (Math.random() - 0.5) * 0.3;
    const variance60 = (Math.random() - 0.5) * 0.2;

    const m10 = Math.min(100, Math.max(5, +(fieldData.telemetry.moisture_10cm + variance10).toFixed(1)));
    const m30 = Math.min(100, Math.max(5, +(fieldData.telemetry.moisture_30cm + variance30).toFixed(1)));
    const m60 = Math.min(100, Math.max(5, +(fieldData.telemetry.moisture_60cm + variance60).toFixed(1)));

    const updatedTelemetry = {
      ...fieldData.telemetry,
      timestamp: new Date().toISOString(),
      moisture_10cm: m10,
      moisture_30cm: m30,
      moisture_60cm: m60,
    };

    const health = computeSensorHealth(updatedTelemetry.timestamp);

    return {
      ...fieldData,
      telemetry: updatedTelemetry,
      sensorHealth: {
        ...fieldData.sensorHealth,
        status: health.status,
        lastPingAgoFormatted: health.timeAgoText,
        lastPingTimestamp: updatedTelemetry.timestamp,
        minutesSinceLastPing: health.minutesAgo,
      },
      hourly24hHistory: generate24HourPoints(m10, m30, m60),
    };
  });
}
