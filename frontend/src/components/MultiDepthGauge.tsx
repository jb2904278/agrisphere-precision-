import React from 'react';
import { getMoistureStatus } from '../services/mockData';

interface MultiDepthGaugeProps {
  moisture10cm: number;
  moisture30cm: number;
  moisture60cm: number;
}

interface SingleGaugeProps {
  depth: string;
  layerName: string;
  value: number;
  testId?: string;
}

export const SingleDepthGauge: React.FC<SingleGaugeProps> = ({
  depth,
  layerName,
  value,
  testId,
}) => {
  const statusInfo = getMoistureStatus(value);
  const isOptimal = statusInfo.isOptimal; // true when 20% <= value <= 35%

  // SVG circular arc math
  const radius = 28;
  const circumference = 2 * Math.PI * radius;
  // Map value (0 - 50% scale typical for soil moisture) to progress stroke
  const maxScale = 50;
  const clampedVal = Math.max(0, Math.min(maxScale, value));
  const strokeDashoffset = circumference - (clampedVal / maxScale) * circumference;

  return (
    <div
      className={`depth-gauge-card gauge-${statusInfo.status} ${isOptimal ? 'gauge-optimal' : ''}`}
      data-testid={testId || `gauge-${depth}`}
      data-depth={depth}
      data-status={statusInfo.status}
      data-optimal={isOptimal ? 'true' : 'false'}
      style={{
        borderColor: isOptimal ? '#10b981' : statusInfo.borderColor,
      }}
    >
      <div className="gauge-depth-label">{depth}</div>
      <div className="gauge-layer-name">{layerName}</div>

      <div className="gauge-circular-wrapper" aria-label={`${depth} moisture: ${value}%`}>
        <svg className="gauge-svg" viewBox="0 0 70 70">
          <circle
            className="gauge-bg-circle"
            cx="35"
            cy="35"
            r={radius}
          />
          <circle
            className="gauge-progress-circle"
            cx="35"
            cy="35"
            r={radius}
            stroke={statusInfo.color}
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
          />
        </svg>

        <div className="gauge-value-text">
          <span className="gauge-percentage">{value.toFixed(1)}%</span>
          <span className="gauge-unit">VWC</span>
        </div>
      </div>

      <span className={`gauge-status-badge badge-${statusInfo.status}`}>
        {statusInfo.status === 'optimal'
          ? 'Optimal'
          : statusInfo.status === 'dry'
          ? 'Dry'
          : statusInfo.status === 'saturated'
          ? 'Saturated'
          : statusInfo.label.split(' ')[0]}
      </span>
    </div>
  );
};

export const MultiDepthGauge: React.FC<MultiDepthGaugeProps> = ({
  moisture10cm,
  moisture30cm,
  moisture60cm,
}) => {
  return (
    <div className="multi-depth-container" data-testid="multi-depth-gauge-container">
      <div className="gauges-header">
        <span className="gauges-title">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />
          </svg>
          Multi-Depth Soil Moisture
        </span>
      </div>

      <div className="depth-gauges-grid">
        <SingleDepthGauge
          depth="10cm"
          layerName="Surface"
          value={moisture10cm}
          testId="moisture-gauge-10cm"
        />
        <SingleDepthGauge
          depth="30cm"
          layerName="Root Zone"
          value={moisture30cm}
          testId="moisture-gauge-30cm"
        />
        <SingleDepthGauge
          depth="60cm"
          layerName="Subsoil"
          value={moisture60cm}
          testId="moisture-gauge-60cm"
        />
      </div>
    </div>
  );
};
