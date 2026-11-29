import React, { createContext, useContext, useState, useCallback } from 'react';

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  role: 'FARMER' | 'AGRONOMIST' | 'BUYER' | 'ADMIN';
  access_token: string;
  refresh_token?: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => void;
  isLoading: boolean;
  error: string | null;
}

const AuthContext = createContext<AuthContextValue | null>(null);

const LS_KEY = 'naa_auth';

function loadFromStorage(): AuthUser | null {
  try {
    const raw = localStorage.getItem(LS_KEY);
    return raw ? (JSON.parse(raw) as AuthUser) : null;
  } catch {
    return null;
  }
}

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(loadFromStorage);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const login = useCallback(async (email: string, password: string) => {
    setIsLoading(true);
    setError(null);
    try {
      // OAuth2 password flow — standard form-encoded body
      const form = new URLSearchParams();
      form.append('username', email);
      form.append('password', password);
      form.append('grant_type', 'password');

      const res = await fetch('/api/v1/auth/login', {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: form.toString(),
      });

      if (!res.ok) {
        const detail = await res.json().catch(() => ({}));
        throw new Error(detail?.detail || `HTTP ${res.status} – Invalid credentials`);
      }

      const data = await res.json();

      // Decode JWT payload to get user info (no verification — server already did it)
      let role: AuthUser['role'] = 'FARMER';
      let userId = '';
      let fullName = email;
      try {
        const payload = JSON.parse(atob(data.access_token.split('.')[1]));
        const rawRole = String(payload.roles?.[0] ?? payload.role ?? 'FARMER').toUpperCase();
        role = (['FARMER', 'AGRONOMIST', 'BUYER', 'ADMIN'].includes(rawRole)
          ? rawRole
          : 'FARMER') as AuthUser['role'];
        userId = payload.sub ?? '';
        fullName = payload.full_name ?? payload.name ?? email;
      } catch { /* use defaults */ }

      const authUser: AuthUser = {
        id: userId,
        email,
        full_name: fullName,
        role,
        access_token: data.access_token,
        refresh_token: data.refresh_token,
      };

      localStorage.setItem(LS_KEY, JSON.stringify(authUser));
      setUser(authUser);
    } catch (err: any) {
      setError(err.message ?? 'Login failed');
    } finally {
      setIsLoading(false);
    }
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem(LS_KEY);
    setUser(null);
    setError(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, login, logout, isLoading, error }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}

export function useOptionalAuth() {
  return useContext(AuthContext);
}
