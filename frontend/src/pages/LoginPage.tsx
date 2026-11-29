import React, { useState } from 'react';
import {
  Sprout,
  Wheat,
  Microscope,
  BarChart3,
  ShieldCheck,
  Mail,
  Lock,
  Eye,
  EyeOff,
  AlertCircle,
  Info,
  ArrowRight,
  Loader2,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

// Demo credential presets for the presentation
const DEMO_ACCOUNTS = [
  { label: 'Farmer',     email: 'farmer@demo.com', password: 'Demo1234!', role: 'FARMER',     Icon: Wheat },
  { label: 'Agronomist', email: 'agro@demo.com',   password: 'Demo1234!', role: 'AGRONOMIST', Icon: Microscope },
  { label: 'Buyer',      email: 'buyer@demo.com',  password: 'Demo1234!', role: 'BUYER',      Icon: BarChart3 },
  { label: 'Admin',      email: 'admin@demo.com',  password: 'Demo1234!', role: 'ADMIN',      Icon: ShieldCheck },
] as const;

export const LoginPage: React.FC = () => {
  const { login, isLoading, error } = useAuth();
  const [email, setEmail]       = useState('farmer@demo.com');
  const [password, setPassword] = useState('Demo1234!');
  const [showPass, setShowPass] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    login(email, password);
  };

  const fillPreset = (acc: typeof DEMO_ACCOUNTS[number]) => {
    setEmail(acc.email);
    setPassword(acc.password);
  };

  return (
    <div style={styles.page}>
      {/* Background grid decoration */}
      <div style={styles.bgGrid} />

      <div style={styles.card}>
        {/* Logo / Brand */}
        <div style={styles.brand}>
          <div style={styles.logoBadge}>
            <Sprout size={24} strokeWidth={2.2} color="#10b981" />
          </div>
          <div>
            <div style={styles.brandName}>Agrisphere Precision</div>
            <div style={styles.brandSub}>Smart Crop &amp; Soil Moisture Intelligence</div>
          </div>
        </div>

        <div style={styles.divider} />

        <h1 style={styles.heading}>Sign in to your account</h1>
        <p style={styles.subHeading}>Select a role preset or enter your credentials</p>

        {/* Quick preset buttons */}
        <div style={styles.presetGrid}>
          {DEMO_ACCOUNTS.map((acc) => {
            const { label, email: accEmail, role, Icon } = acc;
            const active = email === accEmail;
            return (
              <button
                key={role}
                onClick={() => fillPreset(acc)}
                style={{
                  ...styles.presetBtn,
                  ...(active ? styles.presetBtnActive : {}),
                }}
                type="button"
              >
                <span
                  style={{
                    ...styles.presetIconWrap,
                    ...(active ? styles.presetIconWrapActive : {}),
                  }}
                >
                  <Icon size={15} strokeWidth={2} color={active ? '#10b981' : '#94a3b8'} />
                </span>
                <span>{label}</span>
              </button>
            );
          })}
        </div>

        {/* Login form */}
        <form onSubmit={handleSubmit} style={styles.form}>
          <label style={styles.label}>
            Email address
            <div style={styles.inputWrap}>
              <Mail size={16} strokeWidth={1.9} color="#64748b" style={styles.inputLeadingIcon} />
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                autoComplete="username"
                style={{ ...styles.input, paddingLeft: '2.5rem' }}
                placeholder="you@example.com"
              />
            </div>
          </label>

          <label style={styles.label}>
            Password
            <div style={styles.inputWrap}>
              <Lock size={16} strokeWidth={1.9} color="#64748b" style={styles.inputLeadingIcon} />
              <input
                type={showPass ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
                style={{ ...styles.input, paddingLeft: '2.5rem', paddingRight: '2.75rem' }}
                placeholder="••••••••"
              />
              <button
                type="button"
                onClick={() => setShowPass((v) => !v)}
                style={styles.eyeBtn}
                aria-label="Toggle password visibility"
              >
                {showPass ? (
                  <EyeOff size={16} strokeWidth={1.9} color="#94a3b8" />
                ) : (
                  <Eye size={16} strokeWidth={1.9} color="#94a3b8" />
                )}
              </button>
            </div>
          </label>

          {error && (
            <div style={styles.errorBox}>
              <AlertCircle size={16} strokeWidth={2} color="#f87171" style={{ flexShrink: 0 }} />
              <span>{error}</span>
            </div>
          )}

          <button type="submit" disabled={isLoading} style={styles.submitBtn}>
            {isLoading ? (
              <span style={styles.btnInner}>
                <Loader2 size={17} strokeWidth={2.2} style={styles.spinner} />
                <span>Signing in...</span>
              </span>
            ) : (
              <span style={styles.btnInner}>
                <span>Sign In</span>
                <ArrowRight size={17} strokeWidth={2.2} />
              </span>
            )}
          </button>
        </form>

        {/* JWT info callout for demo */}
        <div style={styles.infoBox}>
          <Info size={16} strokeWidth={2} color="#38bdf8" style={{ flexShrink: 0, marginTop: '2px' }} />
          <span>
            After login, open <strong>Dev Tools → Application → Local Storage</strong>{' '}
            to inspect the JWT access token stored under <code>naa_auth</code>.
          </span>
        </div>
      </div>

      <style>{`
        @keyframes spin {
          from { transform: rotate(0deg); }
          to { transform: rotate(360deg); }
        }
      `}</style>
    </div>
  );
};

// ─── Inline styles (matches dark theme variables) ─────────────────────────────
const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: '100vh',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: '#080c14',
    padding: '2rem',
    position: 'relative',
    overflow: 'hidden',
  },
  bgGrid: {
    position: 'absolute',
    inset: 0,
    backgroundImage:
      'linear-gradient(rgba(16,185,129,0.04) 1px, transparent 1px), ' +
      'linear-gradient(90deg, rgba(16,185,129,0.04) 1px, transparent 1px)',
    backgroundSize: '40px 40px',
    pointerEvents: 'none',
  },
  card: {
    position: 'relative',
    width: '100%',
    maxWidth: '460px',
    backgroundColor: '#111726',
    border: '1px solid rgba(255,255,255,0.08)',
    borderRadius: '16px',
    padding: '2.5rem',
    boxShadow: '0 20px 60px -10px rgba(0,0,0,0.6), 0 0 40px -10px rgba(16,185,129,0.1)',
  },
  brand: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.9rem',
    marginBottom: '1.5rem',
  },
  logoBadge: {
    width: '44px',
    height: '44px',
    borderRadius: '12px',
    background: 'linear-gradient(135deg, rgba(16,185,129,0.18) 0%, rgba(5,150,105,0.08) 100%)',
    border: '1px solid rgba(16,185,129,0.35)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    boxShadow: '0 0 20px -4px rgba(16,185,129,0.35)',
    flexShrink: 0,
  },
  brandName: {
    fontSize: '1.3rem',
    fontWeight: 700,
    color: '#f8fafc',
    fontFamily: 'Outfit, sans-serif',
    letterSpacing: '-0.3px',
  },
  brandSub: {
    fontSize: '0.78rem',
    color: '#64748b',
    fontFamily: 'Plus Jakarta Sans, sans-serif',
  },
  divider: {
    height: '1px',
    backgroundColor: 'rgba(255,255,255,0.07)',
    marginBottom: '1.5rem',
  },
  heading: {
    fontSize: '1.25rem',
    fontWeight: 700,
    color: '#f8fafc',
    marginBottom: '0.35rem',
    fontFamily: 'Outfit, sans-serif',
  },
  subHeading: {
    fontSize: '0.85rem',
    color: '#64748b',
    marginBottom: '1.25rem',
  },
  presetGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: '0.6rem',
    marginBottom: '1.5rem',
  },
  presetBtn: {
    display: 'flex',
    alignItems: 'center',
    gap: '0.6rem',
    padding: '0.55rem 0.75rem',
    borderRadius: '10px',
    border: '1px solid rgba(255,255,255,0.09)',
    backgroundColor: 'rgba(255,255,255,0.03)',
    color: '#94a3b8',
    fontSize: '0.83rem',
    fontWeight: 500,
    cursor: 'pointer',
    textAlign: 'left' as const,
    transition: 'all 0.15s ease',
    fontFamily: 'Plus Jakarta Sans, sans-serif',
  },
  presetBtnActive: {
    backgroundColor: 'rgba(16,185,129,0.12)',
    borderColor: 'rgba(16,185,129,0.45)',
    color: '#ecfdf5',
    boxShadow: '0 0 16px -6px rgba(16,185,129,0.4)',
  },
  presetIconWrap: {
    width: '26px',
    height: '26px',
    borderRadius: '7px',
    backgroundColor: 'rgba(255,255,255,0.05)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  presetIconWrapActive: {
    backgroundColor: 'rgba(16,185,129,0.18)',
  },
  form: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: '1rem',
  },
  label: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: '0.4rem',
    fontSize: '0.82rem',
    fontWeight: 500,
    color: '#94a3b8',
    fontFamily: 'Plus Jakarta Sans, sans-serif',
  },
  inputWrap: {
    position: 'relative' as const,
    display: 'flex',
    alignItems: 'center',
  },
  inputLeadingIcon: {
    position: 'absolute' as const,
    left: '0.85rem',
    pointerEvents: 'none' as const,
  },
  input: {
    backgroundColor: '#0f172a',
    border: '1px solid rgba(255,255,255,0.1)',
    borderRadius: '8px',
    padding: '0.68rem 0.9rem',
    color: '#f8fafc',
    fontSize: '0.9rem',
    outline: 'none',
    fontFamily: 'Plus Jakarta Sans, sans-serif',
    width: '100%',
  },
  eyeBtn: {
    position: 'absolute' as const,
    right: '0.75rem',
    top: '50%',
    transform: 'translateY(-50%)',
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '2px',
  },
  errorBox: {
    backgroundColor: 'rgba(239,68,68,0.1)',
    border: '1px solid rgba(239,68,68,0.3)',
    borderRadius: '8px',
    padding: '0.65rem 0.9rem',
    color: '#fca5a5',
    fontSize: '0.85rem',
    display: 'flex',
    alignItems: 'center',
    gap: '0.5rem',
    fontFamily: 'Plus Jakarta Sans, sans-serif',
  },
  submitBtn: {
    marginTop: '0.25rem',
    background: 'linear-gradient(135deg, #10b981 0%, #059669 100%)',
    border: 'none',
    borderRadius: '10px',
    padding: '0.8rem',
    color: '#fff',
    fontSize: '0.95rem',
    fontWeight: 600,
    cursor: 'pointer',
    letterSpacing: '0.3px',
    fontFamily: 'Outfit, sans-serif',
    boxShadow: '0 4px 15px -3px rgba(16,185,129,0.4)',
    transition: 'opacity 0.15s',
  },
  btnInner: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: '0.5rem',
  },
  spinner: {
    animation: 'spin 1s linear infinite',
  },
  infoBox: {
    marginTop: '1.25rem',
    backgroundColor: 'rgba(6,182,212,0.08)',
    border: '1px solid rgba(6,182,212,0.2)',
    borderRadius: '8px',
    padding: '0.7rem 0.9rem',
    color: '#94a3b8',
    fontSize: '0.78rem',
    display: 'flex',
    alignItems: 'flex-start',
    gap: '0.55rem',
    lineHeight: 1.5,
    fontFamily: 'Plus Jakarta Sans, sans-serif',
  },
};
