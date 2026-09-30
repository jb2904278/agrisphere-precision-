import React from 'react';
import type { SensorHealthStatus } from '../types/telemetry';
import { computeSensorHealth } from '../services/mockData';

interface SensorHealthBadgeProps {
  status?: SensorHealthStatus;
  lastReadingTimestamp?: string;
  timeAgoText?: string;
  batteryVoltage?: number;
  deviceId?: string;
  compact?: boolean;
}

export const SensorHealthBadge: React.FC<SensorHealthBadgeProps> = ({
  status: propStatus,
  lastReadingTimestamp,
  timeAgoText: propTimeAgo,
  batteryVoltage,
  deviceId,
  compact = false,
}) => {
  // If timestamp is provided, compute live status according to business logic:
  // <= 60m: Online (green pulsing)
  // 60m - 120m: Delayed (amber)
  // > 120m (2 hours): Offline (red)
  const computed = lastReadingTimestamp ? computeSensorHealth(lastReadingTimestamp) : null;

  const currentStatus: SensorHealthStatus = propStatus || (computed ? computed.status : 'Online');
  const timeAgo: string = propTimeAgo || (computed ? computed.timeAgoText : 'Active');

  const statusClass =
    currentStatus === 'Online'
      ? 'sensor-online'
      : currentStatus === 'Delayed'
      ? 'sensor-delayed'
      : 'sensor-offline';

  const dotClass =
    currentStatus === 'Online'
      ? 'dot-online'
      : currentStatus === 'Delayed'
      ? 'dot-delayed'
      : 'dot-offline';

  return (
    <div
      className={`sensor-health-badge ${statusClass}`}
      data-testid="sensor-health-badge"
      data-status={currentStatus}
      title={
        deviceId
          ? `Device ${deviceId} • ${currentStatus} (${timeAgo})${batteryVoltage ? ` • ${batteryVoltage}V` : ''}`
          : `${currentStatus} (${timeAgo})`
      }
    >
      <span className={`sensor-status-dot ${dotClass}`} data-testid="sensor-status-dot" />
      <span className="sensor-status-text" data-testid="sensor-status-text">
        {currentStatus}
      </span>
      {!compact && timeAgo && (
        <span className="sensor-time-ago" style={{ opacity: 0.75, fontSize: '0.7rem' }}>
          • {timeAgo}
        </span>
      )}
    </div>
  );
};
