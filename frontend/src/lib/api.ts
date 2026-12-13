export const API_BASE = '/api/v1';

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message);
    this.name = 'ApiError';
  }
}

// Memory only. The session cookie is issued and secured by the backend.
let csrfToken: string | null = null;
let onUnauthorized: (() => void) | undefined;
export function setCsrfToken(token: string | null) { csrfToken = token; }
export function subscribeUnauthorized(callback: () => void) {
  onUnauthorized = callback;
  return () => { if (onUnauthorized === callback) onUnauthorized = undefined; };
}

function errorDetail(body: unknown, fallback: string): string {
  if (!body || typeof body !== 'object' || !('detail' in body)) return fallback;
  const detail: unknown = body.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    return detail.map((item: unknown) => {
      if (!item || typeof item !== 'object' || !('msg' in item)) return 'Invalid input';
      const loc = 'loc' in item && Array.isArray(item.loc)
        ? item.loc.filter((part: unknown) => part !== 'body').join('.') : '';
      return `${loc ? `${loc}: ` : ''}${String(item.msg)}`;
    }).join('; ') || fallback;
  }
  return fallback;
}

interface ApiOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  signal?: AbortSignal;
}

export async function api<T>(path: string, options: ApiOptions = {}): Promise<T> {
  if (!path.startsWith('/') || path.startsWith('//')) throw new ApiError('Invalid API path.', 0);
  const method = options.method ?? 'GET';
  const isLogin = path === '/auth/login' && method === 'POST';
  const headers = new Headers({ Accept: 'application/json' });
  if (options.body !== undefined) headers.set('Content-Type', 'application/json');
  if (method !== 'GET' && !isLogin) {
    if (!csrfToken) throw new ApiError('Your session is not ready. Sign in again before making changes.', 403);
    headers.set('X-CSRF-Token', csrfToken);
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method, headers, credentials: 'same-origin', cache: 'no-store',
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal ? AbortSignal.any([options.signal, AbortSignal.timeout(60_000)]) : AbortSignal.timeout(60_000),
    });
  } catch (error) {
    // DOMException can come from a different realm (including jsdom).
    if (error && typeof error === 'object' && 'name' in error && error.name === 'AbortError') throw error;
    throw new ApiError('Cannot reach the workspace API, or the request timed out. Check that the backend is running and try again.', 0);
  }
  if (response.status === 401 && !isLogin) {
    setCsrfToken(null);
    onUnauthorized?.();
  }
  const text = await response.text();
  let body: unknown;
  try { body = text ? JSON.parse(text) : undefined; }
  catch {
    if (response.ok) throw new ApiError('The API returned an invalid JSON response.', response.status);
  }
  if (!response.ok) throw new ApiError(errorDetail(body, `Request failed (${response.status}). Please try again.`), response.status);
  return body as T;
}