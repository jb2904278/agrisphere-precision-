import type { FieldDashboardData, FarmOverviewStats } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';
import type { HourlyMoisturePoint, SensorHealthStatus } from '../types/telemetry';

export function getMoistureStatus(value: number): {
  status: 'dry' | 'optimal' | 'saturated' | 'transition';
  label: string;
  color: string;
  borderColor: string;
  isOptimal: boolean;
} {
  if (value < 18) {
    return {
      status: 'dry',
      label: 'Dry (<18%)',
      color: '#ef4444', // Red
      borderColor: '#ef4444',
      isOptimal: false,
    };
  }
  if (value >= 20 && value <= 35) {
    return {
      status: 'optimal',
      label: 'Optimal (20-35%)',
      color: '#10b981', // Green
      borderColor: '#10b981',
      isOptimal: true,
    };
  }
  if (value > 38) {
    return {
      status: 'saturated',
      label: 'Saturated (>38%)',
      color: '#3b82f6', // Blue
      borderColor: '#3b82f6',
      isOptimal: false,
    };
  }
  if (value >= 18 && value < 20) {
    return {
      status: 'transition',
      label: 'Low (18-20%)',
      color: '#f59e0b', // Amber
      borderColor: '#f59e0b',
      isOptimal: false,
    };
  }
  // 35 < value <= 38
  return {
    status: 'transition',
    label: 'High (35-38%)',
    color: '#06b6d4', // Cyan
    borderColor: '#06b6d4',
    isOptimal: false,
  };
}

export function computeSensorHealth(timestampIso: string): {
  status: SensorHealthStatus;
  minutesAgo: number;
  timeAgoText: string;
} {
  const now = Date.now();
  const timestamp = new Date(timestampIso).getTime();
  const diffMs = Math.max(0, now - timestamp);
  const minutesAgo = Math.floor(diffMs / (1000 * 60));

  let timeAgoText = `${minutesAgo}m ago`;
  if (minutesAgo >= 60) {
    const hours = (minutesAgo / 60).toFixed(1);
    timeAgoText = `${hours}h ago`;
  }
  if (minutesAgo < 1) {
    timeAgoText = 'Just now';
  }

  // Acceptance / Test criteria:
  // Online: fresh reading (<= 60m)
  // Delayed: 1 - 2h (60m - 120m)
  // Offline: older than 2 hours (> 120m)
  if (minutesAgo > 120) {
    return { status: 'Offline', minutesAgo, timeAgoText };
  } else if (minutesAgo > 60) {
    return { status: 'Delayed', minutesAgo, timeAgoText };
  } else {
    return { status: 'Online', minutesAgo, timeAgoText };
  }
}

export function generate24HourPoints(
  base10cm: number,
  base30cm: number,
  base60cm: number
): HourlyMoisturePoint[] {
  const points: HourlyMoisturePoint[] = [];
  const now = new Date();

  for (let i = 23; i >= 0; i--) {
    const d = new Date(now.getTime() - i * 60 * 60 * 1000);
    const hourLabel = `${String(d.getHours()).padStart(2, '0')}:00`;

    // Add realistic diurnal / drying curves
    const diurnalFactor = Math.sin((d.getHours() - 6) * (Math.PI / 12)) * 1.8;
    const gradualDrift = (23 - i) * 0.08;

    const m10 = Math.min(100, Math.max(5, +(base10cm - gradualDrift + diurnalFactor * 1.2).toFixed(1)));
    const m30 = Math.min(100, Math.max(5, +(base30cm - gradualDrift * 0.6 + diurnalFactor * 0.5).toFixed(1)));
    const m60 = Math.min(100, Math.max(5, +(base60cm - gradualDrift * 0.3 + diurnalFactor * 0.2).toFixed(1)));
    const avg = +((m10 + m30 + m60) / 3).toFixed(1);

    points.push({
      timestamp: d.toISOString(),
      hourLabel,
      moisture_10cm: m10,
      moisture_30cm: m30,
      moisture_60cm: m60,
      avgMoisture: avg,
    });
  }

  return points;
}

