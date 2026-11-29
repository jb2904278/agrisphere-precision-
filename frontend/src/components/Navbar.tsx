import React from 'react';
import { Sprout, RefreshCw, Radio, LogOut } from 'lucide-react';
import { NotificationBell } from './NotificationBell';
import { useOptionalAuth } from '../context/AuthContext';

interface NavbarProps {
  onRefresh: () => void;
  isRefreshing: boolean;
  liveSimulationActive: boolean;
  onToggleLiveSimulation: () => void;
  lastUpdatedText: string;
  onSelectField?: (fieldId: string) => void;
}

export const Navbar: React.FC<NavbarProps> = ({
  onRefresh,
  isRefreshing,
  liveSimulationActive,
  onToggleLiveSimulation,
  lastUpdatedText,
  onSelectField,
}) => {
  const auth = useOptionalAuth();
  const user = auth?.user ?? null;
  const logout = auth?.logout ?? (() => {});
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

          {/* Real-Time Notification Bell & Badge (Issue #48 / Story 10) */}
          <NotificationBell onSelectField={onSelectField} />

          {/* Logged-in user chip + logout */}
          {user && (
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
              <span style={{
                fontSize: '0.75rem',
                backgroundColor: 'rgba(16,185,129,0.12)',
                border: '1px solid rgba(16,185,129,0.25)',
                color: '#10b981',
                borderRadius: '20px',
                padding: '3px 10px',
                fontWeight: 600,
                whiteSpace: 'nowrap' as const,
              }}>
                {user.role}
              </span>
              <button
                type="button"
                onClick={logout}
                title="Sign out"
                style={{
                  background: 'none',
                  border: '1px solid rgba(239,68,68,0.3)',
                  borderRadius: '8px',
                  color: '#ef4444',
                  cursor: 'pointer',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '4px',
                  padding: '5px 10px',
                  fontSize: '0.78rem',
                }}
              >
                <LogOut size={13} /> Sign out
              </button>
            </div>
          )}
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
