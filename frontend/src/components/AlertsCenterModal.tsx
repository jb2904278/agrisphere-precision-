import React, { useState, useMemo } from 'react';
import {
  X,
  CheckCheck,
  Filter,
  AlertOctagon,
  AlertTriangle,
  AlertCircle,
  Clock,
  ExternalLink,
  Trash2,
  Check,
  Settings,
  ShieldAlert,
  Flame,
  CloudSnow,
  Droplets,
  Cpu,
  CheckCircle2,
} from 'lucide-react';
import { useAlerts } from '../context/AlertContext';
import type { AlertSeverity, AlertType } from '../types/alert';

interface AlertsCenterModalProps {
  onSelectField?: (fieldId: string) => void;
}

export const AlertsCenterModal: React.FC<AlertsCenterModalProps> = ({ onSelectField }) => {
  const {
    alerts,
    unreadCount,
    isAlertsCenterOpen,
    setIsAlertsCenterOpen,
    setIsPreferencesOpen,
    markAsRead,
    markAllAsRead,
    dismissAlert,
    resolveAlert,
  } = useAlerts();

  // Primary status filter: UNRESOLVED vs RESOLVED vs ALL
  const [selectedStatus, setSelectedStatus] = useState<'UNRESOLVED' | 'RESOLVED' | 'ALL'>('UNRESOLVED');
  const [selectedSeverity, setSelectedSeverity] = useState<string>('ALL');
  const [selectedType, setSelectedType] = useState<string>('ALL');

  const unresolvedCount = useMemo(
    () => alerts.filter((a) => !a.isDismissed && !a.isResolved).length,
    [alerts]
  );
  const resolvedCount = useMemo(
    () => alerts.filter((a) => !a.isDismissed && a.isResolved).length,
    [alerts]
  );
  const allCount = useMemo(() => alerts.filter((a) => !a.isDismissed).length, [alerts]);

  const visibleAlerts = useMemo(() => {
    return alerts
      .filter((a) => !a.isDismissed)
      .filter((a) => {
        // Main filter: Unresolved vs Resolved vs All
        if (selectedStatus === 'UNRESOLVED' && a.isResolved) return false;
        if (selectedStatus === 'RESOLVED' && !a.isResolved) return false;
        // Secondary filters
        if (selectedSeverity !== 'ALL' && a.severity !== selectedSeverity) return false;
        if (selectedType !== 'ALL' && a.type !== selectedType) return false;
        return true;
      });
  }, [alerts, selectedStatus, selectedSeverity, selectedType]);

  if (!isAlertsCenterOpen) return null;

  const getAlertIcon = (type: AlertType, severity: AlertSeverity) => {
    if (severity === 'CRITICAL') {
      if (type === 'FROST_WARNING') return <CloudSnow size={18} className="critical-icon" color="#ef4444" />;
      if (type === 'ACUTE_DROUGHT_STRESS') return <Flame size={18} className="critical-icon" color="#ef4444" />;
      return <AlertOctagon size={18} className="critical-icon" color="#ef4444" />;
    }
    if (severity === 'WARNING') {
      if (type === 'WATERLOGGING') return <Droplets size={18} color="#f59e0b" />;
      return <AlertTriangle size={18} color="#f59e0b" />;
    }
    return <Cpu size={18} color="#38bdf8" />;
  };

  return (
    <div className="alerts-center-overlay" data-testid="alerts-center-modal">
      <div className="alerts-center-dialog">
        {/* Modal Header */}
        <div className="alerts-modal-header">
          <div className="alerts-header-title-box">
            <div className="alerts-badge-icon">
              <ShieldAlert size={20} color="#ef4444" />
            </div>
            <div>
              <div className="alerts-title-row">
                <h2 className="alerts-center-title">Field Emergency Alerts Center</h2>
                {unreadCount > 0 ? (
                  <span className="unread-counter-pill" data-testid="alerts-unread-counter">
                    {unreadCount} Unread
                  </span>
                ) : (
                  <span className="all-clear-pill">All Caught Up</span>
                )}
              </div>
              <p className="alerts-center-subtitle">
                Real-time acute moisture stress, frost hazards, over-watering, and telemetry faults.
              </p>
            </div>
          </div>

          <div className="alerts-header-actions">
            {unreadCount > 0 && (
              <button
                type="button"
                className="btn-mark-all-read"
                onClick={markAllAsRead}
                data-testid="mark-all-read-btn"
                title="Mark all notifications as read"
              >
                <CheckCheck size={15} />
                <span>Mark All Read</span>
              </button>
            )}

            <button
              type="button"
              className="btn-icon-square"
              onClick={() => setIsPreferencesOpen(true)}
              data-testid="alerts-open-preferences-btn"
              title="Channel Preferences"
            >
              <Settings size={16} />
            </button>

            <button
              type="button"
              className="btn-icon-square"
              onClick={() => setIsAlertsCenterOpen(false)}
              data-testid="close-alerts-modal-btn"
              aria-label="Close Alerts Center"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* Main Filter: Resolution Status (Unresolved vs Resolved vs All) */}
        <div className="alerts-filter-bar">
          <div className="filter-status-tabs" data-testid="status-filter-tabs">
            <button
              type="button"
              className={`status-tab-btn ${selectedStatus === 'UNRESOLVED' ? 'is-active is-unresolved' : ''}`}
              onClick={() => setSelectedStatus('UNRESOLVED')}
              data-testid="filter-status-unresolved"
            >
              <AlertCircle size={15} />
              <span>Unresolved Emergencies</span>
              <span className="status-badge-count count-unresolved">{unresolvedCount}</span>
            </button>

            <button
              type="button"
              className={`status-tab-btn ${selectedStatus === 'RESOLVED' ? 'is-active is-resolved' : ''}`}
              onClick={() => setSelectedStatus('RESOLVED')}
              data-testid="filter-status-resolved"
            >
              <CheckCircle2 size={15} />
              <span>Resolved Alerts</span>
              <span className="status-badge-count count-resolved">{resolvedCount}</span>
            </button>

            <button
              type="button"
              className={`status-tab-btn ${selectedStatus === 'ALL' ? 'is-active is-all' : ''}`}
              onClick={() => setSelectedStatus('ALL')}
              data-testid="filter-status-all"
            >
              <span>All Alerts</span>
              <span className="status-badge-count count-neutral">{allCount}</span>
            </button>
          </div>

          {/* Secondary Sub-filters: Severity & Trigger Type */}
          <div className="filter-secondary-group">
            <div className="filter-chip-group">
              <span className="filter-label">
                <Filter size={13} /> Severity:
              </span>
              {(['ALL', 'CRITICAL', 'WARNING', 'INFO'] as const).map((sev) => {
                const count = alerts.filter(
                  (a) =>
                    !a.isDismissed &&
                    (selectedStatus === 'ALL' ||
                      (selectedStatus === 'UNRESOLVED' && !a.isResolved) ||
                      (selectedStatus === 'RESOLVED' && a.isResolved)) &&
                    (sev === 'ALL' || a.severity === sev)
                ).length;
                return (
                  <button
                    key={sev}
                    type="button"
                    className={`filter-chip ${selectedSeverity === sev ? 'is-active' : ''}`}
                    onClick={() => setSelectedSeverity(sev)}
                    data-testid={`filter-severity-${sev.toLowerCase()}`}
                  >
                    {sev === 'ALL' ? 'All' : sev}
                    <span className="filter-count">({count})</span>
                  </button>
                );
              })}
            </div>

            <div className="filter-chip-group">
              <span className="filter-label">Trigger:</span>
              <select
                className="alert-trigger-select"
                value={selectedType}
                onChange={(e) => setSelectedType(e.target.value)}
                data-testid="filter-trigger-select"
              >
                <option value="ALL">All Triggers</option>
                <option value="ACUTE_DROUGHT_STRESS">Acute Drought Stress</option>
                <option value="FROST_WARNING">Frost Freeze Risk</option>
                <option value="WATERLOGGING">Waterlogging Saturation</option>
                <option value="HARDWARE_FAULT">Hardware / Battery Fault</option>
              </select>
            </div>
          </div>
        </div>

        {/* Alerts List */}
        <div className="alerts-center-body" data-testid="alerts-list">
          {visibleAlerts.length > 0 ? (
            visibleAlerts.map((alert) => {
              const isCritical = alert.severity === 'CRITICAL';
              const isWarning = alert.severity === 'WARNING';

              return (
                <div
                  key={alert.id}
                  className={`alert-card ${!alert.isRead ? 'is-unread' : ''} ${
                    isCritical
                      ? 'critical-alert-card'
                      : isWarning
                      ? 'warning-alert-card'
                      : 'info-alert-card'
                  }`}
                  data-testid={`alert-card-${alert.id}`}
                  data-severity={alert.severity}
                >
                  {/* Left Icon */}
                  <div
                    className={`alert-card-icon ${
                      isCritical ? 'critical-icon-box' : isWarning ? 'warning-icon-box' : 'info-icon-box'
                    }`}
                  >
                    {getAlertIcon(alert.type, alert.severity)}
                  </div>

                  {/* Body Content */}
                  <div className="alert-card-main">
                    <div className="alert-meta-row">
                      <div className="alert-tags-group">
                        <span
                          className={`severity-tag ${
                            isCritical
                              ? 'severity-tag-critical'
                              : isWarning
                              ? 'severity-tag-warning'
                              : 'severity-tag-info'
                          }`}
                          data-testid={`severity-tag-${alert.severity.toLowerCase()}`}
                        >
                          {alert.severity}
                        </span>
                        <span className="alert-field-name">{alert.fieldName}</span>
                      </div>

                      <div className="alert-timestamp">
                        <Clock size={12} />
                        <span>{new Date(alert.timestamp).toLocaleString()}</span>
                      </div>
                    </div>

                    <h3 className="alert-headline">{alert.title}</h3>
                    <p className="alert-description">{alert.message}</p>

                    <div className="alert-bottom-row">
                      <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                        <span className="alert-metric-pill" data-testid="alert-metric-value">
                          {alert.metricValue}
                        </span>
                        {alert.isResolved && (
                          <span className="resolved-status-tag" data-testid="alert-resolved-tag">
                            <CheckCircle2 size={12} /> Resolved
                          </span>
                        )}
                      </div>

                      <div className="alert-actions-group">
                        {/* Direct link to affected field */}
                        <button
                          type="button"
                          className="btn-link-action"
                          onClick={() => {
                            if (onSelectField) {
                              onSelectField(alert.fieldId);
                              setIsAlertsCenterOpen(false);
                            }
                          }}
                          data-testid="inspect-field-btn"
                          title="Navigate directly to affected field"
                        >
                          <span>Inspect Field</span>
                          <ExternalLink size={13} />
                        </button>

                        {!alert.isResolved && (
                          <button
                            type="button"
                            className="btn-resolve-action"
                            onClick={() => resolveAlert(alert.id, 'Resolved via Alerts Center action.')}
                            data-testid="resolve-alert-modal-btn"
                            title="Mark emergency condition as resolved"
                          >
                            <CheckCircle2 size={13} />
                            <span>Resolve</span>
                          </button>
                        )}

                        {!alert.isRead && (
                          <button
                            type="button"
                            className="btn-mark-read"
                            onClick={() => markAsRead(alert.id)}
                            data-testid="mark-read-btn"
                            title="Mark as read"
                          >
                            <Check size={13} />
                            <span>Read</span>
                          </button>
                        )}

                        <button
                          type="button"
                          className="btn-dismiss"
                          onClick={() => dismissAlert(alert.id)}
                          data-testid="dismiss-alert-btn"
                          title="Dismiss alert"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="alerts-empty-view" data-testid="empty-alerts-view">
              <ShieldAlert size={36} color="#10b981" />
              <h3>No Emergency Alerts</h3>
              <p>All monitored fields are operating within safe agronomic parameters.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
