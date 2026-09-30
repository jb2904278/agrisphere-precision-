import type { Field } from './field';
import type { TelemetryReading, HourlyMoisturePoint, SensorHealthStatus } from './telemetry';

export interface FieldDashboardData {
  field: Field;
  telemetry: TelemetryReading;
  sensorHealth: {
    status: SensorHealthStatus;
    lastPingAgoFormatted: string;
    lastPingTimestamp: string;
    minutesSinceLastPing: number;
    deviceId: string;
    batteryVoltage: number;
    signalStrengthDbm?: number;
  };
  hourly24hHistory: HourlyMoisturePoint[];
  irrigationStatus?: {
    action: 'IRRIGATE' | 'DO_NOT_IRRIGATE' | 'PENDING';
    recommendedDepthMm?: number;
    recommendedVolumeLiters?: number;
    pumpRuntimeHours?: number;
    summary?: string;
  };
}

export interface FarmOverviewStats {
  totalActiveFields: number;
  totalAcreageHectares: number;
  avgFarmSoilMoisturePct: number;
  onlineSensorsCount: number;
  totalSensorsCount: number;
  rainForecastNext48hMm: number;
  activeIrrigationAlerts: number;
}
