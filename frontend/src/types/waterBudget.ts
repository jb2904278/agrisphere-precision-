export type PumpEnergyType = 'Grid Electricity' | 'Diesel' | 'Solar';

export type PowerUnit = 'kW' | 'HP';

export interface PumpConfig {
  energyType: PumpEnergyType;
  powerRatingKw: number;
  powerRatingHp: number;
  powerUnit: PowerUnit;
  flowRateM3h: number; // Cubic meters per hour (m³/h)
  tariffPerUnit: number; // $/kWh for Electricity/Solar, or $/L for Diesel
  tariffUnit: '$/kWh' | '$/L';
}

export interface WaterPermitQuota {
  permitNumber: string;
  authorityName: string; // e.g. "Grand River Conservation Authority"
  allocatedQuotaM3: number; // Total permitted seasonal withdrawal
  consumedToDateM3: number; // Water pumped to date
  projectedRemainingM3: number; // Remaining quota allowance
  percentUsed: number; // (consumed / allocated) * 100
  status: 'OPTIMAL' | 'WARNING' | 'CRITICAL';
  cropMaturityDate: string; // ISO date string
  isMatured: boolean;
  seasonStartDate?: string;
  seasonEndDate?: string;
}

export interface PumpingFinancials {
  costPerEvent: number; // Financial cost for current/next irrigation event ($)
  cumulativeSeasonalCost: number; // Total energy expense to date ($)
  totalEnergyConsumedKwh: number; // Cumulative kWh consumed
  totalFuelConsumedLiters?: number; // Cumulative Diesel liters if diesel
  totalPumpRuntimeHours: number; // Cumulative hours pump has run
  costPerM3: number; // Effective $/m³ water pumped
}

export interface PrecisionSavings {
  baselineTraditionalVolumeM3: number; // 25 mm/week calendar schedule
  precisionVolumeM3: number; // Actual precision ET0/moisture-based schedule
  waterSavedM3: number;
  waterSavedPercent: number;
  baselineTraditionalCost: number;
  precisionCost: number;
  dollarSaved: number;
  savingsPercent: number;
}

export interface WaterBudgetSummary {
  fieldId?: string;
  fieldName?: string;
  pumpConfig: PumpConfig;
  permitQuota: WaterPermitQuota;
  financials: PumpingFinancials;
  savings: PrecisionSavings;
  lastUpdated: string;
}
