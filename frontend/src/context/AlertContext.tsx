import React, { createContext, useContext, useState, useEffect, useCallback, useMemo } from 'react';
import type { FieldAlert, NotificationChannelPreferences, ToastItem } from '../types/alert';
import type { FieldDashboardData } from '../types/dashboard';
import type { WeatherOutlookSummary } from '../types/weather';
import {
  getInitialMockAlerts,
  getDefaultChannelPreferences,
  evaluateFieldAlerts,
  resolveRecoveredAlerts,
} from '../utils/alertEvaluator';

interface AlertContextType {
  alerts: FieldAlert[];
  unreadCount: number;
  toasts: ToastItem[];
  preferences: NotificationChannelPreferences;
  isAlertsCenterOpen: boolean;
  isPreferencesOpen: boolean;
  isBellRinging: boolean;
  ringBell: () => void;
  refreshUnresolvedAlerts: () => void;
  setIsAlertsCenterOpen: (open: boolean) => void;
  setIsPreferencesOpen: (open: boolean) => void;
  markAsRead: (id: string) => void;
  markAllAsRead: () => void;
  dismissAlert: (id: string) => void;
  resolveAlert: (id: string, note?: string) => void;
  triggerNewAlert: (alert: Omit<FieldAlert, 'id' | 'timestamp' | 'isRead' | 'isDismissed'>) => void;
  evaluateAlerts: (fields: FieldDashboardData[], weather: WeatherOutlookSummary | null) => void;
  updatePreferences: (newPrefs: Partial<NotificationChannelPreferences>) => void;
  removeToast: (id: string) => void;
}

const STORAGE_ALERTS_KEY = 'agrisphere_alerts_data';
const STORAGE_PREFS_KEY = 'agrisphere_notification_preferences';

export const AlertContext = createContext<AlertContextType | undefined>(undefined);

