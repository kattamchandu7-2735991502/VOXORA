import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiFetch, getToken, setToken } from '../api';
import type { TokenResponse, User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  officerLogin: (officerId: string, password: string) => Promise<{ user: User; redirectPath: string }>;
  register: (payload: Record<string, string>) => Promise<TokenResponse>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    const token = getToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<User>('/api/auth/me');
      setUser(me);
    } catch {
      setToken(null);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    const onExpired = () => {
      setToken(null);
      setUser(null);
    };
    window.addEventListener('voxora-session-expired', onExpired);
    return () => window.removeEventListener('voxora-session-expired', onExpired);
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<User> => {
    const res = await apiFetch<TokenResponse>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const officerLogin = useCallback(
    async (officerId: string, password: string): Promise<{ user: User; redirectPath: string }> => {
      const res = await apiFetch<TokenResponse>('/api/auth/officer-login', {
        method: 'POST',
        body: JSON.stringify({ officer_id: officerId.trim().toUpperCase(), password }),
      });
      setToken(res.access_token);
      setUser(res.user);
      const fallback =
        res.user.role === 'super_admin'
          ? '/gov/admin'
          : res.user.department_slug
          ? `/gov/dept/${res.user.department_slug}`
          : '/gov';
      return { user: res.user, redirectPath: res.redirect_path || fallback };
    },
    []
  );

  const register = useCallback(async (payload: Record<string, string>): Promise<TokenResponse> => {
    const res = await apiFetch<TokenResponse>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setToken(res.access_token);
    setUser(res.user);
    return res;
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch('/api/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setToken(null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider value={{ user, loading, login, officerLogin, register, logout, refreshUser }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
