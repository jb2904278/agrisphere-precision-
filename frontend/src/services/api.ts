import type { FieldDashboardData, FarmOverviewStats } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';
import type { TimeRangePreset, FieldHistoricalAnalysisData } from '../types/historical';
import {
  MOCK_FIELDS_DASHBOARD,
  MOCK_WEATHER_OUTLOOK,
  computeOverviewStats,
  generate24HourPoints,
  computeSensorHealth,
} from './mockData';
import { generateMockHistoricalData } from './mockHistoricalData';

function getAuthHeaders(): Record<string, string> {
  try {
    const raw = localStorage.getItem('naa_auth');
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed?.access_token) {
        return { Authorization: `Bearer ${parsed.access_token}` };
      }
    }
  } catch {
    // ignore malformed localStorage
  }
  return {};
}

export async function fetchFarmerDashboardData(): Promise<{
  fields: FieldDashboardData[];
  weather: WeatherOutlookSummary;
  stats: FarmOverviewStats;
}> {
  try {
    // Attempt to query FastAPI backend if active
    const response = await fetch('/api/v1/fields', {
      credentials: 'omit',
      headers: getAuthHeaders(),
    });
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

export async function fetchFieldHistoricalData(
  fieldId: string,
  timeRange: TimeRangePreset = '7D',
  fallbackFieldInfo?: {
    name?: string;
    field_capacity?: number;
    wilting_point?: number;
    crop_type?: string;
  }
): Promise<FieldHistoricalAnalysisData> {
  try {
    const res = await fetch(`/api/v1/fields/${fieldId}/historical-analysis?range=${encodeURIComponent(timeRange)}`, {
      credentials: 'omit',
      headers: getAuthHeaders(),
    });
    if (res.ok) {
      const data = await res.json();
      return {
        fieldId: data.field_id,
        fieldName: data.field_name,
        cropType: data.crop_type,
        fieldCapacity: data.field_capacity,
        wiltingPoint: data.wilting_point,
        timeRange: data.time_range,
        dataPoints: data.data_points.map((p: any) => ({
          timestamp: p.timestamp,
          dateLabel: p.date_label,
          moisture_10cm: p.moisture_10cm,
          moisture_30cm: p.moisture_30cm,
          moisture_60cm: p.moisture_60cm,
          avg_moisture: p.avg_moisture,
          rainfall_mm: p.rainfall_mm,
          irrigation_mm: p.irrigation_mm,
          soil_deficit_mm: p.soil_deficit_mm,
          soil_deficit_pct: p.soil_deficit_pct ?? Math.max(0, +(data.field_capacity - p.moisture_30cm).toFixed(1)),
        })),
        kpis: {
          totalWaterAppliedMm: data.kpis.total_water_applied_mm,
          totalRainfallMm: data.kpis.total_rainfall_mm,
          daysInOptimalZone: data.kpis.days_in_optimal_zone,
          totalDays: data.kpis.total_days,
          percentInOptimalZone: data.kpis.percent_in_optimal_zone,
        },
      };
    }
  } catch {
    // API unavailable or network error
  }

  // Fallback to client-side deterministic mock historical data
  return generateMockHistoricalData(
    fieldId,
    fallbackFieldInfo?.field_capacity ?? 32.0,
    fallbackFieldInfo?.wilting_point ?? 14.0,
    timeRange,
    fallbackFieldInfo?.name || `Field ${fieldId}`,
    fallbackFieldInfo?.crop_type || 'corn'
  );
}
