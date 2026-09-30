import React from 'react';
import type { WeatherOutlookSummary, WeatherCondition } from '../types/weather';
import { Sun, Cloud, CloudRain, CloudSun, CloudLightning, Droplets, Thermometer, Wind } from 'lucide-react';

interface WeatherOutlookCardProps {
  outlook: WeatherOutlookSummary;
}

function getWeatherIcon(condition: WeatherCondition) {
  switch (condition) {
    case 'sunny':
      return <Sun size={26} color="#fbbf24" />;
    case 'partly_cloudy':
      return <CloudSun size={26} color="#38bdf8" />;
    case 'cloudy':
      return <Cloud size={26} color="#94a3b8" />;
    case 'rain':
    case 'heavy_rain':
      return <CloudRain size={26} color="#60a5fa" />;
    case 'thunderstorm':
      return <CloudLightning size={26} color="#a855f7" />;
    default:
      return <Sun size={26} color="#fbbf24" />;
  }
}

export const WeatherOutlookCard: React.FC<WeatherOutlookCardProps> = ({ outlook }) => {
  return (
    <div className="weather-card" data-testid="weather-outlook-card">
      <div className="weather-header">
        <div className="weather-header-left">
          <div className="brand-logo-icon" style={{ background: 'var(--grad-water)' }}>
            <CloudRain size={22} color="#ffffff" />
          </div>
          <div className="weather-title-group">
            <h2 className="weather-title">
              7-Day Ag-Weather & Precipitation Outlook
            </h2>
            <span className="weather-subtitle">
              {outlook.locationName} • Synced with Open-Meteo High-Resolution Grid
            </span>
          </div>
        </div>

        <div className="weather-summary-badges">
          <div className="weather-metric-pill" data-testid="weather-metric-rain-total">
            <Droplets size={14} color="#38bdf8" />
            7-Day Rain: <strong>{outlook.sevenDayRainTotalMm} mm</strong>
          </div>
          <div className="weather-metric-pill" data-testid="weather-metric-et0">
            <Wind size={14} color="#34d399" />
            Avg ET₀: <strong>{outlook.sevenDayAvgEt0Mm} mm/day</strong>
          </div>
          <div className="weather-metric-pill" data-testid="weather-metric-temp">
            <Thermometer size={14} color="#fbbf24" />
            Current: <strong>{outlook.currentTempC}°C</strong>
          </div>
        </div>
      </div>

      <div className="weather-days-grid" data-testid="weather-days-grid">
        {outlook.forecast.map((day, index) => {
          const isToday = index === 0;
          return (
            <div
              key={day.date}
              className={`weather-day-col ${isToday ? 'is-today' : ''}`}
              data-testid={`weather-day-col-${index}`}
            >
              <div className="day-header-name">{day.dayName}</div>
              <div className="day-header-date">{day.fullDateFormatted.split(',')[1] || day.date}</div>

              <div className="weather-icon-wrapper" title={day.conditionLabel}>
                {getWeatherIcon(day.condition)}
              </div>

              <div className="weather-temp-range">
                <span className="temp-high" data-testid={`temp-high-${index}`}>
                  {day.tempHighC}°
                </span>
                <span className="temp-low" data-testid={`temp-low-${index}`}>
                  /{day.tempLowC}°
                </span>
              </div>

              {/* Precipitation Probability Bar */}
              <div
                className="precip-wrapper"
                title={`Rain Probability: ${day.precipitationProbabilityPct}% • Expected: ${day.expectedRainMm} mm`}
              >
                <div className="precip-label-row">
                  <span style={{ display: 'flex', alignItems: 'center', gap: '2px' }}>
                    <Droplets size={11} /> {day.precipitationProbabilityPct}%
                  </span>
                  {day.expectedRainMm > 0 && <span>{day.expectedRainMm}mm</span>}
                </div>
                <div className="precip-bar-track">
                  <div
                    className="precip-bar-fill"
                    style={{ width: `${day.precipitationProbabilityPct}%` }}
                    data-testid={`precip-bar-${index}`}
                  />
                </div>
              </div>

              <div className="et0-tag" title={`Reference Evapotranspiration: ${day.et0Mm} mm/day`}>
                ET₀: {day.et0Mm} mm
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
