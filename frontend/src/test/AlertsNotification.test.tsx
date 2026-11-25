import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent } from '@testing-library/react';
import { AlertProvider, useAlerts } from '../context/AlertContext';
import { NotificationBell } from '../components/NotificationBell';
import { AlertsCenterModal } from '../components/AlertsCenterModal';
import { AlertPreferencesModal } from '../components/AlertPreferencesModal';
import { ToastNotificationContainer } from '../components/ToastNotificationContainer';
import { isDuplicateAlert, evaluateFieldAlerts, resolveRecoveredAlerts } from '../utils/alertEvaluator';
import { FieldCard } from '../components/FieldCard';
import { MOCK_FIELDS_DASHBOARD } from '../services/mockData';
import type { FieldAlert } from '../types/alert';
import type { FieldDashboardData } from '../types/dashboard';

const mockSampleAlerts: FieldAlert[] = [
  {
    id: 'test-alert-1',
    fieldId: 'field-01',
    fieldName: 'North Pivot — Corn Alpha',
    type: 'ACUTE_DROUGHT_STRESS',
    severity: 'CRITICAL',
    title: 'Acute Moisture Stress Alert',
    message: 'Soil volumetric water content has fallen below 15% threshold for 14 hours.',
    metricValue: '12.4% VWC (>12h)',
    timestamp: new Date().toISOString(),
    isRead: false,
    isDismissed: false,
  },
  {
    id: 'test-alert-2',
    fieldId: 'field-02',
    fieldName: 'West Orchard — Apples',
    type: 'FROST_WARNING',
    severity: 'CRITICAL',
    title: 'Critical Overnight Frost Warning',
    message: 'Sub-zero temperatures of -1.5°C forecast in next 24 hours.',
    metricValue: '-1.5°C in 24h',
    timestamp: new Date().toISOString(),
    isRead: false,
    isDismissed: false,
  },
  {
    id: 'test-alert-3',
    fieldId: 'field-03',
    fieldName: 'South Valley — Soybean Beta',
    type: 'WATERLOGGING',
    severity: 'WARNING',
    title: 'Field Waterlogging & Anaerobic Risk',
    message: 'Soil moisture exceeded 45% VWC for 26 hours.',
    metricValue: '48.2% VWC (>24h)',
    timestamp: new Date().toISOString(),
    isRead: false,
    isDismissed: false,
  },
  {
    id: 'test-alert-4',
    fieldId: 'field-04',
    fieldName: 'East Drip — Tomatoes Greenhouse',
    type: 'HARDWARE_FAULT',
    severity: 'INFO',
    title: 'IoT Sensor Node Low Battery',
    message: 'Sensor probe battery voltage at 3.1V.',
    metricValue: 'Voltage 3.1V',
    timestamp: new Date().toISOString(),
    isRead: true, // Already read
    isDismissed: false,
  },
];

// Helper component to trigger alerts for testing
const TestAlertTrigger: React.FC = () => {
  const { triggerNewAlert } = useAlerts();

  return (
    <div>
      <ToastNotificationContainer />
      <button
        type="button"
        data-testid="trigger-test-alert-btn"
        onClick={() => {
          triggerNewAlert({
            fieldId: 'field-99',
            fieldName: 'Test Field Omega',
            type: 'ACUTE_DROUGHT_STRESS',
            severity: 'CRITICAL',
            title: 'Emergency Flash Drought',
            message: 'Severe rapid soil drying detected.',
            metricValue: '10.5% VWC',
          });
        }}
      >
        Trigger Alert
      </button>
    </div>
  );
};

// Helper component that opens modals for direct testing
const TestModalOpener: React.FC = () => {
  const { setIsAlertsCenterOpen, setIsPreferencesOpen } = useAlerts();
  return (
    <div>
      <button data-testid="open-center-btn" onClick={() => setIsAlertsCenterOpen(true)}>
        Open Center
      </button>
      <button data-testid="open-prefs-btn" onClick={() => setIsPreferencesOpen(true)}>
        Open Prefs
      </button>
      <AlertsCenterModal onSelectField={vi.fn()} />
      <AlertPreferencesModal />
    </div>
  );
};

