import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { HistoricalMoistureChart } from '../components/HistoricalMoistureChart';
import * as apiModule from '../services/api';
import type { FieldHistoricalAnalysisData } from '../types/historical';

const mockHistoricalPayload: FieldHistoricalAnalysisData = {
  fieldId: 'field-corn-01',
  fieldName: 'North Pivot — Corn Alpha',
  cropType: 'corn',
  fieldCapacity: 32.0,
  wiltingPoint: 14.0,
  timeRange: '7D',
  dataPoints: [
    {
      timestamp: '2026-10-25T00:00:00Z',
      dateLabel: 'Oct 25',
      moisture_10cm: 24.0,
      moisture_30cm: 26.0,
      moisture_60cm: 28.0,
      avg_moisture: 26.0,
      rainfall_mm: 5.0,
      irrigation_mm: 20.0,
      soil_deficit_mm: 36.0,
      soil_deficit_pct: 6.0, // 32.0 - 26.0
    },
    {
      timestamp: '2026-10-26T00:00:00Z',
      dateLabel: 'Oct 26',
      moisture_10cm: 27.0,
      moisture_30cm: 29.0,
      moisture_60cm: 31.0,
      avg_moisture: 29.0,
      rainfall_mm: 10.0,
      irrigation_mm: 0.0,
      soil_deficit_mm: 18.0,
      soil_deficit_pct: 3.0,
    },
    {
      timestamp: '2026-10-27T00:00:00Z',
      dateLabel: 'Oct 27',
      moisture_10cm: 25.0,
      moisture_30cm: 27.0,
      moisture_60cm: 29.0,
      avg_moisture: 27.0,
      rainfall_mm: 0.0,
      irrigation_mm: 0.0,
      soil_deficit_mm: 30.0,
      soil_deficit_pct: 5.0,
    },
    {
      timestamp: '2026-10-28T00:00:00Z',
      dateLabel: 'Oct 28',
      moisture_10cm: 23.0,
      moisture_30cm: 25.0,
      moisture_60cm: 27.0,
      avg_moisture: 25.0,
      rainfall_mm: 15.0,
      irrigation_mm: 20.0,
      soil_deficit_mm: 42.0,
      soil_deficit_pct: 7.0,
    },
  ],
  kpis: {
    totalWaterAppliedMm: 40.0, // 20 + 20
    totalRainfallMm: 30.0,     // 5 + 10 + 0 + 15
    daysInOptimalZone: 4,
    totalDays: 4,
    percentInOptimalZone: 100.0,
  },
};

