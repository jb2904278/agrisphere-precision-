import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { FieldCard } from '../components/FieldCard';
import type { FieldDashboardData } from '../types/dashboard';

const sampleFieldData: FieldDashboardData = {
  field: {
    id: 1,
    field_id: 'field-corn-01',
    name: 'North Pivot - Corn',
    area_hectares: 12.5,
    crop_type: 'corn',
    growth_stage: 'mid_season',
    soil_type: 'loam',
    field_capacity: 32.0,
    wilting_point: 14.0,
    root_depth_m: 0.6,
    mad_depletion_fraction: 0.5,
    is_active: true,
    region: 'North Sector',
  },
  telemetry: {
    device_id: 'sensor-corn-01',
    field_id: 'field-corn-01',
    timestamp: new Date().toISOString(),
    moisture_10cm: 25.0,
    moisture_30cm: 28.0,
    moisture_60cm: 31.0,
    soil_temperature_c: 21.5,
    battery_voltage: 4.1,
  },
  sensorHealth: {
    status: 'Online',
    lastPingAgoFormatted: '2m ago',
    lastPingTimestamp: new Date().toISOString(),
    minutesSinceLastPing: 2,
    deviceId: 'sensor-corn-01',
    batteryVoltage: 4.1,
  },
  hourly24hHistory: Array.from({ length: 24 }).map((_, i) => ({
    timestamp: new Date(Date.now() - (23 - i) * 3600000).toISOString(),
    hourLabel: `${String(i).padStart(2, '0')}:00`,
    moisture_10cm: 25.0,
    moisture_30cm: 28.0,
    moisture_60cm: 31.0,
    avgMoisture: 28.0,
  })),
  irrigationStatus: {
    action: 'DO_NOT_IRRIGATE',
    summary: 'Moisture in optimal range',
  },
};

describe('FieldCard Component', () => {
  it('renders correct crop badge and formatted acreage string', () => {
    render(<FieldCard data={sampleFieldData} />);

    // Check Field Name
    expect(screen.getByTestId('field-name')).toHaveTextContent('North Pivot - Corn');

    // Criterion: Frontend test: Field card renders correct crop badge and formatted acreage string.
    const cropBadge = screen.getByTestId('crop-badge');
    expect(cropBadge).toBeInTheDocument();
    expect(cropBadge).toHaveTextContent(/corn/i);

    const acreage = screen.getByTestId('field-acreage');
    expect(acreage).toBeInTheDocument();
    expect(acreage).toHaveTextContent('12.50 ha');

    // Check soil type
    const soilType = screen.getByTestId('soil-type');
    expect(soilType).toHaveTextContent(/loam/i);
  });

  it('renders with alternative crop badges and decimal acreage correctly', () => {
    const wheatData: FieldDashboardData = {
      ...sampleFieldData,
      field: {
        ...sampleFieldData.field,
        field_id: 'field-wheat-02',
        name: 'South Slope Wheat',
        crop_type: 'wheat',
        area_hectares: 8.75,
        soil_type: 'sandy_loam',
      },
    };

    render(<FieldCard data={wheatData} />);

    const cropBadge = screen.getByTestId('crop-badge');
    expect(cropBadge).toHaveTextContent(/wheat/i);

    const acreage = screen.getByTestId('field-acreage');
    expect(acreage).toHaveTextContent('8.75 ha');

    const soilType = screen.getByTestId('soil-type');
    expect(soilType).toHaveTextContent(/sandy loam/i);
  });
});
