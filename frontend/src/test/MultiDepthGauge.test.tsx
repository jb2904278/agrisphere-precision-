import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MultiDepthGauge, SingleDepthGauge } from '../components/MultiDepthGauge';

describe('MultiDepthGauge Component', () => {
  it('displays green border when soil moisture is between 20% and 35%', () => {
    // Criterion: Frontend test: Gauge displays green border when soil moisture is between 20% and 35%.
    render(<SingleDepthGauge depth="30cm" layerName="Root Zone" value={28.5} testId="test-gauge-optimal" />);

    const gaugeElement = screen.getByTestId('test-gauge-optimal');
    expect(gaugeElement).toBeInTheDocument();

    // Verify optimal attribute and class
    expect(gaugeElement).toHaveAttribute('data-optimal', 'true');
    expect(gaugeElement).toHaveClass('gauge-optimal');

    // Verify border color is green (#10b981)
    expect(gaugeElement.style.borderColor).toBe('rgb(16, 185, 129)');
    expect(screen.getByText('Optimal')).toBeInTheDocument();
    expect(screen.getByText('28.5%')).toBeInTheDocument();
  });

  it('displays red styling when soil moisture is below 18% (Dry)', () => {
    render(<SingleDepthGauge depth="10cm" layerName="Surface" value={14.2} testId="test-gauge-dry" />);

    const gaugeElement = screen.getByTestId('test-gauge-dry');
    expect(gaugeElement).toHaveAttribute('data-status', 'dry');
    expect(gaugeElement).toHaveAttribute('data-optimal', 'false');
    expect(gaugeElement).toHaveClass('gauge-dry');
    expect(gaugeElement.style.borderColor).toBe('rgb(239, 68, 68)');
    expect(screen.getByText('Dry')).toBeInTheDocument();
  });

  it('displays blue styling when soil moisture is above 38% (Saturated)', () => {
    render(<SingleDepthGauge depth="60cm" layerName="Subsoil" value={42.0} testId="test-gauge-saturated" />);

    const gaugeElement = screen.getByTestId('test-gauge-saturated');
    expect(gaugeElement).toHaveAttribute('data-status', 'saturated');
    expect(gaugeElement).toHaveAttribute('data-optimal', 'false');
    expect(gaugeElement).toHaveClass('gauge-saturated');
    expect(gaugeElement.style.borderColor).toBe('rgb(59, 130, 246)');
    expect(screen.getByText('Saturated')).toBeInTheDocument();
  });

  it('renders all 3 depth gauges (10cm, 30cm, 60cm) simultaneously', () => {
    render(
      <MultiDepthGauge
        moisture10cm={15.0} // Dry (<18)
        moisture30cm={28.0} // Optimal (20-35)
        moisture60cm={40.0} // Saturated (>38)
      />
    );

    const gauge10 = screen.getByTestId('moisture-gauge-10cm');
    const gauge30 = screen.getByTestId('moisture-gauge-30cm');
    const gauge60 = screen.getByTestId('moisture-gauge-60cm');

    expect(gauge10).toHaveAttribute('data-status', 'dry');
    expect(gauge30).toHaveAttribute('data-optimal', 'true');
    expect(gauge30.style.borderColor).toBe('rgb(16, 185, 129)');
    expect(gauge60).toHaveAttribute('data-status', 'saturated');
  });
});
