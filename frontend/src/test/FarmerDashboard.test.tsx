import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import { FarmerDashboard } from '../pages/FarmerDashboard';
import * as apiModule from '../services/api';
import { MOCK_FIELDS_DASHBOARD, MOCK_WEATHER_OUTLOOK, computeOverviewStats } from '../services/mockData';

describe('FarmerDashboard Component', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.clearAllTimers();
  });

  it('displays skeleton loaders while asynchronous API queries are in flight', async () => {
    // Create an unresolved promise to keep the query in-flight
    let resolvePromise: (val: any) => void;
    const inFlightPromise = new Promise((resolve) => {
      resolvePromise = resolve;
    });

    vi.spyOn(apiModule, 'fetchFarmerDashboardData').mockReturnValue(inFlightPromise as any);

    render(<FarmerDashboard />);

    // Criterion: Frontend test: Dashboard displays skeleton loaders while asynchronous API queries are in flight.
    const skeletonLoaders = screen.getAllByTestId('skeleton-loader');
    expect(skeletonLoaders.length).toBeGreaterThan(0);
    expect(screen.getByTestId('dashboard-skeleton')).toBeInTheDocument();

    // Resolve promise to clean up
    resolvePromise!({
      fields: MOCK_FIELDS_DASHBOARD,
      weather: MOCK_WEATHER_OUTLOOK,
      stats: computeOverviewStats(MOCK_FIELDS_DASHBOARD),
    });

    await waitFor(() => {
      expect(screen.queryByTestId('dashboard-skeleton')).not.toBeInTheDocument();
      expect(screen.getByTestId('fields-grid')).toBeInTheDocument();
    });
  });

  it('renders field cards and overview stats after data resolves', async () => {
    vi.spyOn(apiModule, 'fetchFarmerDashboardData').mockResolvedValue({
      fields: MOCK_FIELDS_DASHBOARD,
      weather: MOCK_WEATHER_OUTLOOK,
      stats: computeOverviewStats(MOCK_FIELDS_DASHBOARD),
    });

    render(<FarmerDashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('fields-grid')).toBeInTheDocument();
    });

    // Check all field cards rendered
    const cards = screen.getAllByTestId('field-card');
    expect(cards.length).toBe(MOCK_FIELDS_DASHBOARD.length);

    // Check Stats Overview
    expect(screen.getByTestId('stat-card-fields')).toBeInTheDocument();
    expect(screen.getByTestId('stat-card-moisture')).toBeInTheDocument();
  });

  it('filters field cards when crop filter chips are clicked', async () => {
    vi.spyOn(apiModule, 'fetchFarmerDashboardData').mockResolvedValue({
      fields: MOCK_FIELDS_DASHBOARD,
      weather: MOCK_WEATHER_OUTLOOK,
      stats: computeOverviewStats(MOCK_FIELDS_DASHBOARD),
    });

    render(<FarmerDashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('fields-grid')).toBeInTheDocument();
    });

    // Click Corn filter
    const cornFilter = screen.getByTestId('filter-crop-corn');
    fireEvent.click(cornFilter);

    // Only corn cards should remain
    const cards = screen.getAllByTestId('field-card');
    expect(cards.length).toBe(1);
    expect(screen.getByText('North Pivot — Corn Alpha')).toBeInTheDocument();

    // Click All Crops
    const allFilter = screen.getByTestId('filter-crop-all');
    fireEvent.click(allFilter);
    expect(screen.getAllByTestId('field-card').length).toBe(MOCK_FIELDS_DASHBOARD.length);
  });

  it('filters field cards with text search', async () => {
    vi.spyOn(apiModule, 'fetchFarmerDashboardData').mockResolvedValue({
      fields: MOCK_FIELDS_DASHBOARD,
      weather: MOCK_WEATHER_OUTLOOK,
      stats: computeOverviewStats(MOCK_FIELDS_DASHBOARD),
    });

    render(<FarmerDashboard />);

    await waitFor(() => {
      expect(screen.getByTestId('fields-grid')).toBeInTheDocument();
    });

    const searchInput = screen.getByTestId('search-input');
    fireEvent.change(searchInput, { target: { value: 'tomato' } });

    const cards = screen.getAllByTestId('field-card');
    expect(cards.length).toBe(1);
    expect(screen.getByText('East Orchard — Tomatoes')).toBeInTheDocument();
  });
});
