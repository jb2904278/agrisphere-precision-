import React from 'react';
import type { PrecisionSavings } from '../types/waterBudget';
import { TrendingUp, Droplets, DollarSign, CheckCircle2 } from 'lucide-react';

interface PrecisionSavingsBannerProps {
  savings: PrecisionSavings;
  fieldAreaHectares?: number;
}

export const PrecisionSavingsBanner: React.FC<PrecisionSavingsBannerProps> = ({
  savings,
  fieldAreaHectares = 12.5,
}) => {
  // Ensure positive display values per Acceptance Criteria & Testing Criteria
  const displayWaterSaved = Math.max(0, savings.waterSavedM3);
  const displayDollarSaved = Math.max(0, savings.dollarSaved);

  return (
    <div className="precision-savings-banner" data-testid="precision-savings-banner">
      <div className="savings-banner-header">
        <div className="savings-badge-pill">
          <TrendingUp size={14} />
          <span>Precision Scheduling ROI</span>
        </div>
        <h3 className="savings-title">Water & Energy Cost Conservation Highlight</h3>
        <p className="savings-subtitle">
          Comparing intelligent telemetry & dynamic ET0 irrigation against traditional fixed calendar scheduling (25 mm/week baseline across {fieldAreaHectares} ha).
        </p>
      </div>

      <div className="savings-cards-grid">
        {/* Water Volume Saved Card */}
        <div className="savings-stat-card water-savings-card" data-testid="water-savings-card">
          <div className="savings-card-icon water-icon">
            <Droplets size={22} color="#06b6d4" />
          </div>
          <div className="savings-card-content">
            <span className="savings-card-label">Seasonal Water Conserved</span>
            <div className="savings-card-main-val">
              <span className="savings-card-number text-cyan-400" data-testid="water-savings-value">
                +{displayWaterSaved.toLocaleString()} m³
              </span>
              <span className="savings-card-badge text-cyan-300">
                {savings.waterSavedPercent}% Saved
              </span>
            </div>
            <div className="savings-comparison-detail">
              <span>Calendar Baseline: <strong>{savings.baselineTraditionalVolumeM3.toLocaleString()} m³</strong></span>
              <span>Precision Applied: <strong>{savings.precisionVolumeM3.toLocaleString()} m³</strong></span>
            </div>
          </div>
        </div>

        {/* Operating Dollar Cost Saved Card */}
        <div className="savings-stat-card cost-savings-card" data-testid="dollar-savings-card">
          <div className="savings-card-icon cost-icon">
            <DollarSign size={22} color="#10b981" />
          </div>
          <div className="savings-card-content">
            <span className="savings-card-label">Operational Energy Cost Saved</span>
            <div className="savings-card-main-val">
              <span className="savings-card-number text-emerald-400" data-testid="dollar-savings-value">
                +${displayDollarSaved.toFixed(2)}
              </span>
              <span className="savings-card-badge text-emerald-300">
                {savings.savingsPercent}% ROI
              </span>
            </div>
            <div className="savings-comparison-detail">
              <span>Baseline Energy: <strong>${savings.baselineTraditionalCost.toFixed(2)}</strong></span>
              <span>Precision Energy: <strong>${savings.precisionCost.toFixed(2)}</strong></span>
            </div>
          </div>
        </div>
      </div>

      {/* Compliance / Agronomic ROI summary footer */}
      <div className="savings-banner-footer">
        <CheckCircle2 size={16} color="#10b981" />
        <span>
          Precision water management prevented over-extraction fines, lowered pumping wear, and conserved <strong>{displayWaterSaved.toLocaleString()} m³ ({(displayWaterSaved * 1000).toLocaleString()} Liters)</strong> of groundwater.
        </span>
      </div>
    </div>
  );
};
