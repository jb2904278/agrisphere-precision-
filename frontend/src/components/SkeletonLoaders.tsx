import React from 'react';

export const FieldCardSkeleton: React.FC = () => {
  return (
    <div
      className="skeleton-card"
      data-testid="skeleton-loader"
      role="status"
      aria-label="Loading field card"
    >
      <div className="skeleton-header-row">
        <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
          <div className="skeleton-base skeleton-text-lg" />
          <div className="skeleton-base" style={{ height: '14px', width: '90px' }} />
        </div>
        <div className="skeleton-base skeleton-badge" />
      </div>

      <div className="skeleton-base skeleton-gauges-block" />

      <div className="skeleton-base skeleton-chart-block" />

      <div className="skeleton-base" style={{ height: '36px', width: '100%', borderRadius: '8px' }} />
    </div>
  );
};

export const WeatherSkeleton: React.FC = () => {
  return (
    <div
      className="weather-card"
      data-testid="weather-skeleton"
      role="status"
      aria-label="Loading weather forecast"
    >
      <div className="skeleton-header-row" style={{ marginBottom: '1.25rem' }}>
        <div className="skeleton-base" style={{ height: '28px', width: '260px' }} />
        <div className="skeleton-base" style={{ height: '28px', width: '160px' }} />
      </div>

      <div className="weather-days-grid">
        {Array.from({ length: 7 }).map((_, i) => (
          <div
            key={i}
            className="skeleton-base"
            style={{ height: '160px', borderRadius: '12px' }}
          />
        ))}
      </div>
    </div>
  );
};

export const DashboardSkeleton: React.FC = () => {
  return (
    <div className="dashboard-skeleton-wrapper" data-testid="dashboard-skeleton">
      <div className="stats-grid" style={{ marginBottom: '2rem' }}>
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="skeleton-base"
            style={{ height: '90px', borderRadius: '16px' }}
          />
        ))}
      </div>

      <WeatherSkeleton />

      <div className="fields-grid">
        {Array.from({ length: 3 }).map((_, i) => (
          <FieldCardSkeleton key={i} />
        ))}
      </div>
    </div>
  );
};