export const MOCK_WEATHER_OUTLOOK: WeatherOutlookSummary = {
  locationName: 'Cedar Valley Central Plains',
  currentTempC: 23.5,
  currentCondition: 'partly_cloudy',
  currentConditionLabel: 'Partly Cloudy',
  sevenDayRainTotalMm: 18.5,
  sevenDayAvgEt0Mm: 4.8,
  forecast: [
    {
      date: new Date().toISOString().split('T')[0],
      dayName: 'Today',
      fullDateFormatted: 'Today, Oct 1',
      tempHighC: 26,
      tempLowC: 15,
      precipitationProbabilityPct: 15,
      expectedRainMm: 0.0,
      et0Mm: 5.2,
      humidityPct: 48,
      windSpeedKph: 14,
      condition: 'partly_cloudy',
      conditionLabel: 'Partly Cloudy',
    },
    {
      date: new Date(Date.now() + 86400000).toISOString().split('T')[0],
      dayName: 'Tomorrow',
      fullDateFormatted: 'Fri, Oct 2',
      tempHighC: 27,
      tempLowC: 16,
      precipitationProbabilityPct: 40,
      expectedRainMm: 2.5,
      et0Mm: 4.9,
      humidityPct: 58,
      windSpeedKph: 18,
      condition: 'cloudy',
      conditionLabel: 'Overcast & Breezy',
    },
    {
      date: new Date(Date.now() + 86400000 * 2).toISOString().split('T')[0],
      dayName: 'Sat',
      fullDateFormatted: 'Sat, Oct 3',
      tempHighC: 21,
      tempLowC: 13,
      precipitationProbabilityPct: 85,
      expectedRainMm: 11.2,
      et0Mm: 2.8,
      humidityPct: 82,
      windSpeedKph: 24,
      condition: 'rain',
      conditionLabel: 'Moderate Showers',
    },
    {
      date: new Date(Date.now() + 86400000 * 3).toISOString().split('T')[0],
      dayName: 'Sun',
      fullDateFormatted: 'Sun, Oct 4',
      tempHighC: 22,
      tempLowC: 12,
      precipitationProbabilityPct: 60,
      expectedRainMm: 4.8,
      et0Mm: 3.4,
      humidityPct: 74,
      windSpeedKph: 16,
      condition: 'partly_cloudy',
      conditionLabel: 'Scattered Showers',
    },
    {
      date: new Date(Date.now() + 86400000 * 4).toISOString().split('T')[0],
      dayName: 'Mon',
      fullDateFormatted: 'Mon, Oct 5',
      tempHighC: 24,
      tempLowC: 14,
      precipitationProbabilityPct: 10,
      expectedRainMm: 0.0,
      et0Mm: 5.1,
      humidityPct: 52,
      windSpeedKph: 11,
      condition: 'sunny',
      conditionLabel: 'Clear Skies',
    },
    {
      date: new Date(Date.now() + 86400000 * 5).toISOString().split('T')[0],
      dayName: 'Tue',
      fullDateFormatted: 'Tue, Oct 6',
      tempHighC: 28,
      tempLowC: 17,
      precipitationProbabilityPct: 5,
      expectedRainMm: 0.0,
      et0Mm: 5.6,
      humidityPct: 44,
      windSpeedKph: 13,
      condition: 'sunny',
      conditionLabel: 'Warm & Sunny',
    },
    {
      date: new Date(Date.now() + 86400000 * 6).toISOString().split('T')[0],
      dayName: 'Wed',
      fullDateFormatted: 'Wed, Oct 7',
      tempHighC: 25,
      tempLowC: 15,
      precipitationProbabilityPct: 25,
      expectedRainMm: 0.0,
      et0Mm: 4.7,
      humidityPct: 50,
      windSpeedKph: 15,
      condition: 'partly_cloudy',
      conditionLabel: 'Passing Clouds',
    },
  ],
};

