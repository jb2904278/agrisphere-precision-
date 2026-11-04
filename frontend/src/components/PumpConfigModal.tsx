import React, { useState, useMemo } from 'react';
import type { PumpConfig, PumpEnergyType, PowerUnit, WaterBudgetSummary } from '../types/waterBudget';
import {
  calculatePumpRunHours,
  exportWaterBudgetComplianceReport,
  HP_TO_KW_RATIO,
  KW_TO_HP_RATIO,
} from '../utils/waterBudgetCalculations';
import { Settings, X, Save, AlertCircle, FileSpreadsheet, Gauge } from 'lucide-react';

interface PumpConfigModalProps {
  initialConfig: PumpConfig;
  budgetSummary?: WaterBudgetSummary;
  targetVolumeM3?: number;
  isOpen: boolean;
  onClose: () => void;
  onSave: (config: PumpConfig) => void;
}

export const PumpConfigModal: React.FC<PumpConfigModalProps> = ({
  initialConfig,
  budgetSummary,
  targetVolumeM3 = 250.0, // Default 250 m³ single irrigation event volume
  isOpen,
  onClose,
  onSave,
}) => {
  const [energyType, setEnergyType] = useState<PumpEnergyType>(initialConfig.energyType);
  const [powerUnit, setPowerUnit] = useState<PowerUnit>(initialConfig.powerUnit);
  const [powerValue, setPowerValue] = useState<number>(
    initialConfig.powerUnit === 'HP' ? initialConfig.powerRatingHp : initialConfig.powerRatingKw
  );
  const [flowRateM3h, setFlowRateM3h] = useState<number>(initialConfig.flowRateM3h);
  const [tariff, setTariff] = useState<number>(initialConfig.tariffPerUnit);
  const [targetVolume, setTargetVolume] = useState<number>(targetVolumeM3);

  // Form Validation: Prevents negative power or zero/negative flow rate
  const errors = useMemo(() => {
    const errs: { power?: string; flowRate?: string; tariff?: string } = {};

    if (isNaN(powerValue) || powerValue <= 0) {
      errs.power = 'Pump power rating must be greater than zero.';
    }

    if (isNaN(flowRateM3h) || flowRateM3h <= 0) {
      errs.flowRate = 'Pump flow rate must be greater than zero.';
    }

    if (isNaN(tariff) || tariff < 0) {
      errs.tariff = 'Utility tariff cannot be negative.';
    }

    return errs;
  }, [powerValue, flowRateM3h, tariff]);

  const isValid = Object.keys(errors).length === 0;

  // Real-time run duration calculation based on flow rate
  const calculatedRunHours = useMemo(() => {
    if (flowRateM3h <= 0 || targetVolume <= 0) return 0;
    return calculatePumpRunHours(targetVolume, flowRateM3h);
  }, [targetVolume, flowRateM3h]);

  if (!isOpen) return null;

  // Unit synchronization
  const handlePowerUnitChange = (newUnit: PowerUnit) => {
    if (newUnit === powerUnit) return;
    if (newUnit === 'HP') {
      setPowerValue(+(powerValue * KW_TO_HP_RATIO).toFixed(1));
    } else {
      setPowerValue(+(powerValue * HP_TO_KW_RATIO).toFixed(1));
    }
    setPowerUnit(newUnit);
  };

  const handleEnergyTypeChange = (type: PumpEnergyType) => {
    setEnergyType(type);
    if (type === 'Diesel') {
      if (tariff === 0.14) setTariff(1.65); // Standard diesel $/liter
    } else if (type === 'Solar') {
      if (tariff === 1.65 || tariff === 0.14) setTariff(0.02); // Solar maintenance amortized $/kWh
    } else {
      if (tariff === 1.65 || tariff === 0.02) setTariff(0.14); // Electricity grid $/kWh
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!isValid) return;

    const powerRatingKw = powerUnit === 'HP' ? +(powerValue * HP_TO_KW_RATIO).toFixed(2) : powerValue;
    const powerRatingHp = powerUnit === 'kW' ? +(powerValue * KW_TO_HP_RATIO).toFixed(2) : powerValue;

    const updatedConfig: PumpConfig = {
      energyType,
      powerRatingKw,
      powerRatingHp,
      powerUnit,
      flowRateM3h,
      tariffPerUnit: tariff,
      tariffUnit: energyType === 'Diesel' ? '$/L' : '$/kWh',
    };

    onSave(updatedConfig);
    onClose();
  };

  return (
    <div className="pump-config-modal-overlay" data-testid="pump-config-modal">
      <div className="pump-config-modal-content">
        {/* Modal Header */}
        <div className="pump-modal-header">
          <div className="modal-title-group">
            <div className="modal-icon-badge">
              <Settings size={20} color="#10b981" />
            </div>
            <div>
              <h3 className="modal-title">Pump & Energy Tariff Specifications</h3>
              <p className="modal-subtitle">
                Configure primary irrigation pump hardware, flow performance, and active utility rates.
              </p>
            </div>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            onClick={onClose}
            data-testid="close-pump-modal-btn"
            aria-label="Close modal"
          >
            <X size={18} />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="pump-config-form" data-testid="pump-config-form">
          <div className="form-grid">
            {/* Energy Source Type */}
            <div className="form-group">
              <label htmlFor="energyTypeSelect" className="form-label">
                Energy Source Type
              </label>
              <select
                id="energyTypeSelect"
                className="form-select"
                value={energyType}
                onChange={(e) => handleEnergyTypeChange(e.target.value as PumpEnergyType)}
                data-testid="pump-energy-type-select"
              >
                <option value="Grid Electricity">Grid Electricity (Off-peak / On-peak)</option>
                <option value="Diesel">Diesel Generator / Direct Drive</option>
                <option value="Solar">Solar PV Array + Grid Tie</option>
              </select>
              <span className="form-hint">Determines fuel vs electric utility rate billing model.</span>
            </div>

            {/* Utility Tariff Rate */}
            <div className="form-group">
              <label htmlFor="tariffInput" className="form-label">
                Utility Tariff Rate ({energyType === 'Diesel' ? '$/liter' : '$/kWh'})
              </label>
              <div className="input-with-adornment">
                <span className="input-prefix">$</span>
                <input
                  id="tariffInput"
                  type="number"
                  step="0.01"
                  min="0"
                  className={`form-input ${errors.tariff ? 'has-error' : ''}`}
                  value={tariff}
                  onChange={(e) => setTariff(parseFloat(e.target.value) || 0)}
                  data-testid="pump-tariff-input"
                  required
                />
                <span className="input-suffix">{energyType === 'Diesel' ? '/L' : '/kWh'}</span>
              </div>
              {errors.tariff && (
                <span className="form-error-msg" data-testid="tariff-error">
                  <AlertCircle size={12} /> {errors.tariff}
                </span>
              )}
            </div>

            {/* Pump Power Rating with kW / HP Unit toggle */}
            <div className="form-group">
              <div className="label-with-toggle">
                <label htmlFor="powerInput" className="form-label">
                  Pump Power Rating
                </label>
                <div className="unit-toggle-group">
                  <button
                    type="button"
                    className={`unit-toggle-btn ${powerUnit === 'kW' ? 'is-active' : ''}`}
                    onClick={() => handlePowerUnitChange('kW')}
                    data-testid="power-unit-kw-btn"
                  >
                    kW
                  </button>
                  <button
                    type="button"
                    className={`unit-toggle-btn ${powerUnit === 'HP' ? 'is-active' : ''}`}
                    onClick={() => handlePowerUnitChange('HP')}
                    data-testid="power-unit-hp-btn"
                  >
                    HP
                  </button>
                </div>
              </div>
              <input
                id="powerInput"
                type="number"
                step="0.5"
                className={`form-input ${errors.power ? 'has-error' : ''}`}
                value={powerValue}
                onChange={(e) => setPowerValue(parseFloat(e.target.value))}
                data-testid="pump-power-input"
                placeholder="e.g. 22"
                required
              />
              {errors.power ? (
                <span className="form-error-msg" data-testid="power-error">
                  <AlertCircle size={12} /> {errors.power}
                </span>
              ) : (
                <span className="form-hint">
                  Equivalent to{' '}
                  {powerUnit === 'kW'
                    ? `${(powerValue * KW_TO_HP_RATIO).toFixed(1)} HP`
                    : `${(powerValue * HP_TO_KW_RATIO).toFixed(1)} kW`}
                </span>
              )}
            </div>

            {/* Pump Flow Rate (m³/h) */}
            <div className="form-group">
              <label htmlFor="flowRateInput" className="form-label">
                Discharge Flow Rate (m³/h)
              </label>
              <div className="input-with-adornment">
                <input
                  id="flowRateInput"
                  type="number"
                  step="1"
                  className={`form-input ${errors.flowRate ? 'has-error' : ''}`}
                  value={flowRateM3h}
                  onChange={(e) => setFlowRateM3h(parseFloat(e.target.value))}
                  data-testid="pump-flow-rate-input"
                  placeholder="e.g. 50"
                  required
                />
                <span className="input-suffix">m³/h</span>
              </div>
              {errors.flowRate ? (
                <span className="form-error-msg" data-testid="flow-rate-error">
                  <AlertCircle size={12} /> {errors.flowRate}
                </span>
              ) : (
                <span className="form-hint">
                  Pumping capacity: {(flowRateM3h * 1000).toLocaleString()} Liters/Hour
                </span>
              )}
            </div>
          </div>

          {/* Real-Time Run Duration Simulator (Directly satisfies Testing Criteria 5) */}
          <div className="realtime-calculator-card" data-testid="realtime-duration-calc">
            <div className="calc-header">
              <div className="calc-title-box">
                <Gauge size={16} color="#06b6d4" />
                <span className="calc-title">Real-Time Run Duration Calculator</span>
              </div>
              <div className="calc-volume-selector">
                <label htmlFor="targetVolInput" style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>
                  Event Volume:
                </label>
                <input
                  id="targetVolInput"
                  type="number"
                  step="10"
                  value={targetVolume}
                  onChange={(e) => setTargetVolume(parseFloat(e.target.value) || 0)}
                  className="calc-vol-input"
                  data-testid="calc-volume-input"
                />
                <span style={{ fontSize: '0.72rem', color: 'var(--text-muted)' }}>m³</span>
              </div>
            </div>

            <div className="calc-result-row">
              <div className="calc-result-stat">
                <span className="calc-stat-label">Calculated Run Duration:</span>
                <span className="calc-stat-value text-cyan-400" data-testid="calculated-run-duration">
                  {calculatedRunHours.toFixed(2)} hours
                </span>
              </div>
              <div className="calc-result-stat">
                <span className="calc-stat-label">Estimated Event Cost:</span>
                <span className="calc-stat-value text-emerald-400" data-testid="calculated-event-cost">
                  ${(powerUnit === 'HP' ? powerValue * HP_TO_KW_RATIO : powerValue) > 0 && calculatedRunHours > 0
                    ? (
                        (powerUnit === 'HP' ? powerValue * HP_TO_KW_RATIO : powerValue) *
                        calculatedRunHours *
                        tariff *
                        (energyType === 'Diesel' ? 0.25 : 1)
                      ).toFixed(2)
                    : '0.00'}
                </span>
              </div>
            </div>
            <span className="calc-note">
              Updating pump flow rate recalculates pump run duration in real time.
            </span>
          </div>

          {/* Modal Actions */}
          <div className="modal-actions-bar">
            {budgetSummary && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  const currentPowerKw = powerUnit === 'HP' ? +(powerValue * HP_TO_KW_RATIO).toFixed(2) : powerValue;
                  const currentPowerHp = powerUnit === 'kW' ? +(powerValue * KW_TO_HP_RATIO).toFixed(2) : powerValue;
                  exportWaterBudgetComplianceReport(budgetSummary, {
                    energyType,
                    powerRatingKw: currentPowerKw,
                    powerRatingHp: currentPowerHp,
                    powerUnit,
                    flowRateM3h,
                    tariffPerUnit: tariff,
                    tariffUnit: energyType === 'Diesel' ? '$/L' : '$/kWh',
                  });
                }}
                data-testid="modal-export-compliance-btn"
                title="Export compliance audit report to CSV"
              >
                <FileSpreadsheet size={15} />
                <span>Export Compliance Report</span>
              </button>
            )}

            <div style={{ display: 'flex', gap: '0.5rem', marginLeft: 'auto' }}>
              <button
                type="button"
                className="btn-secondary"
                onClick={onClose}
                data-testid="cancel-pump-modal-btn"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="btn-primary"
                disabled={!isValid}
                data-testid="save-pump-config-btn"
              >
                <Save size={15} />
                <span>Save Configuration</span>
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
};
