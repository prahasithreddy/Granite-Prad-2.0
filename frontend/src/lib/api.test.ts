import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api, ApiError, setCsrfToken, subscribeUnauthorized } from './api';

const fetchMock = vi.fn<typeof fetch>();
function json(body: unknown, status = 200) { return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } }); }
beforeEach(() => { vi.stubGlobal('fetch', fetchMock); fetchMock.mockReset(); setCsrfToken(null); });
afterEach(() => setCsrfToken(null));

describe('API contract and session security', () => {
  it('uses the versioned same-origin API and cookie credentials without cached responses', async () => {
    fetchMock.mockResolvedValue(json({ buyers: 0 }));
    await expect(api('/dashboard')).resolves.toEqual({ buyers: 0 });
    expect(fetchMock).toHaveBeenCalledWith('/api/v1/dashboard', expect.objectContaining({ credentials: 'same-origin', cache: 'no-store', method: 'GET' }));
    const options = fetchMock.mock.calls[0]?.[1];
    expect(new Headers(options?.headers).has('X-CSRF-Token')).toBe(false);
  });
  it('sends JSON and the loaded CSRF token for protected mutations', async () => {
    setCsrfToken('memory-token');
    fetchMock.mockResolvedValue(json({ id: 'product' }));
    await api('/products/product', { method: 'PATCH', body: { name: 'Approved name' } });
    const options = fetchMock.mock.calls[0]?.[1];
    expect(new Headers(options?.headers).get('X-CSRF-Token')).toBe('memory-token');
    expect(new Headers(options?.headers).get('Content-Type')).toBe('application/json');
    expect(options?.body).toBe('{"name":"Approved name"}');
  });
  it('fails closed on mutation without CSRF and makes no network request', async () => {
    await expect(api('/auth/logout', { method: 'POST' })).rejects.toMatchObject({ status: 403 });
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it('allows login without CSRF, even when an old token exists', async () => {
    setCsrfToken('old-token');
    fetchMock.mockResolvedValue(json({ id: 'session' }));
    await api('/auth/login', { method: 'POST', body: { email: 'test@example.test', password: 'test-only' } });
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).has('X-CSRF-Token')).toBe(false);
  });
  it('handles a successful empty logout response', async () => {
    setCsrfToken('token');
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
    await expect(api('/auth/logout', { method: 'POST' })).resolves.toBeUndefined();
    expect(new Headers(fetchMock.mock.calls[0]?.[1]?.headers).get('X-CSRF-Token')).toBe('token');
  });
  it('surfaces string details including optional AI disabled errors', async () => {
    setCsrfToken('token');
    fetchMock.mockResolvedValue(json({ detail: 'Groq is disabled' }, 503));
    await expect(api('/buyers/id/ai-summary', { method: 'POST' })).rejects.toMatchObject({ status: 503, message: 'Groq is disabled' });
  });
  it('formats Pydantic validation errors without stringifying objects', async () => {
    fetchMock.mockResolvedValue(json({ detail: [{ loc: ['body', 'email'], msg: 'Invalid email', type: 'value_error' }, { loc: ['body', 'source_url'], msg: 'Field required' }] }, 422));
    await expect(api('/auth/login', { method: 'POST' })).rejects.toThrow('email: Invalid email; source_url: Field required');
  });
  it('clears CSRF and notifies the auth provider on a protected 401', async () => {
    const handler = vi.fn();
    const unsubscribe = subscribeUnauthorized(handler);
    setCsrfToken('expired-token');
    fetchMock.mockResolvedValue(json({ detail: 'Session expired' }, 401));
    await expect(api('/buyers')).rejects.toMatchObject({ status: 401 });
    expect(handler).toHaveBeenCalledOnce();
    await expect(api('/products', { method: 'POST' })).rejects.toMatchObject({ status: 403 });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    unsubscribe();
  });
  it('does not treat a login 401 as an existing session expiring', async () => {
    const handler = vi.fn();
    const unsubscribe = subscribeUnauthorized(handler);
    fetchMock.mockResolvedValue(json({ detail: 'Invalid credentials' }, 401));
    await expect(api('/auth/login', { method: 'POST' })).rejects.toThrow('Invalid credentials');
    expect(handler).not.toHaveBeenCalled();
    unsubscribe();
  });
  it('does not expose raw HTML errors from the proxy', async () => {
    fetchMock.mockResolvedValue(new Response('<html>private proxy internals</html>', { status: 502 }));
    await expect(api('/buyers')).rejects.toThrow('Request failed (502)');
  });
  it('rejects malformed successful JSON', async () => {
    fetchMock.mockResolvedValue(new Response('<html>SPA fallback</html>', { status: 200 }));
    await expect(api('/buyers')).rejects.toThrow('invalid JSON');
  });
  it('reports network errors actionably', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'));
    await expect(api('/buyers')).rejects.toThrow('Check that the backend is running');
  });
  it('preserves request cancellation instead of presenting a connection error', async () => {
    fetchMock.mockRejectedValue(new DOMException('Aborted', 'AbortError'));
    await expect(api('/buyers')).rejects.toMatchObject({ name: 'AbortError' });
  });
  it('rejects external URLs before attaching cookies or CSRF', async () => {
    await expect(api('https://outside.example/path')).rejects.toBeInstanceOf(ApiError);
    await expect(api('//outside.example/path')).rejects.toBeInstanceOf(ApiError);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});