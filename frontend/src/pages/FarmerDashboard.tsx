import React, { useEffect, useState, useMemo, useCallback, useContext, useRef } from 'react';
import type { FieldDashboardData, FarmOverviewStats } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';
import { fetchFarmerDashboardData, simulateLiveTelemetryTick } from '../services/api';
import { computeOverviewStats } from '../services/mockData';
import { Navbar } from '../components/Navbar';
import { StatsOverview } from '../components/StatsOverview';
import { WeatherOutlookCard } from '../components/WeatherOutlookCard';
import { FieldCard } from '../components/FieldCard';
import { HistoricalMoistureChart } from '../components/HistoricalMoistureChart';
import { WaterBudgetSection } from '../components/WaterBudgetSection';
import { CropYieldPredictionSection } from '../components/CropYieldPredictionSection';
import { SeasonalSustainabilityAuditSection } from '../components/SeasonalSustainabilityAuditSection';
import { ToastNotificationContainer } from '../components/ToastNotificationContainer';
import { AlertsCenterModal } from '../components/AlertsCenterModal';
import { AlertPreferencesModal } from '../components/AlertPreferencesModal';
import { AlertContext, AlertProvider, useAlerts } from '../context/AlertContext';
import { DashboardSkeleton } from '../components/SkeletonLoaders';
import { Search, Filter, AlertCircle } from 'lucide-react';

