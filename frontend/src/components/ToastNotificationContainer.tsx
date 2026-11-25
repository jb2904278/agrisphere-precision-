import React from 'react';
import { AlertOctagon, AlertTriangle, Info, X, ExternalLink, CheckCircle2 } from 'lucide-react';
import { useAlerts } from '../context/AlertContext';

interface ToastNotificationContainerProps {
  onSelectField?: (fieldId: string) => void;
}

export const ToastNotificationContainer: React.FC<ToastNotificationContainerProps> = ({
  onSelectField,
}) => {
  const { toasts, removeToast, setIsAlertsCenterOpen } = useAlerts();

  if (toasts.length === 0) return null;

  return (
    <div className="toast-notification-viewport" data-testid="toast-container" aria-live="polite">
      {toasts.map((toast) => {
        const { alert, isResolutionToast } = toast;
        const isCritical = alert.severity === 'CRITICAL';
        const isWarning = alert.severity === 'WARNING';

        return (
          <div
            key={toast.id}
            className={`alert-toast-card ${
              isResolutionToast
                ? 'toast-resolved'
                : isCritical
                ? 'toast-critical'
                : isWarning
                ? 'toast-warning'
                : 'toast-info'
            }`}
            data-testid="alert-toast"
            data-severity={isResolutionToast ? 'RESOLVED' : alert.severity}
            role="alert"
          >
            {/* Left Severity Icon */}
            <div
              className={`toast-icon-box ${
                isResolutionToast
                  ? 'toast-icon-resolved'
                  : isCritical
                  ? 'toast-icon-critical'
                  : isWarning
                  ? 'toast-icon-warning'
                  : 'toast-icon-info'
              }`}
            >
              {isResolutionToast ? (
                <CheckCircle2 size={20} color="#10b981" />
              ) : isCritical ? (
                <AlertOctagon size={20} className="critical-icon" color="#ef4444" />
              ) : isWarning ? (
                <AlertTriangle size={20} color="#f59e0b" />
              ) : (
                <Info size={20} color="#38bdf8" />
              )}
            </div>

            {/* Toast Main Content */}
            <div className="toast-content">
              <div className="toast-top-row">
                <span
                  className={`toast-severity-badge ${
                    isResolutionToast
                      ? 'badge-resolved'
                      : isCritical
                      ? 'badge-critical'
                      : isWarning
                      ? 'badge-warning'
                      : 'badge-info'
                  }`}
                >
                  {isResolutionToast ? 'RESOLVED' : `${alert.severity} EMERGENCY`}
                </span>
                <span className="toast-field-name">{alert.fieldName}</span>
              </div>

              <h4 className="toast-title">
                {isResolutionToast ? `Alert Resolved: ${alert.title}` : alert.title}
              </h4>
              <p className="toast-message">
                {isResolutionToast ? alert.resolutionNote || 'Condition normalized.' : alert.message}
              </p>

              <div className="toast-footer-row">
                <span className="toast-metric-pill">
                  {isResolutionToast ? 'SAFE OPTIMAL' : alert.metricValue}
                </span>

                <button
                  type="button"
                  className="toast-action-btn"
                  onClick={() => {
                    removeToast(toast.id);
                    if (onSelectField) {
                      onSelectField(alert.fieldId);
                    } else {
                      setIsAlertsCenterOpen(true);
                    }
                  }}
                  data-testid="toast-inspect-btn"
                >
                  <span>Inspect Field</span>
                  <ExternalLink size={12} />
                </button>
              </div>
            </div>

            {/* Close Button */}
            <button
              type="button"
              className="toast-dismiss-btn"
              onClick={() => removeToast(toast.id)}
              data-testid="toast-close-btn"
              aria-label="Dismiss toast"
            >
              <X size={15} />
            </button>
          </div>
        );
      })}
    </div>
  );
};

