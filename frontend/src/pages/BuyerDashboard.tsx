import React, { useEffect, useState } from 'react';
import { ShieldCheck, Lock, BarChart3, LogOut, RefreshCw, Sprout } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

interface MarketRegionRow {
  region: string;
  crop_type: string;
  farm_count: number;
  field_count: number;
  total_area_ha: number;
  forecast_field_count: number;
  avg_predicted_yield_t_per_ha: number | null;
  expected_tonnage_p50: number | null;
  harvest_window_start: string | null;
  harvest_window_end: string | null;
}

interface MarketSummaryOut {
  generated_at: string;
  min_farmers_per_group: number;
  suppressed_groups: number;
  regions: MarketRegionRow[];
}

export const BuyerDashboard: React.FC = () => {
  const { user, logout } = useAuth();
  const [summary, setSummary] = useState<MarketSummaryOut | null>(null);
  const [fieldsStatus, setFieldsStatus] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadBuyerData = async () => {
    if (!user) return;
    setLoading(true);
    setError(null);
    const headers = { Authorization: `Bearer ${user.access_token}` };

    try {
      const [marketRes, fieldsRes] = await Promise.all([
        fetch('/api/v1/market/regional-summary', { headers }),
        fetch('/api/v1/fields', { headers }),
      ]);
      setFieldsStatus(fieldsRes.status);

      if (marketRes.status === 401) {
        logout();
        return;
      }

      if (!marketRes.ok) {
        throw new Error(`HTTP ${marketRes.status} loading regional market summary`);
      }
      const data: MarketSummaryOut = await marketRes.json();
      setSummary(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load market summary');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadBuyerData();
  }, [user?.access_token]);

  return (
    <div style={{ minHeight: '100vh', background: 'var(--bg-primary, #0b1120)', color: 'var(--text-primary, #f8fafc)' }}>
      {/* Top Navbar */}
      <header className="navbar">
        <div className="container navbar-content">
          <div className="brand-group">
            <div className="brand-logo-icon">
              <Sprout size={24} />
            </div>
            <div>
              <h1 className="brand-title">Agrisphere Precision</h1>
              <div className="brand-subtitle">Buyer Regional Market Portal</div>
            </div>
          </div>

          <div className="nav-actions">
            <span
              style={{
                fontSize: '0.75rem',
                fontWeight: 600,
                padding: '4px 10px',
                borderRadius: '999px',
                background: 'rgba(59, 130, 246, 0.15)',
                color: '#60a5fa',
                border: '1px solid rgba(59, 130, 246, 0.35)',
              }}
            >
              BUYER · {user?.email}
            </span>

            <button
              type="button"
              className="btn-secondary"
              onClick={loadBuyerData}
              disabled={loading}
            >
              <RefreshCw size={15} style={{ animation: loading ? 'spin 1s linear infinite' : 'none' }} />
              Refresh
            </button>

            <button type="button" className="btn-secondary" onClick={logout}>
              <LogOut size={15} />
              Sign Out
            </button>
          </div>
        </div>
      </header>

      <main className="container" style={{ paddingTop: '28px', paddingBottom: '48px', display: 'grid', gap: '20px' }}>
        {/* RBAC Enforcement Banner */}
        <section
          style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(59, 130, 246, 0.35)',
            borderRadius: '14px',
            padding: '20px 24px',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '16px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '14px', maxWidth: '720px' }}>
            <div
              style={{
                padding: '10px',
                borderRadius: '10px',
                background: 'rgba(59, 130, 246, 0.15)',
                color: '#60a5fa',
              }}
            >
              <ShieldCheck size={22} />
            </div>
            <div>
              <h2 style={{ margin: 0, fontSize: '1.1rem', fontWeight: 700 }}>
                Buyer View — Least-Privilege RBAC Enforced
              </h2>
              <p style={{ margin: '6px 0 0', fontSize: '0.88rem', color: '#94a3b8', lineHeight: 1.5 }}>
                Buyers cannot access private farm fields, soil moisture probes, water permits, or irrigation schedules.
                You only see k-anonymized regional supply summaries.
              </p>
            </div>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '8px',
              padding: '8px 14px',
              borderRadius: '10px',
              background: fieldsStatus === 403 ? 'rgba(239, 68, 68, 0.12)' : 'rgba(100, 116, 139, 0.15)',
              border: `1px solid ${fieldsStatus === 403 ? 'rgba(239, 68, 68, 0.4)' : 'rgba(148, 163, 184, 0.3)'}`,
              fontSize: '0.82rem',
              fontWeight: 600,
              color: fieldsStatus === 403 ? '#fca5a5' : '#cbd5e1',
            }}
          >
            <Lock size={15} />
            <span>
              Private Fields API (<code>/api/v1/fields</code>):{' '}
              {fieldsStatus !== null
                ? `HTTP ${fieldsStatus} ${fieldsStatus === 403 ? 'Forbidden' : fieldsStatus === 401 ? 'Unauthorized' : ''}`
                : 'Checking...'}
            </span>
          </div>
        </section>

        {/* Regional Market Summary */}
        <section
          style={{
            background: 'rgba(15, 23, 42, 0.85)',
            border: '1px solid rgba(148, 163, 184, 0.18)',
            borderRadius: '14px',
            padding: '22px 24px',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px', flexWrap: 'wrap', gap: '12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <BarChart3 size={20} color="#34d399" />
              <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700 }}>
                Anonymized Regional Crop Supply Summary
              </h3>
            </div>
            {summary && (
              <div style={{ fontSize: '0.8rem', color: '#94a3b8' }}>
                k-Anonymity threshold: <strong>{summary.min_farmers_per_group} farmers/group</strong> · Suppressed groups:{' '}
                <strong>{summary.suppressed_groups}</strong>
              </div>
            )}
          </div>

          {loading ? (
            <p style={{ color: '#94a3b8', fontSize: '0.9rem' }}>Loading regional market summary...</p>
          ) : error ? (
            <p style={{ color: '#f87171', fontSize: '0.9rem' }}>{error}</p>
          ) : summary && summary.regions.length > 0 ? (
            <>
              <div style={{ overflowX: 'auto' }}>
                <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.88rem' }}>
                  <thead>
                    <tr style={{ borderBottom: '1px solid rgba(148, 163, 184, 0.2)', textAlign: 'left', color: '#94a3b8' }}>
                      <th style={{ padding: '10px 12px' }}>Region</th>
                      <th style={{ padding: '10px 12px' }}>Crop</th>
                      <th style={{ padding: '10px 12px' }}>Farms</th>
                      <th style={{ padding: '10px 12px' }}>Fields</th>
                      <th style={{ padding: '10px 12px' }}>Total Area (ha)</th>
                      <th style={{ padding: '10px 12px' }}>Avg Yield (t/ha)</th>
                      <th style={{ padding: '10px 12px' }}>Expected P50 (t)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.regions.map((row, i) => (
                      <tr key={`${row.region}-${row.crop_type}-${i}`} style={{ borderBottom: '1px solid rgba(148, 163, 184, 0.1)' }}>
                        <td style={{ padding: '10px 12px', fontWeight: 600 }}>{row.region}</td>
                        <td style={{ padding: '10px 12px', textTransform: 'capitalize' }}>{row.crop_type}</td>
                        <td style={{ padding: '10px 12px' }}>{row.farm_count}</td>
                        <td style={{ padding: '10px 12px' }}>{row.field_count}</td>
                        <td style={{ padding: '10px 12px' }}>{row.total_area_ha}</td>
                        <td style={{ padding: '10px 12px' }}>{row.avg_predicted_yield_t_per_ha ?? '—'}</td>
                        <td style={{ padding: '10px 12px' }}>{row.expected_tonnage_p50 ?? '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {summary.suppressed_groups > 0 && (
                <div
                  style={{
                    marginTop: '14px',
                    padding: '12px 14px',
                    borderRadius: '10px',
                    background: 'rgba(30, 41, 59, 0.55)',
                    border: '1px dashed rgba(148, 163, 184, 0.28)',
                    color: '#94a3b8',
                    fontSize: '0.82rem',
                    lineHeight: 1.5,
                  }}
                >
                  <strong style={{ color: '#cbd5e1' }}>k-Anonymity Privacy Filter:</strong> Only regional crop groups with at least{' '}
                  <code>{summary.min_farmers_per_group}</code> independent farmers are shown above.{' '}
                  <strong>{summary.suppressed_groups}</strong> smaller crop group(s) are suppressed so individual farm yields cannot be inferred.
                </div>
              )}
            </>
          ) : (
            <div
              style={{
                padding: '18px',
                borderRadius: '10px',
                background: 'rgba(30, 41, 59, 0.6)',
                border: '1px dashed rgba(148, 163, 184, 0.3)',
                color: '#cbd5e1',
                fontSize: '0.88rem',
                lineHeight: 1.55,
              }}
            >
              <strong>Privacy Protection Active:</strong> No regional crop groups currently meet the minimum{' '}
              <code>{summary?.min_farmers_per_group ?? 3}</code>-farmer k-anonymity threshold (
              <code>{summary?.suppressed_groups ?? 0}</code> small farm group(s) suppressed to protect individual farmer privacy).
            </div>
          )}
        </section>
      </main>
    </div>
  );
};
