export type SensorHealthStatus = 'Online' | 'Delayed' | 'Offline';

export type MoistureBand = 'dry' | 'optimal' | 'saturated' | 'transition_low' | 'transition_high';

export interface TelemetryReading {
  device_id: string;
  field_id: string;
  timestamp: string; // ISO string
  moisture_10cm: number;
  moisture_30cm: number;
  moisture_60cm: number;
  soil_temperature_c?: number;
  battery_voltage?: number;
}

export interface HourlyMoisturePoint {
  timestamp: string;
  hourLabel: string;
  moisture_10cm: number;
  moisture_30cm: number;
  moisture_60cm: number;
  avgMoisture: number;
}

export interface MoistureDepthInfo {
  depthKey: '10cm' | '30cm' | '60cm';
  label: string;
  layerName: string;
  value: number;
  status: 'dry' | 'optimal' | 'saturated';
  statusLabel: string;
  color: string;
  borderColor: string;
}
