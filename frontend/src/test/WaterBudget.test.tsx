import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { WaterPermitGauge } from '../components/WaterPermitGauge';
import { PumpingEnergyCostWidget } from '../components/PumpingEnergyCostWidget';
import { PrecisionSavingsBanner } from '../components/PrecisionSavingsBanner';
import { PumpConfigModal } from '../components/PumpConfigModal';
import { WaterBudgetSection } from '../components/WaterBudgetSection';
import {
  calculatePumpingCost,
  calculatePumpRunHours,
  calculatePermitQuotaStatus,
  calculatePrecisionSavings,
  exportWaterBudgetComplianceReport,
} from '../utils/waterBudgetCalculations';
import type { PumpConfig, WaterPermitQuota, PrecisionSavings, PumpingFinancials } from '../types/waterBudget';

const mockPumpConfig: PumpConfig = {
  energyType: 'Grid Electricity',
  powerRatingKw: 22.0,
  powerRatingHp: 29.5,
  powerUnit: 'kW',
  flowRateM3h: 50.0,
  tariffPerUnit: 0.14,
  tariffUnit: '$/kWh',
};

const mockQuota: WaterPermitQuota = {
  permitNumber: 'OWRA-2026-W088',
  authorityName: 'Grand River Conservation Authority',
  allocatedQuotaM3: 45000.0,
  consumedToDateM3: 30000.0, // 66.7% (<75%)
  projectedRemainingM3: 15000.0,
  percentUsed: 66.7,
  seasonStartDate: '2026-05-01',
  seasonEndDate: '2026-10-31',
  cropMaturityDate: '2026-09-20',
  isMatured: false,
  status: 'OPTIMAL',
};

const mockFinancials: PumpingFinancials = {
  costPerEvent: 15.40,
  cumulativeSeasonalCost: 1053.36,
  totalEnergyConsumedKwh: 15048.0,
  totalPumpRuntimeHours: 684.0,
  costPerM3: 0.0308,
};

const mockSavings: PrecisionSavings = {
  baselineTraditionalVolumeM3: 25000.0,
  precisionVolumeM3: 15500.0,
  waterSavedM3: 9500.0,
  waterSavedPercent: 38.0,
  baselineTraditionalCost: 2000.0,
  precisionCost: 1240.0,
  dollarSaved: 760.0,
  savingsPercent: 38.0,
};

