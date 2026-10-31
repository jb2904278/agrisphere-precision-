import type {
  TimeRangePreset,
  HistoricalDataPoint,
  FieldHistoricalAnalysisData,
} from '../types/historical';

export function getDaysCountForPreset(preset: TimeRangePreset): number {
  switch (preset) {
    case '7D':
      return 7;
    case '14D':
      return 14;
    case '30D':
      return 30;
    case 'Full Season':
      return 90;
    default:
      return 7;
  }
}

export function generateMockHistoricalData(
  fieldId = 'field-001',
  fieldCapacity = 32.0,
  wiltingPoint = 14.0,
  timeRange: TimeRangePreset = '7D',
  fieldName = 'North Pivot — Corn Alpha',
  cropType = 'corn'
): FieldHistoricalAnalysisData {
  const numDays = getDaysCountForPreset(timeRange);
  const now = new Date();
  const dataPoints: HistoricalDataPoint[] = [];

  let totalWaterApplied = 0;
  let totalRainfall = 0;
  let optimalDaysAvg = 0;
  let optimalDays10 = 0;
  let optimalDays30 = 0;
  let optimalDays60 = 0;

  // Generate a distinct deterministic seed from the fieldId
  const fieldHash = fieldId.split('').reduce((acc, c, idx) => acc + c.charCodeAt(0) * (idx + 1), 0);

  // Field baseline based on crop/soil
  const isSaturatedScenario = cropType.toLowerCase() === 'potato';
  const isDryScenario = cropType.toLowerCase() === 'wheat';

  const optimalTarget = wiltingPoint + (fieldCapacity - wiltingPoint) * 0.65;
  let currentMoisture = isSaturatedScenario
    ? fieldCapacity + 2.5
    : isDryScenario
    ? wiltingPoint + (fieldCapacity - wiltingPoint) * 0.45
    : optimalTarget;

  const rootDepthM = 0.6;
  const irrigInterval = isSaturatedScenario ? 0 : 4;

  for (let i = numDays - 1; i >= 0; i--) {
    const d = new Date(now.getTime() - i * 24 * 60 * 60 * 1000);
    const dateLabel = d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });

    // Distinct rainfall pattern keyed to field hash
    let rainMm = 0;
    if ((i + fieldHash) % 7 === 2) {
      rainMm = +(10.0 + ((fieldHash + i) % 4) * 3.0).toFixed(1);
    } else if ((i + fieldHash) % 11 === 5) {
      rainMm = +(6.0 + ((fieldHash + i) % 3) * 2.5).toFixed(1);
    }

    // Natural soil moisture depletion
    const dryingRate = isDryScenario ? 1.1 : 0.85;
    currentMoisture -= dryingRate;

    if (rainMm > 0) {
      currentMoisture += rainMm * 0.40;
    }

    // Irrigation events: ensures irrigation is clearly visible on AC3
    let irrigationMm = 0;
    if (irrigInterval > 0) {
      // Periodic scheduled watering or threshold trigger
      if (i % irrigInterval === (fieldHash % irrigInterval) && rainMm === 0) {
        irrigationMm = +(16.0 + (fieldHash % 5) * 1.5).toFixed(1);
        currentMoisture += irrigationMm * 0.50;
      } else if (currentMoisture < wiltingPoint + (fieldCapacity - wiltingPoint) * 0.35 && rainMm === 0) {
        irrigationMm = 18.0;
        currentMoisture += irrigationMm * 0.52;
      }
    }

    // Physical bounds clamping
    if (isSaturatedScenario) {
      currentMoisture = Math.min(fieldCapacity + 5.0, Math.max(fieldCapacity - 2.0, currentMoisture));
    } else {
      currentMoisture = Math.min(fieldCapacity + 2.0, Math.max(wiltingPoint - 2.0, currentMoisture));
    }

    // Layered moisture depths
    const m10 = +Math.max(5.0, currentMoisture - 2.0 + ((i + fieldHash) % 3) * 0.3).toFixed(1);
    const m30 = +Math.max(5.0, currentMoisture).toFixed(1);
    const m60 = +Math.max(5.0, currentMoisture + 2.2 - ((i + fieldHash) % 2) * 0.2).toFixed(1);
    const avgMoisture = +((m10 + m30 + m60) / 3).toFixed(1);

    // Soil deficit calculations:
    // 1. Percentage deficit relative to Field Capacity: Math.max(0, FC - moisture_30cm)
    const soilDeficitPct = +Math.max(0, fieldCapacity - m30).toFixed(1);
    // 2. Volumetric root zone water depth deficit in mm: (FC - avgMoisture) * 10 * rootDepth
    const soilDeficitMm = +Math.max(0, (fieldCapacity - avgMoisture) * 10 * rootDepthM).toFixed(1);

    if (avgMoisture >= wiltingPoint && avgMoisture <= fieldCapacity) {
      optimalDaysAvg++;
    }
    if (m10 >= wiltingPoint && m10 <= fieldCapacity) {
      optimalDays10++;
    }
    if (m30 >= wiltingPoint && m30 <= fieldCapacity) {
      optimalDays30++;
    }
    if (m60 >= wiltingPoint && m60 <= fieldCapacity) {
      optimalDays60++;
    }

    totalWaterApplied += irrigationMm;
    totalRainfall += rainMm;

    dataPoints.push({
      timestamp: d.toISOString(),
      dateLabel,
      moisture_10cm: m10,
      moisture_30cm: m30,
      moisture_60cm: m60,
      avg_moisture: avgMoisture,
      rainfall_mm: rainMm,
      irrigation_mm: irrigationMm,
      soil_deficit_mm: soilDeficitMm,
      soil_deficit_pct: soilDeficitPct,
    });
  }

  const roundedTotalWater = +totalWaterApplied.toFixed(1);
  const roundedTotalRain = +totalRainfall.toFixed(1);
  const pctOptimal = numDays > 0 ? +((optimalDaysAvg / numDays) * 100).toFixed(1) : 0;

  return {
    fieldId,
    fieldName,
    cropType,
    fieldCapacity: +fieldCapacity.toFixed(1),
    wiltingPoint: +wiltingPoint.toFixed(1),
    timeRange,
    dataPoints,
    kpis: {
      totalWaterAppliedMm: roundedTotalWater,
      totalRainfallMm: roundedTotalRain,
      daysInOptimalZone: optimalDaysAvg,
      totalDays: numDays,
      percentInOptimalZone: pctOptimal,

    },
  };
}