const FarmerDashboardContent: React.FC = () => {
  const { evaluateAlerts, refreshUnresolvedAlerts, triggerNewAlert } = useAlerts();
  const [loading, setLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [fields, setFields] = useState<FieldDashboardData[]>([]);
  const [weather, setWeather] = useState<WeatherOutlookSummary | null>(null);
  const [stats, setStats] = useState<FarmOverviewStats | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date>(new Date());
  const refreshCountRef = useRef<number>(0);

  // Filter and Search States
  const [selectedCrop, setSelectedCrop] = useState<string>('ALL');
  const [selectedHealth, setSelectedHealth] = useState<string>('ALL');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [liveStreamActive, setLiveStreamActive] = useState<boolean>(false);
  const [selectedFieldForHistory, setSelectedFieldForHistory] = useState<string | null>(null);

  // Initial Data Fetch
  const loadDashboardData = useCallback(
    async (isManualRefresh = false, manualCount = 0) => {
      if (isManualRefresh) {
        setIsRefreshing(true);
      } else {
        setLoading(true);
      }

      try {
        const data = await fetchFarmerDashboardData();
        setFields(data.fields);
        setWeather(data.weather);
        setStats(data.stats);
        setLastUpdated(new Date());

        if (data.fields && data.fields.length > 0) {
          evaluateAlerts(data.fields, data.weather);
        }

        if (isManualRefresh) {
          // Re-evaluate and refresh notifications for any active unresolved emergency
          refreshUnresolvedAlerts();

          // If the user hits refresh several times (>= 2), simulate a live emergency event to show bell working!
          if (manualCount >= 2) {
            const simScenarios = [
              {
                fieldId: 'field-001',
                fieldName: 'North Pivot — Corn Alpha',
                type: 'ACUTE_DROUGHT_STRESS' as const,
                severity: 'CRITICAL' as const,
                title: 'Acute Moisture Drop Detected',
                message: 'Telemetry update: Soil moisture has plunged to 14.2% VWC under intense midday heat. Irrigation recommended immediately.',
                metricValue: '14.2% VWC (<15% critical)',
              },
              {
                fieldId: 'field-005',
                fieldName: 'West Terrace — Barley Field 3',
                type: 'FROST_WARNING' as const,
                severity: 'WARNING' as const,
                title: 'Late Cold Snap Warning',
                message: 'Microclimate weather station projects sub-zero freeze event (0.8°C) within the next 18 hours.',
                metricValue: '0.8°C Frost Hazard',
              },
              {
                fieldId: 'field-006',
                fieldName: 'South Valley — Soybean Pivot 1',
                type: 'HARDWARE_FAULT' as const,
                severity: 'WARNING' as const,
                title: 'Sensor Battery Low Fault',
                message: 'Field telemetry probe sensor-sb-006 battery dropped to 3.18V. Solar recharge failing.',
                metricValue: 'Battery Low: 3.18V',
              },
            ];

            const scenario = simScenarios[(manualCount - 2) % simScenarios.length];
            triggerNewAlert(scenario);
          }
        }
      } catch (err) {
        console.error('Failed to load farmer dashboard data:', err);
      } finally {
        setLoading(false);
        setIsRefreshing(false);
      }
    },
    [evaluateAlerts, refreshUnresolvedAlerts, triggerNewAlert]
  );

  useEffect(() => {
    loadDashboardData();
  }, [loadDashboardData]);

  // Live IoT telemetry streaming timer (simulates active field sensors)
  useEffect(() => {
    if (!liveStreamActive) return;

    const interval = setInterval(() => {
      setFields((prev) => {
        const updated = simulateLiveTelemetryTick(prev);
        setStats(computeOverviewStats(updated));
        evaluateAlerts(updated, weather);
        return updated;
      });
      setLastUpdated(new Date());
    }, 4000);

    return () => clearInterval(interval);
  }, [liveStreamActive, weather, evaluateAlerts]);

  // Handle manual refresh with optimistic visual feedback
  const handleRefresh = () => {
    refreshCountRef.current += 1;
    loadDashboardData(true, refreshCountRef.current);
  };

  // Filtered Fields List
  const filteredFields = useMemo(() => {
    return fields.filter((item) => {
      // Crop Filter
      if (selectedCrop !== 'ALL' && item.field.crop_type.toLowerCase() !== selectedCrop.toLowerCase()) {
        return false;
      }
      // Health Filter
      if (selectedHealth !== 'ALL' && item.sensorHealth.status !== selectedHealth) {
        return false;
      }
      // Text Search
      if (searchQuery.trim() !== '') {
        const query = searchQuery.toLowerCase();
        const matchesName = item.field.name.toLowerCase().includes(query);
        const matchesCrop = item.field.crop_type.toLowerCase().includes(query);
        const matchesSoil = item.field.soil_type.toLowerCase().includes(query);
        const matchesId = item.field.field_id.toLowerCase().includes(query);
        const matchesRegion = item.field.region?.toLowerCase().includes(query);
        return matchesName || matchesCrop || matchesSoil || matchesId || !!matchesRegion;
      }
      return true;
    });
  }, [fields, selectedCrop, selectedHealth, searchQuery]);

  // Available crop options
  const cropOptions = useMemo(() => {
    const set = new Set<string>();
    fields.forEach((f) => set.add(f.field.crop_type.toLowerCase()));
    return Array.from(set);
  }, [fields]);

  return (
    <div className="dashboard-page" data-testid="farmer-dashboard">
      <Navbar
        onRefresh={handleRefresh}
        isRefreshing={isRefreshing}
        liveSimulationActive={liveStreamActive}
        onToggleLiveSimulation={() => setLiveStreamActive((prev) => !prev)}
        lastUpdatedText={lastUpdated.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}
        onSelectField={(id) => setSelectedFieldForHistory(id)}
      />

      <main className="container dashboard-main">
        {loading ? (
          <DashboardSkeleton />
        ) : (
          <>
            {/* Overview Metric Tiles */}
            {stats && <StatsOverview stats={stats} />}

            {/* 7-Day Precision Weather Forecast Preview */}
            {weather && <WeatherOutlookCard outlook={weather} />}

            {/* Seasonal Water Permit Quota & Pumping Energy Budget (Issue #66) */}
            <WaterBudgetSection
              fieldId={fields[0]?.field.field_id || 'field-001'}
              fieldName={fields[0]?.field.name || 'North Pivot — Corn Alpha'}
              areaHectares={fields[0]?.field.area_hectares || 12.5}
            />

            {/* Controls & Filter Bar */}
            <div className="controls-bar" data-testid="dashboard-controls-bar">
              <div className="filter-group">
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)', display: 'flex', alignItems: 'center', gap: '4px' }}>
                  <Filter size={13} /> Crop:
                </span>
                <button
                  type="button"
                  className={`filter-chip ${selectedCrop === 'ALL' ? 'is-active' : ''}`}
                  onClick={() => setSelectedCrop('ALL')}
                  data-testid="filter-crop-all"
                >
                  All Crops
                </button>
                {cropOptions.map((crop) => (
                  <button
                    key={crop}
                    type="button"
                    className={`filter-chip ${selectedCrop === crop ? 'is-active' : ''}`}
                    onClick={() => setSelectedCrop(crop)}
                    data-testid={`filter-crop-${crop}`}
                    style={{ textTransform: 'capitalize' }}
                  >
                    {crop}
                  </button>
                ))}
              </div>

              <div className="filter-group">
                <span style={{ fontSize: '0.8rem', color: 'var(--text-muted)' }}>Status:</span>
                {(['ALL', 'Online', 'Delayed', 'Offline'] as const).map((status) => (
                  <button
                    key={status}
                    type="button"
                    className={`filter-chip ${selectedHealth === status ? 'is-active' : ''}`}
                    onClick={() => setSelectedHealth(status)}
                    data-testid={`filter-health-${status.toLowerCase()}`}
                  >
                    {status}
                  </button>
                ))}
              </div>

              <div className="search-box-wrapper">
                <Search size={14} className="search-icon" />
                <input
                  type="text"
                  className="search-input"
                  placeholder="Search field, crop, or soil..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  data-testid="search-input"
                />
              </div>
            </div>

            {/* Fields Header */}
            <div className="fields-section-header">
              <h2 className="section-title">
                Active Monitored Fields
                <span className="field-count-pill" data-testid="field-count-badge">
                  {filteredFields.length} of {fields.length} Active
                </span>
              </h2>
            </div>

            {/* Fields Grid */}
            {filteredFields.length > 0 ? (
              <div className="fields-grid" data-testid="fields-grid">
                {filteredFields.map((fieldData) => (
                  <FieldCard
                    key={fieldData.field.field_id}
                    data={fieldData}
                    onSelectField={(id) => setSelectedFieldForHistory(id)}
                  />
                ))}
              </div>
            ) : (
              <div className="empty-state" data-testid="empty-fields-state">
                <div className="empty-state-icon">
                  <AlertCircle size={28} />
                </div>
                <h3 className="empty-state-title">No Fields Match Current Filters</h3>
                <p className="empty-state-desc">
                  Try adjusting your crop or connection status filter, or clear your search keyword.
                </p>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => {
                    setSelectedCrop('ALL');
                    setSelectedHealth('ALL');
                    setSearchQuery('');
                  }}
                  style={{ marginTop: '0.5rem' }}
                >
                  Clear All Filters
                </button>
              </div>
            )}

            {/* Story 7: ML Crop Yield Forecast & What-If Climate Simulation */}
            <div style={{ marginTop: '2rem' }}>
              <CropYieldPredictionSection />
            </div>

            {/* Story 20: Seasonal Water Efficiency & Sustainability Audit */}
            <SeasonalSustainabilityAuditSection
              fieldId={fields[0]?.field.field_id || 'field-001'}
            />
          </>
        )}

        {/* Historical Moisture & Irrigation Analysis Modal (Issue #58) */}
        {selectedFieldForHistory && (
          <HistoricalMoistureChart
            fieldId={selectedFieldForHistory}
            field={fields.find((f) => f.field.field_id === selectedFieldForHistory)?.field}
            onClose={() => setSelectedFieldForHistory(null)}
          />
        )}

        {/* Real-Time Emergency Alerts & Toast Notification System (Issue #48 / Story 10) */}
        <ToastNotificationContainer onSelectField={(id) => setSelectedFieldForHistory(id)} />
        <AlertsCenterModal onSelectField={(id) => setSelectedFieldForHistory(id)} />
        <AlertPreferencesModal />
      </main>
    </div>
  );
};

export const FarmerDashboard: React.FC = () => {
  const existingAlertContext = useContext(AlertContext);
  if (existingAlertContext) {
    return <FarmerDashboardContent />;
  }
  return (
    <AlertProvider>
      <FarmerDashboardContent />
    </AlertProvider>
  );
};