export const AlertProvider: React.FC<{ children: React.ReactNode; initialAlerts?: FieldAlert[] }> = ({
  children,
  initialAlerts,
}) => {
  // Load alerts from initialAlerts prop, localStorage, or default mocks
  const [alerts, setAlerts] = useState<FieldAlert[]>(() => {
    if (initialAlerts) return initialAlerts;
    try {
      const stored = localStorage.getItem(STORAGE_ALERTS_KEY);
      if (stored) return JSON.parse(stored);
    } catch {
      // Fallback
    }
    return getInitialMockAlerts();
  });

  // Load channel preferences
  const [preferences, setPreferences] = useState<NotificationChannelPreferences>(() => {
    try {
      const stored = localStorage.getItem(STORAGE_PREFS_KEY);
      if (stored) return JSON.parse(stored);
    } catch {
      // Fallback
    }
    return getDefaultChannelPreferences();
  });

  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [isAlertsCenterOpen, setIsAlertsCenterOpen] = useState<boolean>(false);
  const [isPreferencesOpen, setIsPreferencesOpen] = useState<boolean>(false);
  const [isBellRinging, setIsBellRinging] = useState<boolean>(false);

  const ringBell = useCallback(() => {
    setIsBellRinging(true);
    setTimeout(() => {
      setIsBellRinging(false);
    }, 1200);
  }, []);

  // Sync alerts to localStorage
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_ALERTS_KEY, JSON.stringify(alerts));
    } catch {
      // Storage unavailable or full
    }
  }, [alerts]);

  // Sync preferences to localStorage
  const updatePreferences = useCallback((newPrefs: Partial<NotificationChannelPreferences>) => {
    setPreferences((prev) => {
      const updated = { ...prev, ...newPrefs };
      try {
        localStorage.setItem(STORAGE_PREFS_KEY, JSON.stringify(updated));
      } catch {
        // Storage unavailable
      }
      return updated;
    });
  }, []);

  // Compute unread badge count (only unresolved and active alerts)
  const unreadCount = useMemo(() => {
    return alerts.filter((a) => !a.isRead && !a.isDismissed && !a.isResolved).length;
  }, [alerts]);

  const removeToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  // Show positive resolution toast
  const showResolutionToast = useCallback(
    (alert: FieldAlert) => {
      if (!preferences.inAppEnabled) return;
      const toastId = `toast-res-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`;
      const newToast: ToastItem = {
        id: toastId,
        alert,
        createdAt: Date.now(),
        durationMs: 5000,
        isResolutionToast: true,
      };
      setToasts((prev) => [newToast, ...prev].slice(0, 5));
      setTimeout(() => removeToast(toastId), 5000);
    },
    [preferences.inAppEnabled, removeToast]
  );

  // Trigger toast with auto-dismiss
  const showToastForAlert = useCallback((alert: FieldAlert) => {
    // Only show toast if In-App notifications are enabled
    if (!preferences.inAppEnabled) return;

    // Check if user specified critical-only
    if (preferences.criticalOnly && alert.severity !== 'CRITICAL') return;

    const toastId = `toast-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`;
    const durationMs = alert.severity === 'CRITICAL' ? 7000 : 5000;

    const newToast: ToastItem = {
      id: toastId,
      alert,
      createdAt: Date.now(),
      durationMs,
    };

    setToasts((prev) => [newToast, ...prev].slice(0, 5)); // Keep max 5 active toasts

    setTimeout(() => {
      removeToast(toastId);
    }, durationMs);
  }, [preferences.inAppEnabled, preferences.criticalOnly, removeToast]);

  // Mark single alert as read
  const markAsRead = useCallback((id: string) => {
    setAlerts((prev) =>
      prev.map((a) => (a.id === id ? { ...a, isRead: true } : a))
    );
  }, []);

  // Mark all alerts as read -> resets unread badge to zero
  const markAllAsRead = useCallback(() => {
    setAlerts((prev) => prev.map((a) => ({ ...a, isRead: true })));
  }, []);

  // Dismiss alert
  const dismissAlert = useCallback((id: string) => {
    setAlerts((prev) =>
      prev.map((a) => (a.id === id ? { ...a, isDismissed: true, isRead: true } : a))
    );
  }, []);

  // Manually resolve alert (e.g. farmer applied irrigation, replaced sensor, or acknowledged recovery)
  const resolveAlert = useCallback(
    (id: string, note?: string) => {
      setAlerts((prev) =>
        prev.map((a) => {
          if (a.id === id) {
            const resolved: FieldAlert = {
              ...a,
              isResolved: true,
              isRead: true,
              resolvedAt: new Date().toISOString(),
              resolutionNote: note || 'Resolved by field manager.',
            };
            showResolutionToast(resolved);
            return resolved;
          }
          return a;
        })
      );
    },
    [showResolutionToast]
  );

  // Trigger brand new alert (e.g. from telemetry or simulated event)
  const triggerNewAlert = useCallback(
    (alertData: Omit<FieldAlert, 'id' | 'timestamp' | 'isRead' | 'isDismissed'>) => {
      const newAlert: FieldAlert = {
        ...alertData,
        id: `alert-${Date.now()}-${Math.random().toString(36).substring(2, 6)}`,
        timestamp: new Date().toISOString(),
        isRead: false,
        isDismissed: false,
      };

      setAlerts((prev) => [newAlert, ...prev]);
      ringBell();
      showToastForAlert(newAlert);
    },
    [showToastForAlert, ringBell]
  );

  // Refresh active unresolved alerts (rings bell, reactivates unread state, and displays reminder toast)
  const refreshUnresolvedAlerts = useCallback(() => {
    ringBell();
    setAlerts((prev) => {
      const activeUnresolved = prev.filter((a) => !a.isResolved && !a.isDismissed);
      if (activeUnresolved.length > 0) {
        // Show status reminder toast for the primary unresolved emergency
        const first = activeUnresolved[0];
        showToastForAlert({
          ...first,
          id: `refresh-${Date.now()}`,
          title: `[Active Alert] ${first.title}`,
        });
      }
      // Re-mark unresolved alerts as unread so bell badge re-activates
      return prev.map((a) =>
        !a.isResolved && !a.isDismissed && a.isRead ? { ...a, isRead: false } : a
      );
    });
  }, [ringBell, showToastForAlert]);

  const evaluateAlerts = useCallback(
    (fields: FieldDashboardData[], weather: WeatherOutlookSummary | null) => {
      setAlerts((prev) => {
        // 1. Check auto-resolution of active alerts when telemetry recovers
        const { updatedAlerts, newlyResolved } = resolveRecoveredAlerts(fields, weather, prev);
        newlyResolved.forEach((r) => showResolutionToast(r));

        // 2. Evaluate any brand new alerts
        const generated = evaluateFieldAlerts(fields, weather, updatedAlerts);
        if (generated.length > 0) {
          ringBell();
          generated.forEach((g) => showToastForAlert(g));
          return [...generated, ...updatedAlerts];
        }
        return updatedAlerts;
      });
    },
    [showToastForAlert, showResolutionToast, ringBell]
  );

  return (
    <AlertContext.Provider
      value={{
        alerts,
        unreadCount,
        toasts,
        preferences,
        isAlertsCenterOpen,
        isPreferencesOpen,
        isBellRinging,
        ringBell,
        refreshUnresolvedAlerts,
        setIsAlertsCenterOpen,
        setIsPreferencesOpen,
        markAsRead,
        markAllAsRead,
        dismissAlert,
        resolveAlert,
        triggerNewAlert,
        evaluateAlerts,
        updatePreferences,
        removeToast,
      }}
    >
      {children}
    </AlertContext.Provider>
  );
};

export const useAlerts = (): AlertContextType => {
  const context = useContext(AlertContext);
  if (!context) {
    throw new Error('useAlerts must be used within an AlertProvider');
  }
  return context;
};
