export type TimeRangePreset = '7D' | '14D' | '30D' | 'Full Season';

export interface HistoricalDataPoint {
  timestamp: string; // ISO 8601 string
  dateLabel: string; // e.g. "Oct 24"
  moisture_10cm: number; // Volumetric %
  moisture_30cm: number; // Volumetric %
  moisture_60cm: number; // Volumetric %
  avg_moisture: number; // Volumetric %
  rainfall_mm: number; // Natural rainfall in mm
  irrigation_mm: number; // Irrigation applied in mm
  soil_deficit_mm: number; // Moisture deficit relative to Field Capacity in mm
  soil_deficit_pct: number; // Soil deficit in percentage points: Math.max(0, FC - moisture_30cm)
}

export interface HistoricalChartSummaryKPIs {
  totalWaterAppliedMm: number;
  totalRainfallMm: number;
  daysInOptimalZone: number;
  totalDays: number;
  percentInOptimalZone: number;
}

export interface FieldHistoricalAnalysisData {
  fieldId: string;
  fieldName: string;
  cropType: string;
  fieldCapacity: number; // FC %
  wiltingPoint: number; // PWP %
  timeRange: TimeRangePreset;
  dataPoints: HistoricalDataPoint[];
  kpis: HistoricalChartSummaryKPIs;
}
