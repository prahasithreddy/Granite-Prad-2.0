import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { describe, expect, it, vi } from 'vitest';
import { AuthProvider } from './AuthProvider';
import { LoginPage } from './LoginPage';
import { AuthContext, canEdit, type AuthState } from './context';
import { api } from '../../lib/api';
import type { Session } from '../../types';

const auth: AuthState = { session: null, loading: false, error: null, refresh: vi.fn(), login: vi.fn(), logout: vi.fn() };
function renderLogin(overrides: Partial<AuthState> = {}) {
  return render(<MemoryRouter><AuthContext.Provider value={{ ...auth, ...overrides }}><LoginPage /></AuthContext.Provider></MemoryRouter>);
}

describe('login and authorization', () => {
  it('renders accessible sign-in and administrator setup guidance without live network', () => {
    const fetchMock = vi.fn(); vi.stubGlobal('fetch', fetchMock);
    renderLogin();
    expect(screen.getByRole('textbox', { name: 'Email address' })).toBeRequired();
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password');
    expect(screen.getByText(/workspace administrator/i)).toBeInTheDocument();
    expect(screen.queryByText(/register|sign up/i)).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it('submits credentials, surfaces failures, and clears the password', async () => {
    const login = vi.fn().mockRejectedValue(new Error('Invalid credentials'));
    const user = userEvent.setup();
    renderLogin({ login });
    await user.type(screen.getByLabelText('Email address'), 'analyst@example.test');
    await user.type(screen.getByLabelText('Password'), 'test-only-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(login).toHaveBeenCalledWith('analyst@example.test', 'test-only-password');
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid credentials');
    expect(screen.getByLabelText('Password')).toHaveValue('');
  });
  it('restores a cookie session, logs in without CSRF, then uses CSRF for mutations', async () => {
    const session: Session = { id: 'user-test', email: 'user@example.test', role: 'admin', csrf_token: 'test-memory-token' };
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Not authenticated' }), { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify(session), { status: 200 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal('fetch', fetchMock);
    const storage = vi.spyOn(Storage.prototype, 'setItem');
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter initialEntries={['/login']}><AuthProvider><Routes><Route path="/login" element={<LoginPage />} /><Route path="/" element={<p>Authenticated workspace</p>} /></Routes></AuthProvider></MemoryRouter></QueryClientProvider>);
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    fireEvent.change(screen.getByLabelText('Email address'), { target: { value: session.email } });
    fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'test-only' } });
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Authenticated workspace')).toBeInTheDocument();
    await api('/auth/logout', { method: 'POST' });
    expect(new Headers(fetchMock.mock.calls[1]?.[1]?.headers).has('X-CSRF-Token')).toBe(false);
    expect(new Headers(fetchMock.mock.calls[2]?.[1]?.headers).get('X-CSRF-Token')).toBe(session.csrf_token);
    expect(storage).not.toHaveBeenCalled();
    client.clear();
  });
  it.each(['admin', 'analyst'] as const)('allows %s to mutate', (role) => expect(canEdit(role)).toBe(true));
  it.each(['viewer', 'sales', undefined] as const)('keeps %s read-only', (role) => expect(canEdit(role)).toBe(false));
});