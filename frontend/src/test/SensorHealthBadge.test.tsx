import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { SensorHealthBadge } from '../components/SensorHealthBadge';

describe('SensorHealthBadge Component', () => {
  it('renders red "Offline" state when last reading is older than 2 hours', () => {
    // 150 minutes ago (> 2 hours)
    const twoAndHalfHoursAgo = new Date(Date.now() - 150 * 60 * 1000).toISOString();

    // Criterion: Frontend test: Sensor badge renders red 'Offline' state when last reading is older than 2 hours.
    render(
      <SensorHealthBadge
        lastReadingTimestamp={twoAndHalfHoursAgo}
        deviceId="probe-09"
      />
    );

    const badge = screen.getByTestId('sensor-health-badge');
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveAttribute('data-status', 'Offline');
    expect(badge).toHaveClass('sensor-offline');

    const statusText = screen.getByTestId('sensor-status-text');
    expect(statusText).toHaveTextContent('Offline');

    const dot = screen.getByTestId('sensor-status-dot');
    expect(dot).toHaveClass('dot-offline');
  });

  it('renders green "Online" pulsing state when last reading is recent', () => {
    const tenMinutesAgo = new Date(Date.now() - 10 * 60 * 1000).toISOString();

    render(
      <SensorHealthBadge
        lastReadingTimestamp={tenMinutesAgo}
        deviceId="probe-01"
      />
    );

    const badge = screen.getByTestId('sensor-health-badge');
    expect(badge).toHaveAttribute('data-status', 'Online');
    expect(badge).toHaveClass('sensor-online');

    const statusText = screen.getByTestId('sensor-status-text');
    expect(statusText).toHaveTextContent('Online');

    const dot = screen.getByTestId('sensor-status-dot');
    expect(dot).toHaveClass('dot-online');
  });

  it('renders amber "Delayed" state when last reading is between 1 and 2 hours old', () => {
    const ninetyMinutesAgo = new Date(Date.now() - 90 * 60 * 1000).toISOString();

    render(
      <SensorHealthBadge
        lastReadingTimestamp={ninetyMinutesAgo}
        deviceId="probe-02"
      />
    );

    const badge = screen.getByTestId('sensor-health-badge');
    expect(badge).toHaveAttribute('data-status', 'Delayed');
    expect(badge).toHaveClass('sensor-delayed');

    const statusText = screen.getByTestId('sensor-status-text');
    expect(statusText).toHaveTextContent('Delayed');

    const dot = screen.getByTestId('sensor-status-dot');
    expect(dot).toHaveClass('dot-delayed');
  });
});
