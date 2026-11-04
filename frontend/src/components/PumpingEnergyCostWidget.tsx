import React from 'react';
import type { PumpingFinancials, PumpConfig } from '../types/waterBudget';
import { calculatePumpingCost } from '../utils/waterBudgetCalculations';
import { DollarSign, Zap, Clock, Activity, Fuel } from 'lucide-react';

interface PumpingEnergyCostWidgetProps {
  financials: PumpingFinancials;
  pumpConfig: PumpConfig;
  eventHours?: number;
  customHours?: number;
}

export const PumpingEnergyCostWidget: React.FC<PumpingEnergyCostWidgetProps> = ({
  financials,
  pumpConfig,
  eventHours = 5.0,
  customHours,
}) => {
  // Calculated cost based on flow rate, power, hours, and tariff
  const hoursToCalculate = customHours !== undefined ? customHours : eventHours;
  const calculatedCost = calculatePumpingCost(
    pumpConfig.flowRateM3h,
    pumpConfig.powerRatingKw,
    hoursToCalculate,
    pumpConfig.tariffPerUnit,
    pumpConfig.energyType
  );

  const isDiesel = pumpConfig.energyType === 'Diesel';

  return (
    <div className="pumping-financial-card" data-testid="pumping-financial-widget">
      <div className="financial-card-header">
        <div className="financial-header-left">
          <div className="financial-badge-icon">
            <DollarSign size={20} color="#10b981" />
          </div>
          <div>
            <h3 className="financial-title">Pumping Energy & Operating Expenses</h3>
            <div className="financial-subtitle">
              {pumpConfig.energyType} • {pumpConfig.powerRatingKw} kW ({pumpConfig.powerRatingHp} HP) @ ${pumpConfig.tariffPerUnit}{pumpConfig.tariffUnit}
            </div>
          </div>
        </div>
      </div>

      <div className="financial-metrics-row">
        {/* Cost Per Irrigation Event */}
        <div className="financial-widget-tile" data-testid="event-cost-tile">
          <div className="widget-tile-icon-box" style={{ background: 'rgba(16, 185, 129, 0.12)' }}>
            <Activity size={18} color="#10b981" />
          </div>
          <div className="widget-tile-body">
            <span className="widget-tile-label">Cost per Irrigation Event</span>
            <span className="widget-tile-value" data-testid="cost-per-event">
              ${financials.costPerEvent.toFixed(2)}
            </span>
            <span className="widget-tile-meta">
              Based on {eventHours}h typical event ({pumpConfig.flowRateM3h} m³/h)
            </span>
          </div>
        </div>

        {/* Cumulative Seasonal Cost */}
        <div className="financial-widget-tile" data-testid="seasonal-cost-tile">
          <div className="widget-tile-icon-box" style={{ background: 'rgba(59, 130, 246, 0.12)' }}>
            <DollarSign size={18} color="#3b82f6" />
          </div>
          <div className="widget-tile-body">
            <span className="widget-tile-label">Seasonal Energy Expense</span>
            <span className="widget-tile-value" data-testid="cumulative-seasonal-cost">
              ${financials.cumulativeSeasonalCost.toFixed(2)}
            </span>
            <span className="widget-tile-meta">
              Cumulative expenditure to date
            </span>
          </div>
        </div>

        {/* Total Pump Runtime Hours */}
        <div className="financial-widget-tile" data-testid="runtime-hours-tile">
          <div className="widget-tile-icon-box" style={{ background: 'rgba(245, 158, 11, 0.12)' }}>
            <Clock size={18} color="#f59e0b" />
          </div>
          <div className="widget-tile-body">
            <span className="widget-tile-label">Total Pump Operating Time</span>
            <span className="widget-tile-value" data-testid="total-pump-hours">
              {financials.totalPumpRuntimeHours.toFixed(1)} <span className="widget-tile-unit">hrs</span>
            </span>
            <span className="widget-tile-meta">
              Pump flow rate: {pumpConfig.flowRateM3h} m³/h
            </span>
          </div>
        </div>

        {/* Energy Consumption (kWh or Fuel Liters) */}
        <div className="financial-widget-tile" data-testid="energy-consumed-tile">
          <div className="widget-tile-icon-box" style={{ background: 'rgba(139, 92, 246, 0.12)' }}>
            {isDiesel ? <Fuel size={18} color="#8b5cf6" /> : <Zap size={18} color="#8b5cf6" />}
          </div>
          <div className="widget-tile-body">
            <span className="widget-tile-label">
              {isDiesel ? 'Cumulative Fuel Burn' : 'Pumping Energy Draw'}
            </span>
            <span className="widget-tile-value" data-testid="total-energy-consumed">
              {isDiesel && financials.totalFuelConsumedLiters !== undefined
                ? `${financials.totalFuelConsumedLiters.toLocaleString()} L`
                : `${financials.totalEnergyConsumedKwh.toLocaleString()} kWh`}
            </span>
            <span className="widget-tile-meta">
              Unit rate: ${pumpConfig.tariffPerUnit}{pumpConfig.tariffUnit}
            </span>
          </div>
        </div>
      </div>

      {/* Calculated Total Cost Result Banner (verifies flow rate, power, hours, and tariff calculation) */}
      <div className="financial-calc-summary-banner" data-testid="calculated-total-cost-container">
        <span className="calc-summary-text">
          Calculated Cost for {hoursToCalculate}h run @ {pumpConfig.flowRateM3h} m³/h, {pumpConfig.powerRatingKw} kW, and ${pumpConfig.tariffPerUnit}{pumpConfig.tariffUnit}:
        </span>
        <strong className="calc-summary-amount" data-testid="calculated-total-cost">
          ${calculatedCost.toFixed(2)}
        </strong>
      </div>
    </div>
  );
};