export const MOCK_FIELDS_DASHBOARD: FieldDashboardData[] = [
  {
    field: {
      id: 1,
      field_id: 'field-001',
      name: 'North Pivot — Corn Alpha',
      area_hectares: 12.5,
      crop_type: 'corn',
      growth_stage: 'mid_season',
      soil_type: 'loam',
      field_capacity: 32.0,
      wilting_point: 14.0,
      root_depth_m: 0.6,
      mad_depletion_fraction: 0.5,
      irrigation_flow_rate_lph: 25000.0,
      application_efficiency: 0.9,
      is_active: true,
      region: 'North Sector A',
    },
    telemetry: {
      device_id: 'sensor-corn-001',
      field_id: 'field-001',
      timestamp: new Date(Date.now() - 4 * 60 * 1000).toISOString(), // 4 mins ago (Online)
      moisture_10cm: 26.4,
      moisture_30cm: 29.8,
      moisture_60cm: 32.1,
      soil_temperature_c: 19.8,
      battery_voltage: 4.12,
    },
    sensorHealth: {
      status: 'Online',
      lastPingAgoFormatted: '4m ago',
      lastPingTimestamp: new Date(Date.now() - 4 * 60 * 1000).toISOString(),
      minutesSinceLastPing: 4,
      deviceId: 'sensor-corn-001',
      batteryVoltage: 4.12,
      signalStrengthDbm: -68,
    },
    hourly24hHistory: generate24HourPoints(26.4, 29.8, 32.1),
    irrigationStatus: {
      action: 'DO_NOT_IRRIGATE',
      recommendedDepthMm: 0,
      recommendedVolumeLiters: 0,
      pumpRuntimeHours: 0,
      summary: '13.7 mm rain forecast with high confidence. Irrigation suppressed to 0 mm (0 L • Pumps OFF) to prevent waterlogging.',
    },
  },
  {
    field: {
      id: 2,
      field_id: 'field-002',
      name: 'South Ridge — Wheat Field 4',
      area_hectares: 24.0,
      crop_type: 'wheat',
      growth_stage: 'development',
      soil_type: 'sandy_loam',
      field_capacity: 28.0,
      wilting_point: 12.0,
      root_depth_m: 0.8,
      mad_depletion_fraction: 0.55,
      irrigation_flow_rate_lph: 45000.0,
      application_efficiency: 0.88,
      is_active: true,
      region: 'South Sector B',
    },
    telemetry: {
      device_id: 'sensor-wheat-002',
      field_id: 'field-002',
      timestamp: new Date(Date.now() - 75 * 60 * 1000).toISOString(), // 75 mins ago (Delayed)
      moisture_10cm: 15.2,
      moisture_30cm: 17.1,
      moisture_60cm: 22.4,
      soil_temperature_c: 22.1,
      battery_voltage: 3.78,
    },
    sensorHealth: {
      status: 'Delayed',
      lastPingAgoFormatted: '1.3h ago',
      lastPingTimestamp: new Date(Date.now() - 75 * 60 * 1000).toISOString(),
      minutesSinceLastPing: 75,
      deviceId: 'sensor-wheat-002',
      batteryVoltage: 3.78,
      signalStrengthDbm: -82,
    },
    hourly24hHistory: generate24HourPoints(15.2, 17.1, 22.4),
    irrigationStatus: {
      action: 'IRRIGATE',
      recommendedDepthMm: 18.5,
      recommendedVolumeLiters: 444000,
      pumpRuntimeHours: 9.87,
      summary: 'Moisture in dry zone (<18%). Recommended 18.5 mm water application before heat peak.',
    },
  },
  {
    field: {
      id: 3,
      field_id: 'field-003',
      name: 'East Orchard — Tomatoes',
      area_hectares: 4.8,
      crop_type: 'tomato',
      growth_stage: 'mid_season',
      soil_type: 'silt',
      field_capacity: 34.0,
      wilting_point: 15.0,
      root_depth_m: 0.5,
      mad_depletion_fraction: 0.45,
      irrigation_flow_rate_lph: 12000.0,
      application_efficiency: 0.95,
      is_active: true,
      region: 'East Sector C',
    },
    telemetry: {
      device_id: 'sensor-tomato-003',
      field_id: 'field-003',
      timestamp: new Date(Date.now() - 150 * 60 * 1000).toISOString(), // 150 mins ago (>2h -> Offline)
      moisture_10cm: 27.8,
      moisture_30cm: 30.5,
      moisture_60cm: 33.0,
      soil_temperature_c: 20.4,
      battery_voltage: 3.21,
    },
    sensorHealth: {
      status: 'Offline',
      lastPingAgoFormatted: '2.5h ago',
      lastPingTimestamp: new Date(Date.now() - 150 * 60 * 1000).toISOString(),
      minutesSinceLastPing: 150,
      deviceId: 'sensor-tomato-003',
      batteryVoltage: 3.21,
      signalStrengthDbm: -95,
    },
    hourly24hHistory: generate24HourPoints(27.8, 30.5, 33.0),
    irrigationStatus: {
      action: 'DO_NOT_IRRIGATE',
      summary: 'Moisture in optimal range (30.5%). Sensor battery low (3.21V), telemetry check recommended.',
    },
  },
  {
    field: {
      id: 4,
      field_id: 'field-004',
      name: 'Valley Lowland — Potato Bed 2',
      area_hectares: 8.25,
      crop_type: 'potato',
      growth_stage: 'late_season',
      soil_type: 'clay',
      field_capacity: 38.0,
      wilting_point: 18.0,
      root_depth_m: 0.45,
      mad_depletion_fraction: 0.4,
      irrigation_flow_rate_lph: 20000.0,
      application_efficiency: 0.9,
      is_active: true,
      region: 'Valley Sector D',
    },
    telemetry: {
      device_id: 'sensor-potato-004',
      field_id: 'field-004',
      timestamp: new Date(Date.now() - 12 * 60 * 1000).toISOString(), // 12 mins ago (Online)
      moisture_10cm: 39.5,
      moisture_30cm: 41.2,
      moisture_60cm: 43.8,
      soil_temperature_c: 18.2,
      battery_voltage: 4.25,
    },
    sensorHealth: {
      status: 'Online',
      lastPingAgoFormatted: '12m ago',
      lastPingTimestamp: new Date(Date.now() - 12 * 60 * 1000).toISOString(),
      minutesSinceLastPing: 12,
      deviceId: 'sensor-potato-004',
      batteryVoltage: 4.25,
      signalStrengthDbm: -62,
    },
    hourly24hHistory: generate24HourPoints(39.5, 41.2, 43.8),
    irrigationStatus: {
      action: 'DO_NOT_IRRIGATE',
      summary: 'Heavy saturation (>38%). Hold all irrigation to prevent root asphyxiation.',
    },
  },
  {
    field: {
      id: 5,
      field_id: 'field-005',
      name: 'West Field — Soybean Plots',
      area_hectares: 15.0,
      crop_type: 'soybean',
      growth_stage: 'development',
      soil_type: 'loam',
      field_capacity: 32.0,
      wilting_point: 14.0,
      root_depth_m: 0.7,
      mad_depletion_fraction: 0.5,
      irrigation_flow_rate_lph: 30000.0,
      application_efficiency: 0.92,
      is_active: true,
      region: 'West Sector E',
    },
    telemetry: {
      device_id: 'sensor-soybean-005',
      field_id: 'field-005',
      timestamp: new Date(Date.now() - 8 * 60 * 1000).toISOString(), // 8 mins ago (Online)
      moisture_10cm: 23.8,
      moisture_30cm: 26.2,
      moisture_60cm: 29.5,
      soil_temperature_c: 21.0,
      battery_voltage: 4.18,
    },
    sensorHealth: {
      status: 'Online',
      lastPingAgoFormatted: '8m ago',
      lastPingTimestamp: new Date(Date.now() - 8 * 60 * 1000).toISOString(),
      minutesSinceLastPing: 8,
      deviceId: 'sensor-soybean-005',
      batteryVoltage: 4.18,
      signalStrengthDbm: -71,
    },
    hourly24hHistory: generate24HourPoints(23.8, 26.2, 29.5),
    irrigationStatus: {
      action: 'DO_NOT_IRRIGATE',
      summary: 'Moisture in optimal range (26.2%). Forecast indicates Saturday rain.',
    },
  },
];

export function computeOverviewStats(data: FieldDashboardData[]): FarmOverviewStats {
  const totalActiveFields = data.length;
  const totalAcreageHectares = data.reduce((acc, f) => acc + (f.field.area_hectares || 0), 0);
  const avgFarmSoilMoisturePct =
    totalActiveFields > 0
      ? +(data.reduce((acc, f) => acc + f.telemetry.moisture_30cm, 0) / totalActiveFields).toFixed(1)
      : 0;
  const onlineSensorsCount = data.filter((f) => f.sensorHealth.status === 'Online').length;
  const activeIrrigationAlerts = data.filter(
    (f) => f.irrigationStatus?.action === 'IRRIGATE' || f.telemetry.moisture_30cm < 18
  ).length;

  return {
    totalActiveFields,
    totalAcreageHectares: +totalAcreageHectares.toFixed(2),
    avgFarmSoilMoisturePct,
    onlineSensorsCount,
    totalSensorsCount: totalActiveFields,
    rainForecastNext48hMm: 13.7,
    activeIrrigationAlerts,
  };
}
