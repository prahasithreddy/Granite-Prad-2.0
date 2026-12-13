import { act, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AuthProvider } from './AuthProvider';
import { useAuth } from './context';
import { api, setCsrfToken } from '../../lib/api';

const fetchMock = vi.fn<typeof fetch>();
const session = { id: 'test-user', email: 'auth@example.test', role: 'analyst', csrf_token: 'restored-token' };
beforeEach(() => { fetchMock.mockReset(); vi.stubGlobal('fetch', fetchMock); setCsrfToken(null); });

function SessionProbe() {
  const { session: current, loading, error, logout } = useAuth();
  if (loading) return <p>Restoring session</p>;
  if (error) return <p role="alert">{error.message}</p>;
  return <><p>{current?.email ?? 'Signed out'}</p><button onClick={() => { void logout(); }}>Log out</button></>;
}

function setup() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(<QueryClientProvider client={client}><AuthProvider><SessionProbe /></AuthProvider></QueryClientProvider>);
  return client;
}

describe('session lifecycle', () => {
  it('restores CSRF from auth/me and clears query data after a protected 401', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(session), { status: 200 }));
    const client = setup();
    await screen.findByText(session.email);
    client.setQueryData(['private-buyers'], [{ id: 'previous-session-record' }]);
    fetchMock.mockResolvedValueOnce(new Response('{"detail":"Session expired"}', { status: 401 }));
    await act(async () => { await expect(api('/buyers')).rejects.toMatchObject({ status: 401 }); });
    expect(await screen.findByText('Signed out')).toBeInTheDocument();
    expect(client.getQueryData(['private-buyers'])).toBeUndefined();
    await expect(api('/products', { method: 'POST', body: {} })).rejects.toMatchObject({ status: 403 });
  });
  it('logs out with the restored CSRF token then clears the session and cache', async () => {
    fetchMock.mockResolvedValueOnce(new Response(JSON.stringify(session), { status: 200 }));
    const user = userEvent.setup();
    const client = setup();
    await screen.findByText(session.email);
    client.setQueryData(['private-data'], { id: 'test' });
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await user.click(screen.getByRole('button', { name: 'Log out' }));
    await screen.findByText('Signed out');
    expect(client.getQueryData(['private-data'])).toBeUndefined();
    const options = fetchMock.mock.calls[1]?.[1];
    expect(new Headers(options?.headers).get('X-CSRF-Token')).toBe('restored-token');
    expect(options?.credentials).toBe('same-origin');
    await expect(api('/products', { method: 'POST', body: {} })).rejects.toMatchObject({ status: 403 });
  });
  it('does not turn a backend outage into an empty authenticated workspace', async () => {
    fetchMock.mockRejectedValue(new TypeError('Connection refused'));
    setup();
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Check that the backend is running'));
    expect(screen.queryByText(session.email)).not.toBeInTheDocument();
  });
});