import React, { useState } from 'react';
import type { HourlyMoisturePoint } from '../types/telemetry';

interface SparklineChartProps {
  history: HourlyMoisturePoint[];
  fieldId?: string;
  depthSelector?: '10cm' | '30cm' | '60cm' | 'avg';
}

export const SparklineChart: React.FC<SparklineChartProps> = ({
  history,
  fieldId = 'default',
  depthSelector = '30cm',
}) => {
  const [hoveredPoint, setHoveredPoint] = useState<{
    index: number;
    point: HourlyMoisturePoint;
    x: number;
    y: number;
  } | null>(null);

  const [activeDepth, setActiveDepth] = useState<'10cm' | '30cm' | '60cm' | 'avg'>(depthSelector);

  // Fallback if empty
  const dataPoints = history && history.length > 0 ? history : [];
  const pointCount = dataPoints.length;

  // Chart dimensions in SVG coordinate space
  const width = 320;
  const height = 80;
  const paddingX = 10;
  const paddingTop = 12;
  const paddingBottom = 16;
  const plotWidth = width - paddingX * 2;
  const plotHeight = height - paddingTop - paddingBottom;

  // Value scale range (typically 5% to 50% for soil moisture)
  const minY = 5;
  const maxY = 50;

  const getY = (val: number) => {
    const clamped = Math.max(minY, Math.min(maxY, val));
    return height - paddingBottom - ((clamped - minY) / (maxY - minY)) * plotHeight;
  };

  const getX = (idx: number) => {
    if (pointCount <= 1) return width / 2;
    return paddingX + (idx / (pointCount - 1)) * plotWidth;
  };

  // Helper to extract value depending on chosen depth
  const getValue = (p: HourlyMoisturePoint) => {
    switch (activeDepth) {
      case '10cm':
        return p.moisture_10cm;
      case '60cm':
        return p.moisture_60cm;
      case 'avg':
        return p.avgMoisture;
      case '30cm':
      default:
        return p.moisture_30cm;
    }
  };

  // Build SVG Path
  const points = dataPoints.map((p, idx) => ({
    x: getX(idx),
    y: getY(getValue(p)),
    value: getValue(p),
    raw: p,
  }));

  const linePath =
    points.length > 0
      ? points.reduce((acc, pt, idx) => {
          return `${acc} ${idx === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`;
        }, '')
      : '';

  const areaPath =
    points.length > 0
      ? `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${height - paddingBottom} L ${points[0].x.toFixed(1)} ${height - paddingBottom} Z`
      : '';

  // Optimal zone lines (20% and 35%)
  const yOptimalMin = getY(20);
  const yOptimalMax = getY(35);
  const yDryLine = getY(18);

  const gradId = `sparkline-grad-${fieldId}`;

  return (
    <div className="sparkline-section" data-testid="sparkline-section">
      <div className="sparkline-header">
        <div className="sparkline-label">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
          </svg>
          24h Moisture Trend ({activeDepth})
        </div>

        <div style={{ display: 'flex', gap: '4px' }}>
          {(['10cm', '30cm', '60cm'] as const).map((d) => (
            <button
              key={d}
              type="button"
              onClick={() => setActiveDepth(d)}
              style={{
                fontSize: '0.65rem',
                padding: '2px 6px',
                borderRadius: '4px',
                background: activeDepth === d ? 'rgba(16, 185, 129, 0.25)' : 'rgba(255, 255, 255, 0.05)',
                color: activeDepth === d ? '#34d399' : '#94a3b8',
                border: activeDepth === d ? '1px solid #10b981' : '1px solid transparent',
              }}
            >
              {d}
            </button>
          ))}
        </div>
      </div>

      <div className="sparkline-container" data-testid="sparkline-container">
        <svg
          className="sparkline-svg"
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
          data-testid="sparkline-svg"
          role="img"
          aria-label="24-hour soil moisture sparkline chart"
        >
          <defs>
            <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#10b981" stopOpacity="0.35" />
              <stop offset="100%" stopColor="#10b981" stopOpacity="0.0" />
            </linearGradient>
          </defs>

          {/* Optimal Zone Shading (20% - 35%) */}
          <rect
            x={paddingX}
            y={yOptimalMax}
            width={plotWidth}
            height={Math.max(1, yOptimalMin - yOptimalMax)}
            fill="rgba(16, 185, 129, 0.06)"
          />

          {/* Reference Guideline - Dry Line (<18%) */}
          <line
            x1={paddingX}
            y1={yDryLine}
            x2={width - paddingX}
            y2={yDryLine}
            className="sparkline-threshold-dry"
          />

          {/* Optimal Ceiling Line (35%) */}
          <line
            x1={paddingX}
            y1={yOptimalMax}
            x2={width - paddingX}
            y2={yOptimalMax}
            className="sparkline-threshold-optimal"
          />

          {/* Filled Area under line */}
          {areaPath && <path d={areaPath} fill={`url(#${gradId})`} />}

          {/* Trend Line */}
          {linePath && <path d={linePath} className="sparkline-path" />}

          {/* 24 Interactive Hourly Data Points */}
          {points.map((pt, idx) => (
            <circle
              key={idx}
              cx={pt.x}
              cy={pt.y}
              r={hoveredPoint?.index === idx ? 4.5 : 2.2}
              className="sparkline-point"
              data-testid="sparkline-point"
              data-index={idx}
              data-hour={pt.raw.hourLabel}
              data-value={pt.value}
              onMouseEnter={() => setHoveredPoint({ index: idx, point: pt.raw, x: pt.x, y: pt.y })}
              onMouseLeave={() => setHoveredPoint(null)}
            />
          ))}
        </svg>

        {/* Hover Tooltip */}
        {hoveredPoint && (
          <div
            className="sparkline-tooltip"
            data-testid="sparkline-tooltip"
            style={{
              left: Math.min(width - 100, Math.max(10, hoveredPoint.x - 35)),
            }}
          >
            {hoveredPoint.point.hourLabel}: {getValue(hoveredPoint.point)}%
          </div>
        )}
      </div>
    </div>
  );
};
