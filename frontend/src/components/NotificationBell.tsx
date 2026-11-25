import React, { useState, useRef, useEffect } from 'react';
import { Bell, CheckCheck, Settings, ExternalLink, AlertTriangle, AlertOctagon, Info, Zap } from 'lucide-react';
import { useAlerts } from '../context/AlertContext';

interface NotificationBellProps {
  onSelectField?: (fieldId: string) => void;
}

export const NotificationBell: React.FC<NotificationBellProps> = ({ onSelectField }) => {
  const {
    alerts,
    unreadCount,
    markAllAsRead,
    markAsRead,
    setIsAlertsCenterOpen,
    setIsPreferencesOpen,
    isBellRinging,
    triggerNewAlert,
  } = useAlerts();

  const [isOpen, setIsOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  // Close dropdown on click outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsOpen(false);
      }
    };

    if (isOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isOpen]);

  const activeAlerts = alerts.filter((a) => !a.isDismissed);
  const recentAlerts = activeAlerts.slice(0, 4);

  return (
    <div className="notification-bell-wrapper" ref={dropdownRef}>
      <button
        type="button"
        className={`btn-secondary notification-bell-btn ${isOpen ? 'is-active' : ''} ${
          isBellRinging ? 'is-ringing' : ''
        }`}
        onClick={() => setIsOpen((prev) => !prev)}
        title="Field Emergency Notifications"
        data-testid="notification-bell"
        id="alerts-nav-btn"
        aria-label={`Notifications, ${unreadCount} unread`}
      >
        <Bell size={17} />
        {unreadCount > 0 && (
          <span
            className={`notification-badge ${isBellRinging ? 'badge-bounce' : ''}`}
            data-testid="notification-badge"
          >
            {unreadCount > 9 ? '9+' : unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div className="notification-dropdown-menu" data-testid="notification-dropdown">
          {/* Dropdown Header */}
          <div className="notification-dropdown-header">
            <div className="dropdown-title-group">
              <span className="dropdown-title">Field Notifications</span>
              {unreadCount > 0 ? (
                <span className="dropdown-unread-pill">{unreadCount} New</span>
              ) : (
                <span className="dropdown-all-read-pill">All Caught Up</span>
              )}
            </div>

            <div className="dropdown-header-actions">
              <button
                type="button"
                className="dropdown-test-alert-btn"
                onClick={() => {
                  triggerNewAlert({
                    fieldId: 'field-001',
                    fieldName: 'North Pivot — Corn Alpha',
                    type: 'ACUTE_DROUGHT_STRESS',
                    severity: 'CRITICAL',
                    title: 'Live Simulated Drought Emergency',
                    message: 'Soil moisture dropped to 13.8% VWC. Irrigation pump recommended.',
                    metricValue: '13.8% VWC (<15%)',
                  });
                }}
                data-testid="test-alert-event-btn"
                title="Simulate a live emergency alert to test bell"
              >
                <Zap size={12} color="#f59e0b" />
                <span>Test Alert</span>
              </button>

              {unreadCount > 0 && (
                <button
                  type="button"
                  className="dropdown-action-btn"
                  onClick={() => {
                    markAllAsRead();
                  }}
                  data-testid="mark-all-read-btn"
                  title="Mark all as read"
                >
                  <CheckCheck size={13} />
                  <span>Mark All Read</span>
                </button>
              )}
              <button
                type="button"
                className="dropdown-icon-btn"
                onClick={() => {
                  setIsOpen(false);
                  setIsPreferencesOpen(true);
                }}
                data-testid="open-preferences-btn"
                title="Notification Settings"
              >
                <Settings size={14} />
              </button>
            </div>
          </div>

          {/* Quick Alerts List */}
          <div className="dropdown-alerts-list">
            {recentAlerts.length > 0 ? (
              recentAlerts.map((alert) => {
                const isCritical = alert.severity === 'CRITICAL';
                const isWarning = alert.severity === 'WARNING';

                return (
                  <div
                    key={alert.id}
                    className={`dropdown-alert-item ${!alert.isRead ? 'is-unread' : ''} ${
                      isCritical ? 'severity-critical' : isWarning ? 'severity-warning' : 'severity-info'
                    }`}
                    onClick={() => {
                      markAsRead(alert.id);
                      if (onSelectField) {
                        onSelectField(alert.fieldId);
                        setIsOpen(false);
                      }
                    }}
                    data-testid={`alert-item-${alert.id}`}
                  >
                    <div
                      className={`dropdown-alert-icon ${
                        isCritical ? 'icon-critical' : isWarning ? 'icon-warning' : 'icon-info'
                      }`}
                    >
                      {isCritical ? (
                        <AlertOctagon size={16} color="#ef4444" />
                      ) : isWarning ? (
                        <AlertTriangle size={16} color="#f59e0b" />
                      ) : (
                        <Info size={16} color="#38bdf8" />
                      )}
                    </div>

                    <div className="dropdown-alert-content">
                      <div className="dropdown-alert-top">
                        <span className="dropdown-alert-field">{alert.fieldName}</span>
                        <span className="dropdown-alert-time">
                          {new Date(alert.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                        </span>
                      </div>
                      <span className="dropdown-alert-title">{alert.title}</span>
                      <span className="dropdown-alert-metric">{alert.metricValue}</span>
                    </div>

                    {!alert.isRead && <span className="unread-dot" />}
                  </div>
                );
              })
            ) : (
              <div className="dropdown-empty-state">
                <p>No active emergencies or alerts.</p>
              </div>
            )}
          </div>

          {/* Dropdown Footer */}
          <div className="notification-dropdown-footer">
            <button
              type="button"
              className="view-all-alerts-btn"
              onClick={() => {
                setIsOpen(false);
                setIsAlertsCenterOpen(true);
              }}
              data-testid="open-alerts-center-btn"
            >
              <span>Open Alerts Center</span>
              <ExternalLink size={13} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
