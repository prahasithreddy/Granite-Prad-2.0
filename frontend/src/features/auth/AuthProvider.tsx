import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, ApiError, setCsrfToken, subscribeUnauthorized } from '../../lib/api';
import type { Session } from '../../types';
import { AuthContext } from './context';

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<Error | null>(null);
  const clear = useCallback(() => {
    setCsrfToken(null);
    setSession(null);
    void client.cancelQueries();
    client.clear();
  }, [client]);
  const refresh = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setError(null);
    try {
      const current = await api<Session>('/auth/me', { signal });
      if (!signal?.aborted) { setCsrfToken(current.csrf_token); setSession(current); }
    } catch (cause) {
      if (signal?.aborted) return;
      clear();
      if (!(cause instanceof ApiError && cause.status === 401)) setError(cause instanceof Error ? cause : new Error('Cannot load session.'));
    } finally { if (!signal?.aborted) setLoading(false); }
  }, [clear]);
  useEffect(() => subscribeUnauthorized(clear), [clear]);
  useEffect(() => {
    const controller = new AbortController();
    void refresh(controller.signal);
    return () => controller.abort();
  }, [refresh]);
  async function login(email: string, password: string) {
    const current = await api<Session>('/auth/login', { method: 'POST', body: { email, password } });
    clear();
    setError(null);
    setCsrfToken(current.csrf_token);
    setSession(current);
  }
  async function logout() {
    await api<void>('/auth/logout', { method: 'POST' });
    clear();
  }
  return <AuthContext.Provider value={{ session, loading, error, refresh, login, logout }}>{children}</AuthContext.Provider>;
}