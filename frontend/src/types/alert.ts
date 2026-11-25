export type AlertSeverity = 'CRITICAL' | 'WARNING' | 'INFO';

export type AlertType =
  | 'ACUTE_DROUGHT_STRESS'
  | 'FROST_WARNING'
  | 'WATERLOGGING'
  | 'HARDWARE_FAULT';

export interface FieldAlert {
  id: string;
  fieldId: string;
  fieldName: string;
  type: AlertType;
  severity: AlertSeverity;
  title: string;
  message: string;
  metricValue: string;
  timestamp: string; // ISO date string
  isRead: boolean;
  isDismissed: boolean;
  isResolved?: boolean;
  resolvedAt?: string;
  resolutionNote?: string;
}

export interface NotificationChannelPreferences {
  inAppEnabled: boolean;
  emailEnabled: boolean;
  smsEnabled: boolean; // Noted as disabled per user instruction
  emailAddress: string;
  phoneNumber?: string;
  criticalOnly: boolean;
  droughtStressAlerts: boolean;
  frostRiskAlerts: boolean;
  waterloggingAlerts: boolean;
  hardwareFaultAlerts: boolean;
}

export interface ToastItem {
  id: string;
  alert: FieldAlert;
  createdAt: number;
  durationMs: number;
  isResolutionToast?: boolean;
}