describe('User Story 16: Seasonal Water Permit Quota & Pumping Energy Budget', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  // Mandatory Testing Criterion 1
  it('Water permit gauge turns orange when water consumption exceeds 75% of quota', () => {
    // Under 75% - gauge is green (#10b981)
    const { rerender } = render(
      <WaterPermitGauge
        quota={{
          ...mockQuota,
          allocatedQuotaM3: 40000,
          consumedToDateM3: 28000, // 70% (<75%)
        }}
      />
    );

    let indicator = screen.getByTestId('permit-gauge-indicator');
    expect(indicator).toHaveAttribute('stroke', '#10b981');
    expect(screen.getByTestId('gauge-percentage')).toHaveTextContent('70%');

    // Exceeds 75% (e.g. 76%) - turns orange (#f59e0b)
    rerender(
      <WaterPermitGauge
        quota={{
          ...mockQuota,
          allocatedQuotaM3: 40000,
          consumedToDateM3: 30400, // 76% (>75% and <85%)
        }}
      />
    );

    indicator = screen.getByTestId('permit-gauge-indicator');
    expect(indicator).toHaveAttribute('stroke', '#f59e0b');
    expect(screen.getByTestId('gauge-percentage')).toHaveTextContent('76%');
    expect(screen.getByText('WARNING QUOTA')).toBeInTheDocument();

    // Pure calculation function test
    const statusOver75 = calculatePermitQuotaStatus(30400, 40000);
    expect(statusOver75.percentUsed).toBe(76.0);
    expect(statusOver75.isOver75Percent).toBe(true);
    expect(statusOver75.statusColor).toBe('#f59e0b');
    expect(statusOver75.status).toBe('WARNING');
  });

  // Mandatory Testing Criterion 2
  it('Financial widget calculates total cost from flow rate, power, hours, and tariff', () => {
    // Flow Rate: 50 m³/h, Power: 22 kW, Hours: 5 h, Tariff: $0.14/kWh
    // Energy Draw = 22 kW * 5 h = 110 kWh
    // Expected Cost = 110 kWh * $0.14 = $15.40
    render(
      <PumpingEnergyCostWidget
        financials={mockFinancials}
        pumpConfig={mockPumpConfig}
        eventHours={5.0}
      />
    );

    const calculatedTotalCost = screen.getByTestId('calculated-total-cost');
    expect(calculatedTotalCost).toHaveTextContent('$15.40');

    // Test pure function with custom inputs
    // 25 kW pump running for 8 hours at $0.18/kWh tariff
    const costElectricity = calculatePumpingCost(60, 25, 8, 0.18, 'Grid Electricity');
    expect(costElectricity).toBe(36.00); // 25 * 8 * 0.18 = 36.00

    // Diesel pump: 30 kW * 0.25 L/kWh * 4 hours = 30 L * $1.65/L = $49.50
    const costDiesel = calculatePumpingCost(50, 30, 4, 1.65, 'Diesel');
    expect(costDiesel).toBe(49.50);
  });

  // Mandatory Testing Criterion 3
  it('Savings banner displays positive water and dollar savings values', () => {
    render(
      <PrecisionSavingsBanner
        savings={mockSavings}
        fieldAreaHectares={12.5}
      />
    );

    const waterSavingsEl = screen.getByTestId('water-savings-value');
    const dollarSavingsEl = screen.getByTestId('dollar-savings-value');

    // Verify positive values are rendered
    expect(waterSavingsEl).toHaveTextContent('+9,500 m³');
    expect(dollarSavingsEl).toHaveTextContent('+$760.00');

    // Test pure savings calculation ensures non-negative numbers
    const calculated = calculatePrecisionSavings(15000, 10, 8, 0.10);
    // Baseline = 25 * 10 * 10 * 8 = 20,000 m³
    expect(calculated.baselineTraditionalVolumeM3).toBe(20000);
    expect(calculated.waterSavedM3).toBe(5000);
    expect(calculated.waterSavedM3).toBeGreaterThan(0);
    expect(calculated.dollarSaved).toBe(500.00);
    expect(calculated.dollarSaved).toBeGreaterThan(0);
  });

  // Mandatory Testing Criterion 4
  it('Form validation prevents negative pump power or zero flow rate', () => {
    const handleSave = vi.fn();
    const handleClose = vi.fn();

    render(
      <PumpConfigModal
        isOpen={true}
        initialConfig={mockPumpConfig}
        onClose={handleClose}
        onSave={handleSave}
      />
    );

    const powerInput = screen.getByTestId('pump-power-input') as HTMLInputElement;
    const flowRateInput = screen.getByTestId('pump-flow-rate-input') as HTMLInputElement;
    const saveButton = screen.getByTestId('save-pump-config-btn') as HTMLButtonElement;

    // Initially valid
    expect(saveButton).toBeEnabled();

    // 1. Enter negative pump power (-10 kW)
    fireEvent.change(powerInput, { target: { value: '-10' } });
    expect(screen.getByTestId('power-error')).toHaveTextContent('Pump power rating must be greater than zero.');
    expect(saveButton).toBeDisabled();

    // Try submitting form with negative power
    fireEvent.click(saveButton);
    expect(handleSave).not.toHaveBeenCalled();

    // Reset power to valid
    fireEvent.change(powerInput, { target: { value: '25' } });
    expect(screen.queryByTestId('power-error')).not.toBeInTheDocument();
    expect(saveButton).toBeEnabled();

    // 2. Enter zero flow rate (0 m³/h)
    fireEvent.change(flowRateInput, { target: { value: '0' } });
    expect(screen.getByTestId('flow-rate-error')).toHaveTextContent('Pump flow rate must be greater than zero.');
    expect(saveButton).toBeDisabled();

    // Try submitting form with zero flow rate
    fireEvent.click(saveButton);
    expect(handleSave).not.toHaveBeenCalled();

    // 3. Enter negative flow rate (-20 m³/h)
    fireEvent.change(flowRateInput, { target: { value: '-20' } });
    expect(screen.getByTestId('flow-rate-error')).toHaveTextContent('Pump flow rate must be greater than zero.');
    expect(saveButton).toBeDisabled();

    // Restore to positive flow rate
    fireEvent.change(flowRateInput, { target: { value: '60' } });
    expect(screen.queryByTestId('flow-rate-error')).not.toBeInTheDocument();
    expect(saveButton).toBeEnabled();

    // Successfully save
    fireEvent.click(saveButton);
    expect(handleSave).toHaveBeenCalledWith(
      expect.objectContaining({
        powerRatingKw: 25,
        flowRateM3h: 60,
      })
    );
  });

  // Mandatory Testing Criterion 5
  it('Updating pump flow rate updates calculated run duration in real time', () => {
    render(
      <PumpConfigModal
        isOpen={true}
        initialConfig={mockPumpConfig}
        targetVolumeM3={250.0} // 250 m³ event volume
        onClose={vi.fn()}
        onSave={vi.fn()}
      />
    );

    const flowRateInput = screen.getByTestId('pump-flow-rate-input');
    const durationDisplay = screen.getByTestId('calculated-run-duration');

    // Default flow rate = 50 m³/h -> 250 / 50 = 5.00 hours
    expect(durationDisplay).toHaveTextContent('5.00 hours');

    // Update flow rate to 100 m³/h -> 250 / 100 = 2.50 hours
    fireEvent.change(flowRateInput, { target: { value: '100' } });
    expect(screen.getByTestId('calculated-run-duration')).toHaveTextContent('2.50 hours');

    // Update flow rate to 25 m³/h -> 250 / 25 = 10.00 hours
    fireEvent.change(flowRateInput, { target: { value: '25' } });
    expect(screen.getByTestId('calculated-run-duration')).toHaveTextContent('10.00 hours');

    // Pure function check
    expect(calculatePumpRunHours(250, 100)).toBe(2.5);
    expect(calculatePumpRunHours(250, 25)).toBe(10);
  });

  // Additional Acceptance Criterion: 85% Warning Alert before crop maturity
  it('Warning alert triggers when seasonal consumption exceeds 85% of permit quota before crop maturity', () => {
    render(
      <WaterPermitGauge
        quota={{
          ...mockQuota,
          allocatedQuotaM3: 45000,
          consumedToDateM3: 39150, // 87.0% (>85%)
          isMatured: false,
          cropMaturityDate: '2026-09-20',
        }}
      />
    );

    // Warning banner should be rendered
    const alertBanner = screen.getByTestId('quota-warning-alert');
    expect(alertBanner).toBeInTheDocument();
    expect(alertBanner).toHaveTextContent('Conservation Authority Quota Alert!');
    expect(alertBanner).toHaveTextContent('87%');

    // Stroke indicator turns red (#ef4444)
    const indicator = screen.getByTestId('permit-gauge-indicator');
    expect(indicator).toHaveAttribute('stroke', '#ef4444');
    expect(screen.getByText('CRITICAL LIMIT')).toBeInTheDocument();
  });

  // Acceptance Criterion: Export seasonal water budget compliance report
  it('Provides option to export seasonal water budget report for conservation authority compliance', () => {
    // Mock URL and document methods
    const clickSpy = vi.fn();
    const createObjectURLMock = vi.fn().mockReturnValue('blob:mock-url');
    const revokeObjectURLMock = vi.fn();
    globalThis.URL.createObjectURL = createObjectURLMock;
    globalThis.URL.revokeObjectURL = revokeObjectURLMock;

    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
      if (tagName === 'a') {
        const el = originalCreateElement('a');
        el.click = clickSpy;
        return el;
      }
      return originalCreateElement(tagName);
    });

    const appendChildSpy = vi.spyOn(document.body, 'appendChild');
    const removeChildSpy = vi.spyOn(document.body, 'removeChild');

    const summary = {
      fieldId: 'field-001',
      fieldName: 'North Pivot — Corn Alpha',
      permitQuota: mockQuota,
      pumpConfig: mockPumpConfig,
      financials: mockFinancials,
      savings: mockSavings,
      lastUpdated: '2026-11-04T05:00:00Z',
    };

    exportWaterBudgetComplianceReport(summary, mockPumpConfig);

    expect(createObjectURLMock).toHaveBeenCalled();
    expect(appendChildSpy).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();
    expect(removeChildSpy).toHaveBeenCalled();
    expect(revokeObjectURLMock).toHaveBeenCalled();
  });

  // Integration test: WaterBudgetSection renders complete dashboard module
  it('WaterBudgetSection renders gauge, financial widgets, and ROI banner', () => {
    render(<WaterBudgetSection fieldId="field-corn-01" fieldName="North Field" areaHectares={15.0} />);

    expect(screen.getByTestId('water-budget-section')).toBeInTheDocument();
    expect(screen.getByTestId('water-permit-gauge')).toBeInTheDocument();
    expect(screen.getByTestId('pumping-financial-widget')).toBeInTheDocument();
    expect(screen.getByTestId('precision-savings-banner')).toBeInTheDocument();
  });
});
