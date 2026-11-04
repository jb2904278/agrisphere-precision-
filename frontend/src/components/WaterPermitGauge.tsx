import React from 'react';
import type { WaterPermitQuota } from '../types/waterBudget';
import { calculatePermitQuotaStatus } from '../utils/waterBudgetCalculations';
import { ShieldCheck, AlertTriangle, AlertOctagon, Settings, FileSpreadsheet } from 'lucide-react';

interface WaterPermitGaugeProps {
  quota: WaterPermitQuota;
  onOpenConfig?: () => void;
  onExportReport?: () => void;
}

export const WaterPermitGauge: React.FC<WaterPermitGaugeProps> = ({
  quota,
  onOpenConfig,
  onExportReport,
}) => {
  const { percentUsed, projectedRemainingM3, statusColor, isOver75Percent, isOver85Percent } =
    calculatePermitQuotaStatus(quota.consumedToDateM3, quota.allocatedQuotaM3);

  // SVG Radial Gauge geometry
  const size = 180;
  const strokeWidth = 14;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  // Arc angle: 240 degrees sweep (-210deg to +30deg)
  const maxAngle = 240;
  const arcLength = (maxAngle / 360) * circumference;
  const clampedPercent = Math.min(100, Math.max(0, percentUsed));
  const strokeDashoffset = arcLength - (clampedPercent / 100) * arcLength;

  return (
    <div className="water-permit-gauge-card" data-testid="water-permit-gauge">
      {/* Card Header */}
      <div className="permit-gauge-header">
        <div className="permit-header-left">
          <div className="permit-badge-icon" style={{ backgroundColor: `${statusColor}20` }}>
            {isOver85Percent ? (
              <AlertOctagon size={20} color={statusColor} />
            ) : isOver75Percent ? (
              <AlertTriangle size={20} color={statusColor} />
            ) : (
              <ShieldCheck size={20} color={statusColor} />
            )}
          </div>
          <div>
            <h3 className="permit-title">Seasonal Water Permit Quota</h3>
            <div className="permit-subtitle">
              {quota.authorityName} • Permit #{quota.permitNumber}
            </div>
          </div>
        </div>

        <div className="permit-header-actions">
          {onExportReport && (
            <button
              type="button"
              className="btn-icon-subtle"
              onClick={onExportReport}
              title="Export seasonal compliance report (CSV)"
              data-testid="export-compliance-btn"
            >
              <FileSpreadsheet size={15} />
              <span>Report</span>
            </button>
          )}
          {onOpenConfig && (
            <button
              type="button"
              className="btn-icon-subtle"
              onClick={onOpenConfig}
              title="Configure pump & tariff specifications"
              data-testid="open-pump-config-btn"
            >
              <Settings size={15} />
              <span>Configure</span>
            </button>
          )}
        </div>
      </div>

      {/* Critical Warning Alert: Exceeds 85% of permit quota before crop maturity */}
      {isOver85Percent && !quota.isMatured && (
        <div className="quota-warning-banner" data-testid="quota-warning-alert">
          <AlertOctagon size={18} className="warning-icon text-rose-500" />
          <div className="warning-content">
            <span className="warning-title">Conservation Authority Quota Alert!</span>
            <span className="warning-desc">
              Seasonal consumption has reached <strong>{percentUsed}%</strong> of allocated quota before crop maturity ({quota.cropMaturityDate}). Reduce application volume to avoid statutory extraction fines.
            </span>
          </div>
        </div>
      )}

      {/* Main Gauge Body */}
      <div className="permit-gauge-body">
        {/* Semi-Circular SVG Progress Gauge */}
        <div className="gauge-svg-container">
          <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="gauge-svg">
            <defs>
              <linearGradient id="gaugeBgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                <stop offset="0%" stopColor="rgba(255, 255, 255, 0.08)" />
                <stop offset="100%" stopColor="rgba(255, 255, 255, 0.03)" />
              </linearGradient>
            </defs>

            {/* Background Arc */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="url(#gaugeBgGrad)"
              strokeWidth={strokeWidth}
              strokeDasharray={`${arcLength} ${circumference}`}
              strokeLinecap="round"
              transform={`rotate(150 ${size / 2} ${size / 2})`}
            />

            {/* Active Consumption Arc */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke={statusColor}
              strokeWidth={strokeWidth}
              strokeDasharray={`${arcLength} ${circumference}`}
              strokeDashoffset={strokeDashoffset}
              strokeLinecap="round"
              transform={`rotate(150 ${size / 2} ${size / 2})`}
              className="gauge-progress-arc"
              data-testid="permit-gauge-indicator"
              style={{
                stroke: statusColor,
                transition: 'stroke-dashoffset 0.8s ease, stroke 0.4s ease',
              }}
            />
          </svg>

          {/* Central Percentage Value */}
          <div className="gauge-center-content">
            <span
              className="gauge-percentage-value"
              data-testid="gauge-percentage"
              style={{ color: statusColor }}
            >
              {percentUsed}%
            </span>
            <span className="gauge-status-label" style={{ color: statusColor }}>
              {isOver85Percent ? 'CRITICAL LIMIT' : isOver75Percent ? 'WARNING QUOTA' : 'OPTIMAL USAGE'}
            </span>
          </div>
        </div>

        {/* Quota Metric Summary Grid */}
        <div className="quota-metrics-grid">
          <div className="quota-metric-tile">
            <span className="quota-metric-label">Allocated Quota</span>
            <span className="quota-metric-value" data-testid="allocated-quota-value">
              {quota.allocatedQuotaM3.toLocaleString()} <span className="quota-unit">m³</span>
            </span>
            <span className="quota-metric-sub">
              {(quota.allocatedQuotaM3 / 1000).toFixed(1)} Megaliters (ML)
            </span>
          </div>

          <div className="quota-metric-tile">
            <span className="quota-metric-label">Consumed to Date</span>
            <span
              className="quota-metric-value"
              data-testid="consumed-quota-value"
              style={{ color: statusColor }}
            >
              {quota.consumedToDateM3.toLocaleString()} <span className="quota-unit">m³</span>
            </span>
            <span className="quota-metric-sub">
              {percentUsed}% extracted of permit
            </span>
          </div>

          <div className="quota-metric-tile">
            <span className="quota-metric-label">Projected Remaining</span>
            <span className="quota-metric-value" data-testid="remaining-quota-value">
              {projectedRemainingM3.toLocaleString()} <span className="quota-unit">m³</span>
            </span>
            <span className="quota-metric-sub">
              {Math.max(0, +(100 - percentUsed).toFixed(1))}% safety reserve
            </span>
          </div>
        </div>
      </div>
    </div>
  );
};
