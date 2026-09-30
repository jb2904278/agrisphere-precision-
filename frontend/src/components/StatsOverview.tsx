import React from 'react';
import type { FarmOverviewStats } from '../types/dashboard';
import { Layers, Droplets, Wifi, CloudRain } from 'lucide-react';

interface StatsOverviewProps {
  stats: FarmOverviewStats;
}

export const StatsOverview: React.FC<StatsOverviewProps> = ({ stats }) => {
  return (
    <div className="stats-grid" data-testid="stats-overview-grid">
      <div className="stat-card" data-testid="stat-card-fields">
        <div className="stat-info">
          <span className="stat-label">Active Monitored Fields</span>
          <span className="stat-value">{stats.totalActiveFields} Fields</span>
          <span className="stat-subtext">Total Acreage: {stats.totalAcreageHectares} ha</span>
        </div>
        <div className="stat-icon-wrapper stat-icon-emerald">
          <Layers size={22} />
        </div>
      </div>

      <div className="stat-card" data-testid="stat-card-moisture">
        <div className="stat-info">
          <span className="stat-label">Avg Root-Zone Moisture</span>
          <span className="stat-value">{stats.avgFarmSoilMoisturePct}%</span>
          <span className="stat-subtext" style={{ color: '#10b981' }}>
            ● Farm average (30cm)
          </span>
        </div>
        <div className="stat-icon-wrapper stat-icon-blue">
          <Droplets size={22} />
        </div>
      </div>

      <div className="stat-card" data-testid="stat-card-sensors">
        <div className="stat-info">
          <span className="stat-label">IoT Sensor Network</span>
          <span className="stat-value">
            {stats.onlineSensorsCount}/{stats.totalSensorsCount} Online
          </span>
          <span className="stat-subtext">
            {stats.totalSensorsCount - stats.onlineSensorsCount === 0
              ? 'All probes healthy'
              : `${stats.totalSensorsCount - stats.onlineSensorsCount} need attention`}
          </span>
        </div>
        <div className="stat-icon-wrapper stat-icon-emerald">
          <Wifi size={22} />
        </div>
      </div>

      <div className="stat-card" data-testid="stat-card-rain">
        <div className="stat-info">
          <span className="stat-label">48h Rain Forecast</span>
          <span className="stat-value">{stats.rainForecastNext48hMm} mm</span>
          <span className="stat-subtext">High confidence front</span>
        </div>
        <div className="stat-icon-wrapper stat-icon-blue">
          <CloudRain size={22} />
        </div>
      </div>
    </div>
  );
};
