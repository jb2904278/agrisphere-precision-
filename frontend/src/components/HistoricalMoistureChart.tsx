import React, { useState, useEffect, useMemo, useRef } from 'react';
import type { Field } from '../types/field';
import type {
  TimeRangePreset,
  FieldHistoricalAnalysisData,
  HistoricalDataPoint,
} from '../types/historical';
import { fetchFieldHistoricalData } from '../services/api';
import {
  Calendar,
  CloudRain,
  Droplets,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Layers,
  X,
  RefreshCw,
  Eye,
  EyeOff,
} from 'lucide-react';

interface HistoricalMoistureChartProps {
  fieldId: string;
  field?: Partial<Field>;
  initialRange?: TimeRangePreset;
  onClose?: () => void;
}

export const HistoricalMoistureChart: React.FC<HistoricalMoistureChartProps> = ({
  fieldId,
  field,
  initialRange = '7D',
  onClose,
}) => {
  const [selectedRange, setSelectedRange] = useState<TimeRangePreset>(initialRange);
  const [data, setData] = useState<FieldHistoricalAnalysisData | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [hoveredPoint, setHoveredPoint] = useState<{
    point: HistoricalDataPoint;
    index: number;
    x: number;
  } | null>(null);

  // Series visibility toggles
  const [visibleSeries, setVisibleSeries] = useState({
    depth10cm: true,
    depth30cm: true,
    depth60cm: true,
    rainfall: true,
    irrigation: true,
  });

  const svgRef = useRef<SVGSVGElement | null>(null);

  // Load Historical Data whenever fieldId or selectedRange changes
  useEffect(() => {
    let cancelled = false;

    fetchFieldHistoricalData(fieldId, selectedRange, {
      name: field?.name,
      field_capacity: field?.field_capacity,
      wilting_point: field?.wilting_point,
      crop_type: field?.crop_type,
    })
      .then((res) => {
        if (!cancelled) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        console.error('Failed to fetch field historical data:', err);
        if (!cancelled) {
          setLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [fieldId, selectedRange, field]);

  // Handle Preset Button Click
  const handlePresetClick = (preset: TimeRangePreset) => {
    if (preset !== selectedRange) {
      setLoading(true);
      setSelectedRange(preset);
    }
  };

  // Toggle Series Visibility
  const toggleSeries = (key: keyof typeof visibleSeries) => {
    setVisibleSeries((prev) => ({
      ...prev,
      [key]: !prev[key],
    }));
  };

  // Export Data as CSV
  const handleExportCSV = () => {
    if (!data || !data.dataPoints.length) return;

    const headers = [
      'Date',
      'Timestamp',
      'Moisture_10cm_Pct',
      'Moisture_30cm_Pct',
      'Moisture_60cm_Pct',
      'Avg_Moisture_Pct',
      'Rainfall_mm',
      'Irrigation_mm',
      'Soil_Deficit_Pct',
      'Soil_Deficit_mm',
      'Field_Capacity_Pct',
      'Wilting_Point_Pct',
    ];

    const rows = data.dataPoints.map((pt) => [
      `"${pt.dateLabel}"`,
      `"${pt.timestamp}"`,
      pt.moisture_10cm,
      pt.moisture_30cm,
      pt.moisture_60cm,
      pt.avg_moisture,
      pt.rainfall_mm,
      pt.irrigation_mm,
      pt.soil_deficit_pct,
      pt.soil_deficit_mm,
      data.fieldCapacity,
      data.wiltingPoint,
    ]);

    const csvContent = [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${data.fieldId}_moisture_history_${selectedRange}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  // Export Chart as PNG
  const handleExportPNG = () => {
    if (!svgRef.current) return;

    try {
      const svgElement = svgRef.current;
      const serializer = new XMLSerializer();
      let source = serializer.serializeToString(svgElement);

      if (!source.match(/^<svg[^>]+xmlns="http:\/\/www\.w3\.org\/2000\/svg"/)) {
        source = source.replace(/^<svg/, '<svg xmlns="http://www.w3.org/2000/svg"');
      }

      const canvas = document.createElement('canvas');
      canvas.width = 900;
      canvas.height = 420;
      const ctx = canvas.getContext('2d');
      if (!ctx) return;

      const img = new Image();
      const svgBlob = new Blob([source], { type: 'image/svg+xml;charset=utf-8' });
      const url = URL.createObjectURL(svgBlob);

      img.onload = () => {
        ctx.fillStyle = '#111726'; // Dark background
        ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(img, 0, 0);
        URL.revokeObjectURL(url);

        const pngUrl = canvas.toDataURL('image/png');
        const link = document.createElement('a');
        link.href = pngUrl;
        link.download = `${fieldId}_moisture_chart_${selectedRange}.png`;
        link.click();
      };
      img.src = url;
    } catch (err) {
      console.error('PNG export failed:', err);
    }
  };

  // Chart Geometry & Scales
  const chartLayout = useMemo(() => {
    const width = 860;
    const height = 370;
    const paddingLeft = 65;
    const paddingRight = 65;
    const paddingTop = 46;
    const paddingBottom = 45;

    const plotWidth = width - paddingLeft - paddingRight;
    const plotHeight = height - paddingTop - paddingBottom;

    if (!data || !data.dataPoints.length) {
      return { width, height, paddingLeft, paddingRight, paddingTop, paddingBottom, plotWidth, plotHeight };
    }

    const points = data.dataPoints;
    const n = points.length;

    // Left Y Axis (Moisture %): Min 0, Max 50 or dynamic
    const fc = data.fieldCapacity;
    const wp = data.wiltingPoint;
    const maxMoisture = Math.max(50, Math.ceil((fc + 10) / 10) * 10);
    const minMoisture = 0;

    const getYMoisture = (val: number) => {
      const clamped = Math.max(minMoisture, Math.min(maxMoisture, val));
      return paddingTop + plotHeight - ((clamped - minMoisture) / (maxMoisture - minMoisture)) * plotHeight;
    };

    // Right Y Axis (Water mm): Min 0, Max at least 30mm or highest rainfall/irrigation
    let peakWater = 30;
    points.forEach((p) => {
      if (p.rainfall_mm > peakWater) peakWater = p.rainfall_mm;
      if (p.irrigation_mm > peakWater) peakWater = p.irrigation_mm;
    });
    const maxWater = Math.ceil((peakWater + 5) / 10) * 10;

    const getYWater = (val: number) => {
      const clamped = Math.max(0, Math.min(maxWater, val));
      return paddingTop + plotHeight - (clamped / maxWater) * plotHeight;
    };

    // X Coordinates for points & columns
    // Use category-based column slots so bars and points are properly inset inside the plot
    const colWidth = plotWidth / Math.max(1, n);
    const getX = (idx: number) => {
      if (n <= 1) return paddingLeft + plotWidth / 2;
      return paddingLeft + (idx + 0.5) * colWidth;
    };

    const getColCenterX = (idx: number) => {
      return getX(idx);
    };

    // Reference Line Positions
    const yFC = getYMoisture(fc);
    const yPWP = getYMoisture(wp);

    // Build SVG Paths for Moisture lines
    const line10Points = points.map((p, idx) => ({ x: getX(idx), y: getYMoisture(p.moisture_10cm) }));
    const line30Points = points.map((p, idx) => ({ x: getX(idx), y: getYMoisture(p.moisture_30cm) }));
    const line60Points = points.map((p, idx) => ({ x: getX(idx), y: getYMoisture(p.moisture_60cm) }));

    const makePath = (pts: { x: number; y: number }[]) =>
      pts.reduce((acc, pt, i) => `${acc} ${i === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`, '');

    return {
      width,
      height,
      paddingLeft,
      paddingRight,
      paddingTop,
      paddingBottom,
      plotWidth,
      plotHeight,
      maxMoisture,
      minMoisture,
      maxWater,
      getYMoisture,
      getYWater,
      getX,
      getColCenterX,
      colWidth,
      yFC,
      yPWP,
      fc,
      wp,
      path10: makePath(line10Points),
      path30: makePath(line30Points),
      path60: makePath(line60Points),
      line10Points,
      line30Points,
      line60Points,
    };
  }, [data]);

  return (
    <div className="historical-analysis-modal" data-testid="historical-chart-container">
      <div className="historical-modal-content">
        {/* Modal Header */}
        <div className="historical-header">
          <div className="historical-title-group">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Layers className="text-emerald-400" size={22} color="#10b981" />
              <h2 className="historical-title" data-testid="historical-chart-title">
                {data?.fieldName || field?.name || `Field ${fieldId}`} — Historical Soil Moisture & Irrigation Analysis
              </h2>
            </div>
            <p className="historical-subtitle">
              Comparing multi-depth soil moisture against Field Capacity (FC = {data?.fieldCapacity ?? field?.field_capacity ?? 32}%), Permanent Wilting Point (PWP = {data?.wiltingPoint ?? field?.wilting_point ?? 14}%), and synchronized water applications.
            </p>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            {/* CSV / PNG Export Action Buttons */}
            <button
              type="button"
              className="chart-action-btn"
              onClick={handleExportCSV}
              data-testid="export-csv-btn"
              title="Export dataset as CSV"
            >
              <FileSpreadsheet size={15} />
              <span>CSV</span>
            </button>

            <button
              type="button"
              className="chart-action-btn"
              onClick={handleExportPNG}
              data-testid="export-png-btn"
              title="Export chart as PNG"
            >
              <Download size={15} />
              <span>PNG</span>
            </button>

            {onClose && (
              <button
                type="button"
                className="chart-close-btn"
                onClick={onClose}
                data-testid="close-historical-modal"
                aria-label="Close Analysis"
              >
                <X size={18} />
              </button>
            )}
          </div>
        </div>

        {/* Preset Time Range Selection Tabs */}
        <div className="historical-toolbar">
          <div className="preset-range-group" data-testid="time-range-presets">
            <span className="preset-label">
              <Calendar size={14} /> Time Range:
            </span>
            {(['7D', '14D', '30D', 'Full Season'] as const).map((preset) => (
              <button
                key={preset}
                type="button"
                className={`preset-btn ${selectedRange === preset ? 'is-active' : ''}`}
                onClick={() => handlePresetClick(preset)}
                data-testid={`preset-range-${preset.toLowerCase().replace(' ', '-')}`}
              >
                {preset}
              </button>
            ))}
          </div>

          {/* Interactive Legend & Series Toggles */}
          <div className="chart-legend-group" data-testid="chart-legend">
            <button
              type="button"
              className={`legend-chip ${visibleSeries.depth10cm ? 'is-visible' : 'is-hidden'}`}
              onClick={() => toggleSeries('depth10cm')}
              data-testid="legend-toggle-10cm"
              title="Toggle 10cm Topsoil Moisture Series"
            >
              <span className="legend-indicator" style={{ backgroundColor: '#f59e0b' }} />
              <span>10cm Topsoil</span>
              {visibleSeries.depth10cm ? <Eye size={12} /> : <EyeOff size={12} />}
            </button>

            <button
              type="button"
              className={`legend-chip ${visibleSeries.depth30cm ? 'is-visible' : 'is-hidden'}`}
              onClick={() => toggleSeries('depth30cm')}
              data-testid="legend-toggle-30cm"
              title="Toggle 30cm Active Root Zone Series"
            >
              <span className="legend-indicator" style={{ backgroundColor: '#10b981' }} />
              <span>30cm Root Zone</span>
              {visibleSeries.depth30cm ? <Eye size={12} /> : <EyeOff size={12} />}
            </button>

            <button
              type="button"
              className={`legend-chip ${visibleSeries.depth60cm ? 'is-visible' : 'is-hidden'}`}
              onClick={() => toggleSeries('depth60cm')}
              data-testid="legend-toggle-60cm"
              title="Toggle 60cm Subsoil Moisture Series"
            >
              <span className="legend-indicator" style={{ backgroundColor: '#8b5cf6' }} />
              <span>60cm Subsoil</span>
              {visibleSeries.depth60cm ? <Eye size={12} /> : <EyeOff size={12} />}
            </button>

            <button
              type="button"
              className={`legend-chip ${visibleSeries.rainfall ? 'is-visible' : 'is-hidden'}`}
              onClick={() => toggleSeries('rainfall')}
              data-testid="legend-toggle-rainfall"
              title="Toggle Natural Rainfall Bars"
            >
              <span className="legend-indicator bar-indicator" style={{ backgroundColor: '#3b82f6' }} />
              <span>Rainfall (mm)</span>
            </button>

            <button
              type="button"
              className={`legend-chip ${visibleSeries.irrigation ? 'is-visible' : 'is-hidden'}`}
              onClick={() => toggleSeries('irrigation')}
              data-testid="legend-toggle-irrigation"
              title="Toggle Irrigation Event Bars"
            >
              <span className="legend-indicator bar-indicator" style={{ backgroundColor: '#06b6d4' }} />
              <span>Irrigation (mm)</span>
            </button>
          </div>
        </div>

        {/* Summary KPI Cards */}
        {data && data.kpis && (
          <div className="kpi-summary-row" data-testid="kpi-summary-widgets">
            {/* Total Water Applied */}
            <div className="kpi-widget-card" data-testid="kpi-total-water-applied">
              <div className="kpi-icon-wrapper kpi-water-icon">
                <Droplets size={20} color="#06b6d4" />
              </div>
              <div className="kpi-info">
                <span className="kpi-label">Total Water Applied</span>
                <span className="kpi-value" data-testid="kpi-water-value">
                  {data.kpis.totalWaterAppliedMm.toFixed(1)} mm
                </span>
                <span className="kpi-meta">Controlled irrigation delivery</span>
              </div>
            </div>

            {/* Total Natural Rainfall */}
            <div className="kpi-widget-card" data-testid="kpi-total-rainfall">
              <div className="kpi-icon-wrapper kpi-rain-icon">
                <CloudRain size={20} color="#3b82f6" />
              </div>
              <div className="kpi-info">
                <span className="kpi-label">Total Rainfall</span>
                <span className="kpi-value" data-testid="kpi-rain-value">
                  {data.kpis.totalRainfallMm.toFixed(1)} mm
                </span>
                <span className="kpi-meta">Natural precipitation sum</span>
              </div>
            </div>

            {/* Days in Optimal Zone */}
            <div className="kpi-widget-card" data-testid="kpi-optimal-days">
              <div className="kpi-icon-wrapper kpi-optimal-icon">
                <CheckCircle2 size={20} color="#10b981" />
              </div>
              <div className="kpi-info">
                <span className="kpi-label">Days in Optimal Zone</span>
                <span className="kpi-value" data-testid="kpi-optimal-value">
                  {data.kpis.daysInOptimalZone} / {data.kpis.totalDays} Days
                </span>
                <span className="kpi-meta" style={{ color: '#10b981', fontWeight: 600 }}>
                  {data.kpis.percentInOptimalZone}% of period between FC & PWP
                </span>
              </div>
            </div>
          </div>
        )}

        {/* SVG Time-Series Chart */}
        <div className="chart-canvas-container" data-testid="historical-chart-canvas">
          {loading ? (
            <div className="chart-loading-state" data-testid="chart-loading-state">
              <RefreshCw className="animate-spin text-emerald-500" size={28} />
              <span>Fetching field telemetry and precipitation history...</span>
            </div>
          ) : data && data.dataPoints.length > 0 ? (
            <div style={{ position: 'relative', width: '100%', overflowX: 'auto' }}>
              <svg
                ref={svgRef}
                viewBox={`0 0 ${chartLayout.width} ${chartLayout.height}`}
                className="historical-svg"
                data-testid="historical-svg"
                role="img"
                aria-label="Multi-layer historical soil moisture and irrigation chart"
              >
                <defs>
                  {/* Subtle Grid Pattern */}
                  <pattern id="chart-grid-pattern" width="40" height="40" patternUnits="userSpaceOnUse">
                    <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(255, 255, 255, 0.03)" strokeWidth="1" />
                  </pattern>

                  {/* Optimal Zone Gradient */}
                  <linearGradient id="optimal-zone-grad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#10b981" stopOpacity="0.08" />
                    <stop offset="100%" stopColor="#10b981" stopOpacity="0.02" />
                  </linearGradient>
                </defs>

                {/* Plot Background */}
                <rect
                  x={chartLayout.paddingLeft}
                  y={chartLayout.paddingTop}
                  width={chartLayout.plotWidth}
                  height={chartLayout.plotHeight}
                  fill="url(#chart-grid-pattern)"
                />

                {/* Optimal Zone Shading (between FC and PWP) */}
                {chartLayout.yFC !== undefined && chartLayout.yPWP !== undefined && (
                  <rect
                    x={chartLayout.paddingLeft}
                    y={chartLayout.yFC}
                    width={chartLayout.plotWidth}
                    height={Math.max(1, chartLayout.yPWP - chartLayout.yFC)}
                    fill="url(#optimal-zone-grad)"
                    data-testid="optimal-zone-band"
                  />
                )}

                {/* Left Y-Axis Gridlines & Moisture % Labels */}
                <g className="y-axis y-axis-left" data-testid="y-axis-left">
                  {[0, 10, 20, 30, 40, 50].map((val) => {
                    if (val > (chartLayout.maxMoisture || 50)) return null;
                    const y = chartLayout.getYMoisture ? chartLayout.getYMoisture(val) : 0;
                    return (
                      <g key={val} className="y-tick">
                        <line
                          x1={chartLayout.paddingLeft}
                          y1={y}
                          x2={chartLayout.width - chartLayout.paddingRight}
                          y2={y}
                          stroke="rgba(255, 255, 255, 0.05)"
                          strokeWidth="1"
                        />
                        <text
                          x={chartLayout.paddingLeft - 8}
                          y={y + 4}
                          textAnchor="end"
                          className="y-axis-label moisture-axis-label"
                          fontSize="10"
                          fill="#94a3b8"
                        >
                          {val}%
                        </text>
                      </g>
                    );
                  })}
                  {/* Left Y Axis Title */}
                  <text
                    x={chartLayout.paddingLeft - 38}
                    y={chartLayout.paddingTop + chartLayout.plotHeight / 2}
                    textAnchor="middle"
                    transform={`rotate(-90 ${chartLayout.paddingLeft - 38} ${chartLayout.paddingTop + chartLayout.plotHeight / 2})`}
                    className="axis-title"
                    fontSize="11"
                    fontWeight="600"
                    fill="#10b981"
                  >
                    Soil Moisture (%)
                  </text>
                </g>

                {/* Right Y-Axis Gridlines & Water mm Labels */}
                <g className="y-axis y-axis-right" data-testid="y-axis-right">
                  {[0, 10, 20, 30, 40, 50].map((val) => {
                    if (val > (chartLayout.maxWater || 30)) return null;
                    const y = chartLayout.getYWater ? chartLayout.getYWater(val) : 0;
                    return (
                      <g key={val} className="y-tick">
                        <text
                          x={chartLayout.width - chartLayout.paddingRight + 8}
                          y={y + 4}
                          textAnchor="start"
                          className="y-axis-label water-axis-label"
                          fontSize="10"
                          fill="#38bdf8"
                        >
                          {val} mm
                        </text>
                      </g>
                    );
                  })}
                  {/* Right Y Axis Title */}
                  <text
                    x={chartLayout.width - chartLayout.paddingRight + 44}
                    y={chartLayout.paddingTop + chartLayout.plotHeight / 2}
                    textAnchor="middle"
                    transform={`rotate(90 ${chartLayout.width - chartLayout.paddingRight + 44} ${chartLayout.paddingTop + chartLayout.plotHeight / 2})`}
                    className="axis-title"
                    fontSize="11"
                    fontWeight="600"
                    fill="#38bdf8"
                  >
                    Water / Rain (mm)
                  </text>
                </g>

                {/* Secondary Y-Axis Synchronized Vertical Bars (Rainfall & Irrigation - background layer) */}
                {data.dataPoints.map((p, idx) => {
                  const cx = chartLayout.getColCenterX ? chartLayout.getColCenterX(idx) : 0;
                  const barWidth = Math.max(3, Math.min(16, (chartLayout.colWidth || 20) * 0.28));
                  const baselineY = chartLayout.paddingTop + chartLayout.plotHeight;

                  const rainY = chartLayout.getYWater ? chartLayout.getYWater(p.rainfall_mm) : baselineY;
                  const rainHeight = Math.max(0, baselineY - rainY);

                  const irrigY = chartLayout.getYWater ? chartLayout.getYWater(p.irrigation_mm) : baselineY;
                  const irrigHeight = Math.max(0, baselineY - irrigY);

                  return (
                    <g key={`bars-${idx}`} className="bars-group">
                      {/* Natural Rainfall Bar (Blue) */}
                      {visibleSeries.rainfall && p.rainfall_mm > 0 && (
                        <rect
                          x={cx - barWidth - 1}
                          y={rainY}
                          width={barWidth}
                          height={rainHeight}
                          fill="#3b82f6"
                          opacity="0.8"
                          rx="2"
                          data-testid="bar-rainfall"
                          data-val={p.rainfall_mm}
                        />
                      )}

                      {/* Applied Irrigation Bar (Cyan) */}
                      {visibleSeries.irrigation && p.irrigation_mm > 0 && (
                        <rect
                          x={cx + 1}
                          y={irrigY}
                          width={barWidth}
                          height={irrigHeight}
                          fill="#06b6d4"
                          opacity="0.85"
                          rx="2"
                          data-testid="bar-irrigation"
                          data-val={p.irrigation_mm}
                        />
                      )}
                    </g>
                  );
                })}

                {/* Reference Line: Soil Field Capacity (FC, upper optimal limit) */}
                {chartLayout.yFC !== undefined && (
                  <g className="reference-line-group" data-testid="ref-group-fc">
                    {/* Dashed reference line across full plot */}
                    <line
                      x1={chartLayout.paddingLeft}
                      y1={chartLayout.yFC}
                      x2={chartLayout.width - chartLayout.paddingRight}
                      y2={chartLayout.yFC}
                      stroke="#10b981"
                      strokeWidth="1.8"
                      strokeDasharray="6 4"
                      className="reference-line ref-fc-dashed"
                      data-testid="reference-line-fc"
                    />
                    {/* Right-edge in-line indicator */}
                    <text
                      x={chartLayout.width - chartLayout.paddingRight - 8}
                      y={chartLayout.yFC - 6}
                      textAnchor="end"
                      fill="#10b981"
                      fontSize="10"
                      fontWeight="700"
                      className="ref-text-edge"
                    >
                      FC: {chartLayout.fc}%
                    </text>

                    {/* Dedicated Non-Overlapping Reference Header Badge (Above Plot) */}
                    <g className="ref-badge-header" transform={`translate(${chartLayout.paddingLeft}, 12)`}>
                      <rect
                        x="0"
                        y="0"
                        width="185"
                        height="24"
                        rx="4"
                        fill="#0c1322"
                        stroke="#10b981"
                        strokeWidth="1"
                        strokeDasharray="4 2"
                      />
                      <line x1="8" y1="12" x2="26" y2="12" stroke="#10b981" strokeWidth="2.2" strokeDasharray="4 2" />
                      <text
                        x="32"
                        y="16"
                        fill="#10b981"
                        fontSize="10.5"
                        fontWeight="700"
                        className="ref-text"
                      >
                        Field Capacity (FC: {chartLayout.fc}%)
                      </text>
                    </g>
                  </g>
                )}

                {/* Reference Line: Permanent Wilting Point (PWP, lower danger limit) */}
                {chartLayout.yPWP !== undefined && (
                  <g className="reference-line-group" data-testid="ref-group-pwp">
                    {/* Dashed reference line across full plot */}
                    <line
                      x1={chartLayout.paddingLeft}
                      y1={chartLayout.yPWP}
                      x2={chartLayout.width - chartLayout.paddingRight}
                      y2={chartLayout.yPWP}
                      stroke="#ef4444"
                      strokeWidth="1.8"
                      strokeDasharray="6 4"
                      className="reference-line ref-pwp-dashed"
                      data-testid="reference-line-pwp"
                    />
                    {/* Right-edge in-line indicator */}
                    <text
                      x={chartLayout.width - chartLayout.paddingRight - 8}
                      y={chartLayout.yPWP - 6}
                      textAnchor="end"
                      fill="#ef4444"
                      fontSize="10"
                      fontWeight="700"
                      className="ref-text-edge"
                    >
                      PWP: {chartLayout.wp}%
                    </text>

                    {/* Dedicated Non-Overlapping Reference Header Badge (Above Plot) */}
                    <g className="ref-badge-header" transform={`translate(${chartLayout.paddingLeft + 195}, 12)`}>
                      <rect
                        x="0"
                        y="0"
                        width="185"
                        height="24"
                        rx="4"
                        fill="#0c1322"
                        stroke="#ef4444"
                        strokeWidth="1"
                        strokeDasharray="4 2"
                      />
                      <line x1="8" y1="12" x2="26" y2="12" stroke="#ef4444" strokeWidth="2.2" strokeDasharray="4 2" />
                      <text
                        x="32"
                        y="16"
                        fill="#ef4444"
                        fontSize="10.5"
                        fontWeight="700"
                        className="ref-text"
                      >
                        Wilting Point (PWP: {chartLayout.wp}%)
                      </text>
                    </g>
                  </g>
                )}

                {/* Multi-Depth Soil Moisture Line Series (10cm, 30cm, 60cm) */}
                {visibleSeries.depth10cm && chartLayout.path10 && (
                  <path
                    d={chartLayout.path10}
                    fill="none"
                    stroke="#f59e0b"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="series-line series-10cm"
                    data-testid="series-line-10cm"
                  />
                )}

                {visibleSeries.depth30cm && chartLayout.path30 && (
                  <path
                    d={chartLayout.path30}
                    fill="none"
                    stroke="#10b981"
                    strokeWidth="2.6"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="series-line series-30cm"
                    data-testid="series-line-30cm"
                  />
                )}

                {visibleSeries.depth60cm && chartLayout.path60 && (
                  <path
                    d={chartLayout.path60}
                    fill="none"
                    stroke="#8b5cf6"
                    strokeWidth="2.2"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="series-line series-60cm"
                    data-testid="series-line-60cm"
                  />
                )}

                {/* Interactive Data Points & Hover Targets */}
                {data.dataPoints.map((p, idx) => {
                  const x = chartLayout.getX ? chartLayout.getX(idx) : 0;
                  const isHovered = hoveredPoint?.index === idx;

                  return (
                    <g key={`points-${idx}`} className="interactive-column">
                      {/* Vertical Hover Guide Line */}
                      {isHovered && (
                        <line
                          x1={x}
                          y1={chartLayout.paddingTop}
                          x2={x}
                          y2={chartLayout.paddingTop + chartLayout.plotHeight}
                          stroke="rgba(255, 255, 255, 0.3)"
                          strokeWidth="1.2"
                          strokeDasharray="3 3"
                        />
                      )}

                      {/* 10cm Point */}
                      {visibleSeries.depth10cm && chartLayout.getYMoisture && (
                        <circle
                          cx={x}
                          cy={chartLayout.getYMoisture(p.moisture_10cm)}
                          r={isHovered ? 5.5 : 2.5}
                          fill="#f59e0b"
                          stroke="#111726"
                          strokeWidth={isHovered ? 2.5 : 1.5}
                          data-testid="point-10cm"
                        />
                      )}

                      {/* 30cm Point */}
                      {visibleSeries.depth30cm && chartLayout.getYMoisture && (
                        <circle
                          cx={x}
                          cy={chartLayout.getYMoisture(p.moisture_30cm)}
                          r={isHovered ? 6 : 3}
                          fill="#10b981"
                          stroke="#111726"
                          strokeWidth={isHovered ? 2.5 : 1.5}
                          data-testid="point-30cm"
                        />
                      )}

                      {/* 60cm Point */}
                      {visibleSeries.depth60cm && chartLayout.getYMoisture && (
                        <circle
                          cx={x}
                          cy={chartLayout.getYMoisture(p.moisture_60cm)}
                          r={isHovered ? 5.5 : 2.5}
                          fill="#8b5cf6"
                          stroke="#111726"
                          strokeWidth={isHovered ? 2.5 : 1.5}
                          data-testid="point-60cm"
                        />
                      )}

                      {/* Transparent Hover Hitbox Overlay */}
                      <rect
                        x={x - (chartLayout.colWidth || 20) / 2}
                        y={chartLayout.paddingTop}
                        width={Math.max(12, chartLayout.colWidth || 20)}
                        height={chartLayout.plotHeight}
                        fill="transparent"
                        style={{ cursor: 'pointer' }}
                        onMouseEnter={() => setHoveredPoint({ point: p, index: idx, x })}
                        onMouseLeave={() => setHoveredPoint(null)}
                        data-testid="hover-target"
                        data-index={idx}
                      />

                      {/* X-Axis Date Labels */}
                      <text
                        x={x}
                        y={chartLayout.paddingTop + chartLayout.plotHeight + 20}
                        textAnchor="middle"
                        fontSize="9.5"
                        fill={isHovered ? '#f8fafc' : '#64748b'}
                        fontWeight={isHovered ? '700' : '400'}
                      >
                        {p.dateLabel}
                      </text>
                    </g>
                  );
                })}
              </svg>

              {/* Synchronized Hover Tooltip */}
              {hoveredPoint && (
                <div
                  className="chart-inspection-tooltip"
                  data-testid="historical-chart-tooltip"
                  style={{
                    left: `${Math.min(
                      chartLayout.width - 270,
                      Math.max(chartLayout.paddingLeft + 10, hoveredPoint.x - 110)
                    )}px`,
                    top: '30px',
                  }}
                >
                  <div className="tooltip-header">
                    <span className="tooltip-date">{hoveredPoint.point.dateLabel}</span>
                    <span className="tooltip-avg">
                      Root-Zone Avg: {hoveredPoint.point.avg_moisture}%
                    </span>
                  </div>

                  <div className="tooltip-body">
                    {/* Multi-Depth Soil Moisture Breakdown */}
                    <div className="tooltip-section">
                      <span className="tooltip-section-title">Soil Moisture Readings:</span>
                      <div className="tooltip-row">
                        <span style={{ color: '#f59e0b' }}>● 10cm Topsoil:</span>
                        <strong>{hoveredPoint.point.moisture_10cm}%</strong>
                      </div>
                      <div className="tooltip-row">
                        <span style={{ color: '#10b981' }}>● 30cm Root Zone:</span>
                        <strong>{hoveredPoint.point.moisture_30cm}%</strong>
                      </div>
                      <div className="tooltip-row">
                        <span style={{ color: '#8b5cf6' }}>● 60cm Subsoil:</span>
                        <strong>{hoveredPoint.point.moisture_60cm}%</strong>
                      </div>
                    </div>

                    <div className="tooltip-divider" />

                    {/* Reference Line Context */}
                    <div className="tooltip-section">
                      <span className="tooltip-section-title">Reference Thresholds:</span>
                      <div className="tooltip-row">
                        <span style={{ color: '#10b981' }}>- Field Capacity (FC):</span>
                        <span>{data.fieldCapacity}%</span>
                      </div>
                      <div className="tooltip-row">
                        <span style={{ color: '#ef4444' }}>- Wilting Point (PWP):</span>
                        <span>{data.wiltingPoint}%</span>
                      </div>
                    </div>

                    <div className="tooltip-divider" />

                    {/* Soil Deficit & Water Applied */}
                    <div className="tooltip-section">
                      <div className="tooltip-row">
                        <span style={{ color: '#f59e0b' }}>Soil Deficit:</span>
                        <strong style={{ color: hoveredPoint.point.soil_deficit_pct > 0 ? '#f59e0b' : '#10b981' }}>
                          {hoveredPoint.point.soil_deficit_pct}% {hoveredPoint.point.soil_deficit_pct > 0 ? `(${hoveredPoint.point.soil_deficit_mm} mm)` : '(Optimal)'}
                        </strong>
                      </div>
                      <div className="tooltip-row">
                        <span style={{ color: '#3b82f6' }}>Rainfall:</span>
                        <strong>{hoveredPoint.point.rainfall_mm} mm</strong>
                      </div>
                      <div className="tooltip-row">
                        <span style={{ color: '#06b6d4' }}>Irrigation:</span>
                        <strong>{hoveredPoint.point.irrigation_mm} mm</strong>
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <div className="chart-empty-state" data-testid="chart-empty-state">
              <span>No historical sensor recordings available for this field and preset.</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