describe('User Story 10: Real-Time Field Emergency Notifications & Alerts System', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  // Mandatory Testing Criterion 1
  it('Notification bell displays badge with count matching unread alert items', () => {
    // 3 unread alerts out of 4 total in mockSampleAlerts
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <NotificationBell />
      </AlertProvider>
    );

    const bell = screen.getByTestId('notification-bell');
    expect(bell).toBeInTheDocument();

    const badge = screen.getByTestId('notification-badge');
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent('3');
  });

  // Mandatory Testing Criterion 2
  it("Clicking 'Mark All Read' sends request and resets unread badge to zero", () => {
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <NotificationBell />
      </AlertProvider>
    );

    // Initial badge has 3 unread
    expect(screen.getByTestId('notification-badge')).toHaveTextContent('3');

    // Click bell to open dropdown
    fireEvent.click(screen.getByTestId('notification-bell'));

    // Find and click 'Mark All Read'
    const markAllReadBtn = screen.getByTestId('mark-all-read-btn');
    expect(markAllReadBtn).toBeInTheDocument();
    fireEvent.click(markAllReadBtn);

    // Unread badge is now reset to zero / not rendered
    expect(screen.queryByTestId('notification-badge')).not.toBeInTheDocument();
  });

  // Mandatory Testing Criterion 3
  it('Critical alerts render with distinct red icon and high-contrast styling', () => {
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <TestModalOpener />
      </AlertProvider>
    );

    // Open Alerts Center
    fireEvent.click(screen.getByTestId('open-center-btn'));

    // Check critical alert card
    const criticalCard = screen.getByTestId('alert-card-test-alert-1');
    expect(criticalCard).toHaveClass('critical-alert-card');

    // Distinct red icon with critical styling
    const criticalIcon = criticalCard.querySelector('.critical-icon');
    expect(criticalIcon).toBeInTheDocument();
    expect(criticalIcon).toHaveAttribute('stroke', '#ef4444');

    // Distinct critical severity tag
    const criticalTag = criticalCard.querySelector('[data-testid="severity-tag-critical"]');
    expect(criticalTag).toBeInTheDocument();
    expect(criticalTag).toHaveClass('severity-tag-critical');
    expect(criticalTag).toHaveTextContent('CRITICAL');
  });

  // Mandatory Testing Criterion 4
  it('Updating channel toggles in settings persists preference state', () => {
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <TestModalOpener />
      </AlertProvider>
    );

    // Open Preferences Modal
    fireEvent.click(screen.getByTestId('open-prefs-btn'));

    const inAppToggle = screen.getByTestId('channel-inapp-toggle') as HTMLInputElement;
    const emailToggle = screen.getByTestId('channel-email-toggle') as HTMLInputElement;
    const smsToggle = screen.getByTestId('channel-sms-toggle') as HTMLInputElement;
    const saveBtn = screen.getByTestId('save-preferences-btn');

    // Initial default: In-App true, Email true, SMS true
    expect(inAppToggle.checked).toBe(true);
    expect(emailToggle.checked).toBe(true);
    expect(smsToggle.checked).toBe(true);
    expect(smsToggle).not.toBeDisabled();

    // Toggle In-App to false, SMS to false
    fireEvent.click(inAppToggle);
    fireEvent.click(smsToggle);
    expect(inAppToggle.checked).toBe(false);
    expect(smsToggle.checked).toBe(false);

    // Click Save Preferences
    fireEvent.click(saveBtn);

    // Verify persisted in localStorage
    const saved = localStorage.getItem('agrisphere_notification_preferences');
    expect(saved).not.toBeNull();
    const parsed = JSON.parse(saved!);
    expect(parsed.inAppEnabled).toBe(false);
    expect(parsed.smsEnabled).toBe(false);
  });

  // Mandatory Testing Criterion 5
  it('Toast notification appears automatically when new alert event is received', () => {
    render(
      <AlertProvider initialAlerts={[]}>
        <TestAlertTrigger />
      </AlertProvider>
    );

    // Initially no toast is present
    expect(screen.queryByTestId('alert-toast')).not.toBeInTheDocument();

    // Trigger a new emergency alert event
    fireEvent.click(screen.getByTestId('trigger-test-alert-btn'));

    // Toast appears automatically with high-visibility styling
    const toast = screen.getByTestId('alert-toast');
    expect(toast).toBeInTheDocument();
    expect(toast).toHaveClass('toast-critical');
    expect(toast).toHaveTextContent('Emergency Flash Drought');
    expect(toast).toHaveTextContent('Test Field Omega');
    expect(toast).toHaveTextContent('10.5% VWC');

    // Close button dismisses toast
    const closeBtn = screen.getByTestId('toast-close-btn');
    fireEvent.click(closeBtn);
    expect(screen.queryByTestId('alert-toast')).not.toBeInTheDocument();
  });

  // Additional Acceptance Criteria: Alert Deduplication prevents notification spam
  it('Alert deduplication prevents notification spam (at most one alert of same type per field per 12h)', () => {
    const existing: FieldAlert[] = [
      {
        id: 'existing-1',
        fieldId: 'field-10',
        fieldName: 'Field 10',
        type: 'FROST_WARNING',
        severity: 'CRITICAL',
        title: 'Frost',
        message: 'Frost hazard',
        metricValue: '-1C',
        timestamp: new Date().toISOString(), // Just generated
        isRead: false,
        isDismissed: false,
      },
    ];

    // Attempting to generate duplicate within 12h
    const duplicateCandidate = {
      fieldId: 'field-10',
      type: 'FROST_WARNING' as const,
      timestamp: new Date().toISOString(),
    };
    expect(isDuplicateAlert(duplicateCandidate, existing, 12)).toBe(true);

    // Alert for different field is NOT a duplicate
    const differentFieldCandidate = {
      fieldId: 'field-20',
      type: 'FROST_WARNING' as const,
      timestamp: new Date().toISOString(),
    };
    expect(isDuplicateAlert(differentFieldCandidate, existing, 12)).toBe(false);

    // Alert for different emergency type on same field is NOT a duplicate
    const differentTypeCandidate = {
      fieldId: 'field-10',
      type: 'ACUTE_DROUGHT_STRESS' as const,
      timestamp: new Date().toISOString(),
    };
    expect(isDuplicateAlert(differentTypeCandidate, existing, 12)).toBe(false);

    // Alert after 13 hours is NOT a duplicate
    const oldTime = new Date(Date.now() - 13 * 3600 * 1000).toISOString();
    const oldAlert: FieldAlert = {
      ...existing[0],
      timestamp: oldTime,
    };
    expect(isDuplicateAlert(duplicateCandidate, [oldAlert], 12)).toBe(false);
  });

  // Additional Acceptance Criteria: Filtering by severity in Alerts Center
  it('Alerts Center filters alerts by severity (Critical, Warning, Info)', () => {
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <TestModalOpener />
      </AlertProvider>
    );

    // Open center
    fireEvent.click(screen.getByTestId('open-center-btn'));

    // Filter by CRITICAL
    fireEvent.click(screen.getByTestId('filter-severity-critical'));
    expect(screen.getByTestId('alert-card-test-alert-1')).toBeInTheDocument();
    expect(screen.getByTestId('alert-card-test-alert-2')).toBeInTheDocument();
    expect(screen.queryByTestId('alert-card-test-alert-3')).not.toBeInTheDocument();
    expect(screen.queryByTestId('alert-card-test-alert-4')).not.toBeInTheDocument();

    // Filter by WARNING
    fireEvent.click(screen.getByTestId('filter-severity-warning'));
    expect(screen.queryByTestId('alert-card-test-alert-1')).not.toBeInTheDocument();
    expect(screen.getByTestId('alert-card-test-alert-3')).toBeInTheDocument();

    // Reset to ALL
    fireEvent.click(screen.getByTestId('filter-severity-all'));
    expect(screen.getByTestId('alert-card-test-alert-1')).toBeInTheDocument();
    expect(screen.getByTestId('alert-card-test-alert-3')).toBeInTheDocument();
  });

  // Acceptance Criteria: Mainly filter by Unresolved and Resolved
  it('Alerts Center mainly filters by Unresolved and Resolved status', () => {
    const mixedAlerts: FieldAlert[] = [
      {
        id: 'unresolved-alert-1',
        fieldId: 'f-1',
        fieldName: 'Field 1',
        type: 'ACUTE_DROUGHT_STRESS',
        severity: 'CRITICAL',
        title: 'Active Drought',
        message: 'Under 15%',
        metricValue: '12%',
        timestamp: new Date().toISOString(),
        isRead: false,
        isDismissed: false,
        isResolved: false,
      },
      {
        id: 'resolved-alert-2',
        fieldId: 'f-2',
        fieldName: 'Field 2',
        type: 'WATERLOGGING',
        severity: 'WARNING',
        title: 'Past Waterlogging',
        message: 'Drained to 35%',
        metricValue: '35%',
        timestamp: new Date().toISOString(),
        isRead: true,
        isDismissed: false,
        isResolved: true,
        resolvedAt: new Date().toISOString(),
        resolutionNote: 'Soil drained successfully.',
      },
    ];

    render(
      <AlertProvider initialAlerts={mixedAlerts}>
        <TestModalOpener />
      </AlertProvider>
    );

    // Open Alerts Center
    fireEvent.click(screen.getByTestId('open-center-btn'));

    // Default view is UNRESOLVED: only unresolved-alert-1 is visible
    expect(screen.getByTestId('alert-card-unresolved-alert-1')).toBeInTheDocument();
    expect(screen.queryByTestId('alert-card-resolved-alert-2')).not.toBeInTheDocument();

    // Click Resolved filter tab
    fireEvent.click(screen.getByTestId('filter-status-resolved'));
    expect(screen.queryByTestId('alert-card-unresolved-alert-1')).not.toBeInTheDocument();
    expect(screen.getByTestId('alert-card-resolved-alert-2')).toBeInTheDocument();

    // Click All Alerts filter tab
    fireEvent.click(screen.getByTestId('filter-status-all'));
    expect(screen.getByTestId('alert-card-unresolved-alert-1')).toBeInTheDocument();
    expect(screen.getByTestId('alert-card-resolved-alert-2')).toBeInTheDocument();
  });

  // Additional Acceptance Criteria: Inspect Field navigation link
  it('Clicking Inspect Field calls navigation callback with field ID', () => {
    const handleSelectField = vi.fn();

    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <AlertsCenterModal onSelectField={handleSelectField} />
        <button
          data-testid="open-modal-direct"
          onClick={() => {
            // Context will be tested via helper
          }}
        />
      </AlertProvider>
    );

    // We can test NotificationBell onSelectField
    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <NotificationBell onSelectField={handleSelectField} />
      </AlertProvider>
    );

    // Open bell dropdown
    const bell = screen.getAllByTestId('notification-bell')[0];
    fireEvent.click(bell);

    // Click first alert item
    const alertItem = screen.getByTestId('alert-item-test-alert-1');
    fireEvent.click(alertItem);

    expect(handleSelectField).toHaveBeenCalledWith('field-01');
  });

  // Acceptance Criteria: Evaluates alert triggers (Drought, Frost, Waterlogging, Hardware)
  it('Evaluates emergency alert triggers from field telemetry and weather forecasts', () => {
    const mockFields: FieldDashboardData[] = [
      {
        ...MOCK_FIELDS_DASHBOARD[0],
        field: {
          ...MOCK_FIELDS_DASHBOARD[0].field,
          field_id: 'field-101',
          name: 'North Pivot',
        },
        telemetry: {
          ...MOCK_FIELDS_DASHBOARD[0].telemetry,
          moisture_10cm: 12.0,
          moisture_30cm: 11.5,
          moisture_60cm: 13.0,
        },
        sensorHealth: {
          ...MOCK_FIELDS_DASHBOARD[0].sensorHealth,
          status: 'Offline',
        },
        hourly24hHistory: Array.from({ length: 14 }).map((_, i) => ({
          timestamp: new Date(Date.now() - i * 3600 * 1000).toISOString(),
          hourLabel: `${i}h`,
          moisture_10cm: 12.0,
          moisture_30cm: 11.5,
          moisture_60cm: 13.0,
          avgMoisture: 12.0,
        })),
      },
    ];

    const mockWeather = {
      locationName: 'Simcoe Research Station',
      currentTempC: 3.0,
      currentCondition: 'cloudy' as const,
      currentConditionLabel: 'Cloudy',
      sevenDayRainTotalMm: 0,
      sevenDayAvgEt0Mm: 3.5,
      forecast: [
        {
          date: '2026-11-26',
          dayName: 'Tomorrow',
          fullDateFormatted: 'Nov 26',
          tempHighC: 4.0,
          tempLowC: -2.0, // Sub-zero frost hazard!
          precipitationProbabilityPct: 10,
          expectedRainMm: 0,
          et0Mm: 2.1,
          humidityPct: 60,
          condition: 'partly_cloudy' as const,
          conditionLabel: 'Partly Cloudy',
        },
      ],
    };

    const evaluated = evaluateFieldAlerts(mockFields, mockWeather, []);
    expect(evaluated.length).toBeGreaterThanOrEqual(2);

    const hasFrostAlert = evaluated.some((a) => a.type === 'FROST_WARNING' && a.severity === 'CRITICAL');
    const hasDroughtAlert = evaluated.some((a) => a.type === 'ACUTE_DROUGHT_STRESS' && a.severity === 'CRITICAL');
    expect(hasFrostAlert).toBe(true);
    expect(hasDroughtAlert).toBe(true);
  });

  // Acceptance Criteria: Field Card displays active emergency banner and handles resolve
  it('FieldCard renders active emergency alert banner and allows resolving condition', () => {
    const mockField = {
      ...MOCK_FIELDS_DASHBOARD[0],
      field: {
        ...MOCK_FIELDS_DASHBOARD[0].field,
        field_id: 'field-01',
      },
    };

    render(
      <AlertProvider initialAlerts={mockSampleAlerts}>
        <FieldCard data={mockField} />
      </AlertProvider>
    );

    // Initial: active alert banner is rendered on FieldCard
    const banner = screen.getByTestId('field-alert-banner');
    expect(banner).toBeInTheDocument();
    expect(banner).toHaveClass('banner-critical');
    expect(banner).toHaveTextContent('Acute Moisture Stress Alert');

    // Click Resolve button on FieldCard
    const resolveBtn = screen.getByTestId('resolve-field-alert-btn');
    fireEvent.click(resolveBtn);

    // After resolving, active emergency banner disappears and resolved banner appears
    expect(screen.queryByTestId('field-alert-banner')).not.toBeInTheDocument();
    expect(screen.getByTestId('field-resolved-banner')).toBeInTheDocument();
  });

  // Acceptance Criteria: Auto-resolution clears alert when soil moisture recovers to optimal
  it('Auto-resolution clears drought alert when soil moisture returns to optimal zone', () => {
    const activeDroughtAlert: FieldAlert = {
      id: 'drought-1',
      fieldId: 'field-101',
      fieldName: 'North Pivot',
      type: 'ACUTE_DROUGHT_STRESS',
      severity: 'CRITICAL',
      title: 'Acute Drought Stress',
      message: 'Moisture < 15%',
      metricValue: '12%',
      timestamp: new Date().toISOString(),
      isRead: false,
      isDismissed: false,
    };

    // Recovered field: root zone moisture is now 25.5% (optimal!)
    const recoveredField: FieldDashboardData = {
      ...MOCK_FIELDS_DASHBOARD[0],
      field: {
        ...MOCK_FIELDS_DASHBOARD[0].field,
        field_id: 'field-101',
      },
      telemetry: {
        ...MOCK_FIELDS_DASHBOARD[0].telemetry,
        moisture_30cm: 25.5,
      },
    };

    const { updatedAlerts, newlyResolved } = resolveRecoveredAlerts(
      [recoveredField],
      null,
      [activeDroughtAlert]
    );

    expect(newlyResolved.length).toBe(1);
    expect(newlyResolved[0].isResolved).toBe(true);
    expect(newlyResolved[0].resolutionNote).toContain('25.5% VWC');
    expect(updatedAlerts[0].isResolved).toBe(true);
  });

  // Test Bell trigger button in dropdown
  it('Clicking Test Alert in notification bell dropdown dispatches live emergency alert', () => {
    render(
      <AlertProvider initialAlerts={[]}>
        <NotificationBell />
      </AlertProvider>
    );

    // Bell starts with 0 unread
    expect(screen.queryByTestId('notification-badge')).not.toBeInTheDocument();

    // Click bell to open dropdown
    fireEvent.click(screen.getByTestId('notification-bell'));

    // Click Test Alert button
    const testAlertBtn = screen.getByTestId('test-alert-event-btn');
    fireEvent.click(testAlertBtn);

    // Badge now displays 1 unread alert
    const badge = screen.getByTestId('notification-badge');
    expect(badge).toBeInTheDocument();
    expect(badge).toHaveTextContent('1');
  });
});
