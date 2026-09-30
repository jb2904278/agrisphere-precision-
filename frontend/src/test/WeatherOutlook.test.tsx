import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import { WeatherOutlookCard } from '../components/WeatherOutlookCard';
import { MOCK_WEATHER_OUTLOOK } from '../services/mockData';

describe('WeatherOutlookCard Component', () => {
  it('renders 7-day weather forecast preview with precipitation probability bars and high/low temps', () => {
    render(<WeatherOutlookCard outlook={MOCK_WEATHER_OUTLOOK} />);

    // Check card container
    expect(screen.getByTestId('weather-outlook-card')).toBeInTheDocument();

    // Check 7 day columns
    const daysGrid = screen.getByTestId('weather-days-grid');
    expect(daysGrid).toBeInTheDocument();

    for (let i = 0; i < 7; i++) {
      expect(screen.getByTestId(`weather-day-col-${i}`)).toBeInTheDocument();
      expect(screen.getByTestId(`temp-high-${i}`)).toBeInTheDocument();
      expect(screen.getByTestId(`temp-low-${i}`)).toBeInTheDocument();
      expect(screen.getByTestId(`precip-bar-${i}`)).toBeInTheDocument();
    }

    // Check summary metrics
    expect(screen.getByTestId('weather-metric-rain-total')).toHaveTextContent('18.5 mm');
    expect(screen.getByTestId('weather-metric-et0')).toHaveTextContent('4.8 mm/day');
  });
});
