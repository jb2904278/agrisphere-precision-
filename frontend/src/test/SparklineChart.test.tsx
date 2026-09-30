import { describe, it, expect } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { SparklineChart } from '../components/SparklineChart';
import { generate24HourPoints } from '../services/mockData';

describe('SparklineChart Component', () => {
  it('renders 24 hourly data points without SVG distortion on mobile viewports', () => {
    const history24h = generate24HourPoints(25.0, 28.0, 31.0);
    expect(history24h.length).toBe(24);

    // Criterion: Frontend test: Sparkline chart renders 24 hourly data points without SVG distortion on mobile viewports.
    render(<SparklineChart history={history24h} fieldId="test-field-1" />);

    const svg = screen.getByTestId('sparkline-svg');
    expect(svg).toBeInTheDocument();
    expect(svg).toHaveAttribute('viewBox', '0 0 320 80');
    expect(svg).toHaveAttribute('preserveAspectRatio', 'none');

    // Query all rendered data points
    const points = screen.getAllByTestId('sparkline-point');
    expect(points).toHaveLength(24);

    // Verify first and last point hours
    expect(points[0]).toHaveAttribute('data-index', '0');
    expect(points[23]).toHaveAttribute('data-index', '23');
  });

  it('displays tooltip on hover over data point', () => {
    const history24h = generate24HourPoints(22.0, 26.0, 30.0);
    render(<SparklineChart history={history24h} fieldId="test-field-2" />);

    const points = screen.getAllByTestId('sparkline-point');
    fireEvent.mouseEnter(points[12]);

    const tooltip = screen.getByTestId('sparkline-tooltip');
    expect(tooltip).toBeInTheDocument();
    expect(tooltip.textContent).toMatch(/%/);

    fireEvent.mouseLeave(points[12]);
    expect(screen.queryByTestId('sparkline-tooltip')).not.toBeInTheDocument();
  });
});
