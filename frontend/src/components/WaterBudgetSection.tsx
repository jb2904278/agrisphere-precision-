import React, { useState } from 'react';
import type { WaterBudgetSummary, PumpConfig } from '../types/waterBudget';
import {
  getDefaultWaterBudgetSummary,
  calculatePumpingCost,
  calculatePumpRunHours,
  calculatePermitQuotaStatus,
  calculatePrecisionSavings,
  exportWaterBudgetComplianceReport,
} from '../utils/waterBudgetCalculations';
import { WaterPermitGauge } from './WaterPermitGauge';
import { PumpingEnergyCostWidget } from './PumpingEnergyCostWidget';
import { PrecisionSavingsBanner } from './PrecisionSavingsBanner';
import { PumpConfigModal } from './PumpConfigModal';
import { Droplet, FileSpreadsheet, Settings2 } from 'lucide-react';

interface WaterBudgetSectionProps {
  fieldId?: string;
  fieldName?: string;
  areaHectares?: number;
}

export const WaterBudgetSection: React.FC<WaterBudgetSectionProps> = ({
  fieldId = 'field-001',
  fieldName = 'North Pivot — Corn Alpha',
  areaHectares = 12.5,
}) => {
  const [summary, setSummary] = useState<WaterBudgetSummary>(() => {
    const saved = localStorage.getItem(`water_budget_config_${fieldId}`);
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        return {
          ...getDefaultWaterBudgetSummary(),
          ...parsed,
          fieldId,
          fieldName,
        };
      } catch {
        // Fallback to default
      }
    }
    return {
      ...getDefaultWaterBudgetSummary(),
      fieldId,
      fieldName,
    };
  });

  const [isConfigModalOpen, setIsConfigModalOpen] = useState(false);

  // Recalculate all financials & quota when pumpConfig updates
  const handleSaveConfig = (newConfig: PumpConfig) => {
    setSummary((prev) => {
      const quotaStatus = calculatePermitQuotaStatus(
        prev.permitQuota.consumedToDateM3,
        prev.permitQuota.allocatedQuotaM3
      );

      const totalRuntimeHours = calculatePumpRunHours(
        prev.permitQuota.consumedToDateM3,
        newConfig.flowRateM3h
      );

      const eventVolumeM3 = 250.0;
      const eventRuntimeHours = calculatePumpRunHours(eventVolumeM3, newConfig.flowRateM3h);

      const costPerEvent = calculatePumpingCost(
        newConfig.flowRateM3h,
        newConfig.powerRatingKw,
        eventRuntimeHours,
        newConfig.tariffPerUnit,
        newConfig.energyType
      );

      const cumulativeSeasonalCost = calculatePumpingCost(
        newConfig.flowRateM3h,
        newConfig.powerRatingKw,
        totalRuntimeHours,
        newConfig.tariffPerUnit,
        newConfig.energyType
      );

      const totalEnergyConsumedKwh = +(newConfig.powerRatingKw * totalRuntimeHours).toFixed(1);
      const totalFuelConsumedLiters = newConfig.energyType === 'Diesel'
        ? +(newConfig.powerRatingKw * 0.25 * totalRuntimeHours).toFixed(1)
        : undefined;

      const costPerM3 = prev.permitQuota.consumedToDateM3 > 0
        ? +(cumulativeSeasonalCost / prev.permitQuota.consumedToDateM3).toFixed(4)
        : 0.035;

      const savings = calculatePrecisionSavings(
        prev.permitQuota.consumedToDateM3,
        areaHectares,
        8,
        costPerM3
      );

      const updated: WaterBudgetSummary = {
        ...prev,
        pumpConfig: newConfig,
        permitQuota: {
          ...prev.permitQuota,
          projectedRemainingM3: quotaStatus.projectedRemainingM3,
          percentUsed: quotaStatus.percentUsed,
          status: quotaStatus.status,
        },
        financials: {
          costPerEvent,
          cumulativeSeasonalCost,
          totalEnergyConsumedKwh,
          totalFuelConsumedLiters,
          totalPumpRuntimeHours: +totalRuntimeHours.toFixed(1),
          costPerM3,
        },
        savings,
        lastUpdated: new Date().toISOString(),
      };

      try {
        localStorage.setItem(`water_budget_config_${fieldId}`, JSON.stringify(updated));
      } catch {
        // Local storage full or unavailable
      }

      return updated;
    });
  };

  const handleExportReport = () => {
    exportWaterBudgetComplianceReport(summary, summary.pumpConfig);
  };

  return (
    <section className="water-budget-section" data-testid="water-budget-section">
      {/* Section Header */}
      <div className="section-header-row">
        <div className="section-title-wrapper">
          <div className="section-badge-pill">
            <Droplet size={14} className="text-cyan-400" />
            <span>Water Accounting & Energy Budget</span>
          </div>
          <h2 className="section-heading">Seasonal Water Permit & Energy Expenses</h2>
          <p className="section-subheading">
            Track statutory conservation authority extraction allowances, monitor energy tariffs, and verify precision ROI.
          </p>
        </div>

        <div className="section-actions-wrapper">
          <button
            type="button"
            className="btn-secondary"
            onClick={handleExportReport}
            data-testid="header-export-report-btn"
            title="Download Conservation Authority compliance audit report"
          >
            <FileSpreadsheet size={15} />
            <span>Export Compliance Report</span>
          </button>
          <button
            type="button"
            className="btn-primary"
            onClick={() => setIsConfigModalOpen(true)}
            data-testid="header-open-config-btn"
            title="Configure pump rating, energy source, and utility tariffs"
          >
            <Settings2 size={15} />
            <span>Configure Pump</span>
          </button>
        </div>
      </div>

      {/* Top Split: Water Permit Quota Progress Gauge + Pumping Financial Cost Widget */}
      <div className="water-budget-grid">
        <WaterPermitGauge
          quota={summary.permitQuota}
          onOpenConfig={() => setIsConfigModalOpen(true)}
          onExportReport={handleExportReport}
        />

        <PumpingEnergyCostWidget
          financials={summary.financials}
          pumpConfig={summary.pumpConfig}
          eventHours={calculatePumpRunHours(250.0, summary.pumpConfig.flowRateM3h)}
        />
      </div>

      {/* Bottom: Precision Savings & ROI Highlight Banner (25mm/week baseline comparison) */}
      <PrecisionSavingsBanner
        savings={summary.savings}
        fieldAreaHectares={areaHectares}
      />

      {/* Pump Configuration Modal */}
      <PumpConfigModal
        initialConfig={summary.pumpConfig}
        budgetSummary={summary}
        isOpen={isConfigModalOpen}
        onClose={() => setIsConfigModalOpen(false)}
        onSave={handleSaveConfig}
      />
    </section>
  );
};
