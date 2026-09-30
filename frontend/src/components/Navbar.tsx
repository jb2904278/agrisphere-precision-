import React from 'react';
import { Sprout, RefreshCw, Radio, Bell } from 'lucide-react';

interface NavbarProps {
  onRefresh: () => void;
  isRefreshing: boolean;
  liveSimulationActive: boolean;
  onToggleLiveSimulation: () => void;
  lastUpdatedText: string;
}

export const Navbar: React.FC<NavbarProps> = ({
  onRefresh,
  isRefreshing,
  liveSimulationActive,
  onToggleLiveSimulation,
  lastUpdatedText,
}) => {
  return (
    <header className="navbar" data-testid="dashboard-navbar">
      <div className="container navbar-content">
        <div className="brand-group">
          <div className="brand-logo-icon">
            <Sprout size={24} />
          </div>
          <div>
            <h1 className="brand-title">Agrisphere Precision</h1>
            <div className="brand-subtitle">Smart Crop & Soil Moisture Intelligence</div>
          </div>
        </div>

        <div className="nav-actions">
          <span
            style={{
              fontSize: '0.75rem',
              color: 'var(--text-muted)',
              display: 'flex',
              alignItems: 'center',
              gap: '4px',
            }}
          >
            Updated {lastUpdatedText}
          </span>

          <button
            type="button"
            className={`btn-secondary ${liveSimulationActive ? 'is-active' : ''}`}
            onClick={onToggleLiveSimulation}
            style={{
              borderColor: liveSimulationActive ? '#10b981' : undefined,
              color: liveSimulationActive ? '#34d399' : undefined,
            }}
            title="Toggle simulated real-time 5s IoT telemetry streaming"
            data-testid="toggle-simulation-btn"
          >
            <Radio size={15} className={liveSimulationActive ? 'dot-online' : ''} />
            {liveSimulationActive ? 'Streaming Live' : 'Live Stream Off'}
          </button>

          <button
            type="button"
            className="btn-primary"
            onClick={onRefresh}
            disabled={isRefreshing}
            data-testid="refresh-dashboard-btn"
          >
            <RefreshCw
              size={15}
              style={{
                animation: isRefreshing ? 'spin 1s linear infinite' : 'none',
              }}
            />
            {isRefreshing ? 'Refreshing...' : 'Refresh'}
          </button>

          <button
            type="button"
            className="btn-secondary"
            style={{ padding: '0.55rem' }}
            title="Alerts"
            data-testid="alerts-nav-btn"
          >
            <Bell size={16} />
          </button>
        </div>
      </div>

      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </header>
  );
};
