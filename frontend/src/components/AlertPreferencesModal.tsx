import React, { useState } from 'react';
import { X, Save, Bell, Mail, MessageSquare, Check } from 'lucide-react';
import { useAlerts } from '../context/AlertContext';
import type { NotificationChannelPreferences } from '../types/alert';

export const AlertPreferencesModal: React.FC = () => {
  const { preferences, updatePreferences, isPreferencesOpen, setIsPreferencesOpen } = useAlerts();

  const [formState, setFormState] = useState<NotificationChannelPreferences>(preferences);
  const [savedSuccess, setSavedSuccess] = useState(false);

  if (!isPreferencesOpen) return null;

  const handleToggle = (key: keyof NotificationChannelPreferences) => {
    setFormState((prev) => {
      const nextVal = !prev[key];
      return { ...prev, [key]: nextVal };
    });
    // Sync update to context & localStorage
    const nextVal = !formState[key];
    updatePreferences({ [key]: nextVal });
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updatePreferences(formState);
    setSavedSuccess(true);
    setTimeout(() => {
      setSavedSuccess(false);
      setIsPreferencesOpen(false);
    }, 600);
  };

  return (
    <div className="alerts-center-overlay" data-testid="alert-preferences-modal">
      <div className="alert-preferences-dialog">
        {/* Header */}
        <div className="preferences-header">
          <div className="modal-title-group">
            <div className="modal-icon-badge">
              <Bell size={20} color="#10b981" />
            </div>
            <div>
              <h3 className="modal-title">Emergency Alert Notification Settings</h3>
              <p className="modal-subtitle">
                Configure delivery channels and emergency thresholds for crop critical events.
              </p>
            </div>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            onClick={() => setIsPreferencesOpen(false)}
            data-testid="close-preferences-modal-btn"
            aria-label="Close"
          >
            <X size={18} />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSave} className="preferences-form" data-testid="preferences-form">
          {/* Notification Channels Section */}
          <div className="preferences-section">
            <h4 className="preferences-section-title">Delivery Channels</h4>

            {/* In-App Channel */}
            <div className="channel-card">
              <div className="channel-info">
                <div className="channel-icon-box inapp-icon">
                  <Bell size={18} color="#10b981" />
                </div>
                <div>
                  <span className="channel-name">In-App Notification Banners & Toasts</span>
                  <span className="channel-desc">
                    Display high-visibility animated toasts and notification counter on the active dashboard.
                  </span>
                </div>
              </div>
              <label className="toggle-switch">
                <input
                  type="checkbox"
                  checked={formState.inAppEnabled}
                  onChange={() => handleToggle('inAppEnabled')}
                  data-testid="channel-inapp-toggle"
                />
                <span className="toggle-slider" />
              </label>
            </div>

            {/* Email Channel */}
            <div className="channel-card">
              <div className="channel-info">
                <div className="channel-icon-box email-icon">
                  <Mail size={18} color="#3b82f6" />
                </div>
                <div style={{ flex: 1 }}>
                  <span className="channel-name">Email Emergency Dispatch</span>
                  <span className="channel-desc">
                    Send immediate email summaries for critical frost and drought emergencies.
                  </span>
                  {formState.emailEnabled && (
                    <div className="channel-input-wrapper" style={{ marginTop: '0.4rem' }}>
                      <input
                        type="email"
                        className="form-input channel-text-input"
                        value={formState.emailAddress}
                        onChange={(e) => {
                          const email = e.target.value;
                          setFormState((prev) => ({ ...prev, emailAddress: email }));
                          updatePreferences({ emailAddress: email });
                        }}
                        placeholder="farmer@agrisphere.com"
                        data-testid="preference-email-input"
                      />
                    </div>
                  )}
                </div>
              </div>
              <label className="toggle-switch">
                <input
                  type="checkbox"
                  checked={formState.emailEnabled}
                  onChange={() => handleToggle('emailEnabled')}
                  data-testid="channel-email-toggle"
                />
                <span className="toggle-slider" />
              </label>
            </div>

            {/* SMS Channel (Allowed in preferences, mock provider) */}
            <div className="channel-card">
              <div className="channel-info">
                <div className="channel-icon-box sms-icon">
                  <MessageSquare size={18} color="#8b5cf6" />
                </div>
                <div style={{ flex: 1 }}>
                  <span className="channel-name">SMS / Mobile Dispatch</span>
                  <span className="channel-desc">
                    Receive urgent SMS notifications on your mobile device for critical crop emergencies.
                  </span>
                  {formState.smsEnabled && (
                    <div className="channel-input-wrapper" style={{ marginTop: '0.4rem' }}>
                      <input
                        type="tel"
                        className="form-input channel-text-input"
                        value={formState.phoneNumber || ''}
                        onChange={(e) => {
                          const phone = e.target.value;
                          setFormState((prev) => ({ ...prev, phoneNumber: phone }));
                          updatePreferences({ phoneNumber: phone });
                        }}
                        placeholder="+1 (555) 019-2834"
                        data-testid="preference-sms-input"
                      />
                    </div>
                  )}
                </div>
              </div>
              <label className="toggle-switch">
                <input
                  type="checkbox"
                  checked={formState.smsEnabled}
                  onChange={() => handleToggle('smsEnabled')}
                  data-testid="channel-sms-toggle"
                />
                <span className="toggle-slider" />
              </label>
            </div>
          </div>

          {/* Filtering & Trigger Thresholds */}
          <div className="preferences-section">
            <h4 className="preferences-section-title">Emergency Alert Categories</h4>

            <div className="category-toggles-grid">
              <div className="category-toggle-item">
                <span className="category-toggle-label">Critical Alerts Only</span>
                <label className="toggle-switch toggle-switch-sm">
                  <input
                    type="checkbox"
                    checked={formState.criticalOnly}
                    onChange={() => handleToggle('criticalOnly')}
                    data-testid="critical-only-toggle"
                  />
                  <span className="toggle-slider" />
                </label>
              </div>

              <div className="category-toggle-item">
                <span className="category-toggle-label">Acute Drought Stress (&lt; 15% VWC)</span>
                <label className="toggle-switch toggle-switch-sm">
                  <input
                    type="checkbox"
                    checked={formState.droughtStressAlerts}
                    onChange={() => handleToggle('droughtStressAlerts')}
                    data-testid="category-drought-toggle"
                  />
                  <span className="toggle-slider" />
                </label>
              </div>

              <div className="category-toggle-item">
                <span className="category-toggle-label">Sub-Zero Frost Warnings (&lt; 1°C)</span>
                <label className="toggle-switch toggle-switch-sm">
                  <input
                    type="checkbox"
                    checked={formState.frostRiskAlerts}
                    onChange={() => handleToggle('frostRiskAlerts')}
                    data-testid="category-frost-toggle"
                  />
                  <span className="toggle-slider" />
                </label>
              </div>

              <div className="category-toggle-item">
                <span className="category-toggle-label">Waterlogging Hypoxia (&gt; 45% VWC)</span>
                <label className="toggle-switch toggle-switch-sm">
                  <input
                    type="checkbox"
                    checked={formState.waterloggingAlerts}
                    onChange={() => handleToggle('waterloggingAlerts')}
                    data-testid="category-waterlogging-toggle"
                  />
                  <span className="toggle-slider" />
                </label>
              </div>

              <div className="category-toggle-item">
                <span className="category-toggle-label">IoT Sensor Hardware & Battery Faults</span>
                <label className="toggle-switch toggle-switch-sm">
                  <input
                    type="checkbox"
                    checked={formState.hardwareFaultAlerts}
                    onChange={() => handleToggle('hardwareFaultAlerts')}
                    data-testid="category-hardware-toggle"
                  />
                  <span className="toggle-slider" />
                </label>
              </div>
            </div>
          </div>

          {/* Action Buttons */}
          <div className="modal-actions-bar">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setIsPreferencesOpen(false)}
              data-testid="cancel-preferences-btn"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="btn-primary"
              data-testid="save-preferences-btn"
            >
              {savedSuccess ? (
                <>
                  <Check size={15} />
                  <span>Saved!</span>
                </>
              ) : (
                <>
                  <Save size={15} />
                  <span>Save Preferences</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