describe('HistoricalMoistureChart Component (Issue #58)', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.clearAllTimers();
  });

  // Criteria 1: Frontend test: Chart renders dual Y-axis with moisture percentage on left and rainfall/irrigation mm on right.
  it('Chart renders dual Y-axis with moisture percentage on left and rainfall/irrigation mm on right', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('historical-svg')).toBeInTheDocument();
    });

    // Left Y-Axis: Soil Moisture %
    const leftAxis = screen.getByTestId('y-axis-left');
    expect(leftAxis).toBeInTheDocument();
    expect(leftAxis).toHaveTextContent(/Soil Moisture/i);
    expect(leftAxis).toHaveTextContent('%');

    // Right Y-Axis: Water / Rain mm
    const rightAxis = screen.getByTestId('y-axis-right');
    expect(rightAxis).toBeInTheDocument();
    expect(rightAxis).toHaveTextContent(/Water \/ Rain/i);
    expect(rightAxis).toHaveTextContent('mm');
  });

  // AC3: Irrigation and rainfall bars rendered together on secondary Y-axis
  it('renders synchronized vertical bars for both natural rainfall and irrigation events', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('historical-svg')).toBeInTheDocument();
    });

    // Verify rainfall bars are rendered
    const rainBars = screen.getAllByTestId('bar-rainfall');
    expect(rainBars.length).toBeGreaterThan(0);

    // Verify irrigation bars are rendered
    const irrigBars = screen.getAllByTestId('bar-irrigation');
    expect(irrigBars.length).toBeGreaterThan(0);
  });

  // Criteria 2: Frontend test: Reference lines for Field Capacity and Wilting Point render with distinct dashed styling.
  it('Reference lines for Field Capacity and Wilting Point render with distinct dashed styling', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('historical-svg')).toBeInTheDocument();
    });

    // Field Capacity Reference Line (FC)
    const refLineFC = screen.getByTestId('reference-line-fc');
    expect(refLineFC).toBeInTheDocument();
    expect(refLineFC.getAttribute('stroke-dasharray')).toBe('6 4');
    expect(screen.getByText(/Field Capacity \(FC: 32%\)/i)).toBeInTheDocument();

    // Permanent Wilting Point Reference Line (PWP)
    const refLinePWP = screen.getByTestId('reference-line-pwp');
    expect(refLinePWP).toBeInTheDocument();
    expect(refLinePWP.getAttribute('stroke-dasharray')).toBe('6 4');
    expect(screen.getByText(/Wilting Point \(PWP: 14%\)/i)).toBeInTheDocument();
  });

  // Criteria 3: Frontend test: Clicking '30D' preset button triggers API query and re-renders chart series.
  it("Clicking '30D' preset button triggers API query and re-renders chart series", async () => {
    const fetchSpy = vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('historical-svg')).toBeInTheDocument();
    });

    expect(fetchSpy).toHaveBeenCalledWith('field-corn-01', '7D', expect.anything());

    // Prepare 30D response mock
    const mock30DPayload: FieldHistoricalAnalysisData = {
      ...mockHistoricalPayload,
      timeRange: '30D',
      dataPoints: Array.from({ length: 30 }).map((_, i) => ({
        timestamp: new Date(Date.now() - (29 - i) * 86400000).toISOString(),
        dateLabel: `Day ${i + 1}`,
        moisture_10cm: 25.0,
        moisture_30cm: 28.0,
        moisture_60cm: 30.0,
        avg_moisture: 27.7,
        rainfall_mm: i % 5 === 0 ? 12.0 : 0.0,
        irrigation_mm: i % 10 === 0 ? 20.0 : 0.0,
        soil_deficit_mm: 25.0,
        soil_deficit_pct: 4.0,
      })),
      kpis: {
        totalWaterAppliedMm: 60.0,
        totalRainfallMm: 72.0,
        daysInOptimalZone: 28,
        totalDays: 30,
        percentInOptimalZone: 93.3,
      },
    };
    fetchSpy.mockResolvedValueOnce(mock30DPayload);

    // Click '30D' preset button
    const btn30D = screen.getByTestId('preset-range-30d');
    expect(btn30D).toBeInTheDocument();
    fireEvent.click(btn30D);

    // Verify API query was triggered with '30D'
    await waitFor(() => {
      expect(fetchSpy).toHaveBeenCalledWith('field-corn-01', '30D', expect.anything());
    });

    // Verify chart series re-rendered with new series points
    await waitFor(() => {
      const targets = screen.getAllByTestId('hover-target');
      expect(targets.length).toBe(30);
    });
  });

  // Criteria 4: Frontend test: Toggling 60cm legend item hides the 60cm line series from the chart view.
  it('Toggling 60cm legend item hides the 60cm line series from the chart view', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('series-line-60cm')).toBeInTheDocument();
    });

    // 60cm line is initially visible
    expect(screen.getByTestId('series-line-60cm')).toBeInTheDocument();

    // Toggle 60cm off
    const legend60cm = screen.getByTestId('legend-toggle-60cm');
    fireEvent.click(legend60cm);

    // Series line 60cm is now hidden / removed from view
    expect(screen.queryByTestId('series-line-60cm')).not.toBeInTheDocument();

    // Toggle 60cm back on
    fireEvent.click(legend60cm);
    expect(screen.getByTestId('series-line-60cm')).toBeInTheDocument();
  });

  // Criteria 5: Frontend test: KPI widgets compute and display correct total volume sums.
  it('KPI widgets compute and display correct total volume sums', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('kpi-summary-widgets')).toBeInTheDocument();
    });

    // Total Water Applied (mm)
    const waterKpi = screen.getByTestId('kpi-total-water-applied');
    expect(waterKpi).toHaveTextContent('40.0 mm');

    // Total Rainfall (mm)
    const rainKpi = screen.getByTestId('kpi-total-rainfall');
    expect(rainKpi).toHaveTextContent('30.0 mm');

    // Days in Optimal Zone
    const optimalKpi = screen.getByTestId('kpi-optimal-days');
    expect(optimalKpi).toHaveTextContent('4 / 4 Days');
    expect(optimalKpi).toHaveTextContent('100% of period');
  });

  // Acceptance Criteria: User can hover over timestamps to inspect exact readings, soil deficit, and rainfall totals.
  it('displays tooltip with exact readings, soil deficit percentage, and rainfall totals on hover', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('historical-svg')).toBeInTheDocument();
    });

    // Hover first data point
    const hitboxes = screen.getAllByTestId('hover-target');
    fireEvent.mouseEnter(hitboxes[0]);

    const tooltip = screen.getByTestId('historical-chart-tooltip');
    expect(tooltip).toBeInTheDocument();
    expect(tooltip).toHaveTextContent('Oct 25');
    expect(tooltip).toHaveTextContent('10cm Topsoil:24%');
    expect(tooltip).toHaveTextContent('30cm Root Zone:26%');
    expect(tooltip).toHaveTextContent('60cm Subsoil:28%');
    expect(tooltip).toHaveTextContent('Field Capacity (FC):32%');
    expect(tooltip).toHaveTextContent('Wilting Point (PWP):14%');
    expect(tooltip).toHaveTextContent('Soil Deficit:6% (36 mm)');
    expect(tooltip).toHaveTextContent('Rainfall:5 mm');
    expect(tooltip).toHaveTextContent('Irrigation:20 mm');

    // Unhover
    fireEvent.mouseLeave(hitboxes[0]);
    expect(screen.queryByTestId('historical-chart-tooltip')).not.toBeInTheDocument();
  });

  // Acceptance Criteria: Supports exporting chart data as CSV or PNG
  it('supports exporting chart data as CSV and PNG', async () => {
    vi.spyOn(apiModule, 'fetchFieldHistoricalData').mockResolvedValue(mockHistoricalPayload);

    render(<HistoricalMoistureChart fieldId="field-corn-01" initialRange="7D" />);

    await waitFor(() => {
      expect(screen.getByTestId('export-csv-btn')).toBeInTheDocument();
    });

    // Mock document.createElement('a') click and URL methods
    const clickSpy = vi.fn();
    const createObjectURLSpy = vi.fn().mockReturnValue('blob:test-url');
    const revokeObjectURLSpy = vi.fn();
    globalThis.URL.createObjectURL = createObjectURLSpy;
    globalThis.URL.revokeObjectURL = revokeObjectURLSpy;

    const originalCreateElement = document.createElement.bind(document);
    vi.spyOn(document, 'createElement').mockImplementation((tagName: string) => {
      if (tagName === 'a') {
        const el = originalCreateElement('a');
        el.click = clickSpy;
        return el;
      }
      return originalCreateElement(tagName);
    });

    // Click Export CSV
    fireEvent.click(screen.getByTestId('export-csv-btn'));
    expect(createObjectURLSpy).toHaveBeenCalled();
    expect(clickSpy).toHaveBeenCalled();

    // Export PNG button is rendered and clickable
    expect(screen.getByTestId('export-png-btn')).toBeInTheDocument();
  });
});
