export type WeatherCondition =
  | 'sunny'
  | 'partly_cloudy'
  | 'cloudy'
  | 'rain'
  | 'heavy_rain'
  | 'thunderstorm';

export interface DailyWeatherForecast {
  date: string; // ISO date string (YYYY-MM-DD or full timestamp)
  dayName: string; // e.g. "Today", "Mon", "Tue"
  fullDateFormatted: string; // e.g. "Oct 1, 2026"
  tempHighC: number;
  tempLowC: number;
  precipitationProbabilityPct: number; // 0 - 100
  expectedRainMm: number;
  et0Mm: number; // reference evapotranspiration
  humidityPct: number;
  windSpeedKph?: number;
  condition: WeatherCondition;
  conditionLabel: string;
}

export interface WeatherOutlookSummary {
  fieldId?: string;
  locationName: string;
  currentTempC: number;
  currentCondition: WeatherCondition;
  currentConditionLabel: string;
  sevenDayRainTotalMm: number;
  sevenDayAvgEt0Mm: number;
  forecast: DailyWeatherForecast[];
}
