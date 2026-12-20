/**
 * Thin fetch wrapper for the RouteWise API.
 *
 * The access token lives only in this module's memory, never in localStorage, so a
 * script injected into the page cannot read a token that outlives the tab. When a
 * request comes back 401 the client refreshes once (using the httpOnly cookie the
 * browser sends automatically) and retries.
 */

import type { User } from '../auth/types';

export const API_BASE = '/api';

export type FieldErrors = Record<string, string[]>;

export class ApiError extends Error {
  readonly status: number;
  readonly fieldErrors: FieldErrors;

  constructor(status: number, message: string, fieldErrors: FieldErrors = {}) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

export interface Session {
  access: string;
  user: User;
}

let accessToken: string | null = null;
let csrfToken: string | null = null;
let refreshInFlight: Promise<Session | null> | null = null;
let onSessionExpired: (() => void) | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function setSessionExpiredHandler(handler: (() => void) | null): void {
  onSessionExpired = handler;
}

/** Fetch (once) the CSRF token required by the cookie-based auth endpoints. */
export async function getCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  const response = await fetch(`${API_BASE}/auth/csrf/`, { credentials: 'same-origin' });
  if (!response.ok) throw new ApiError(response.status, 'Could not reach the server.');
  const body = (await response.json()) as { csrfToken: string };
  csrfToken = body.csrfToken;
  return csrfToken;
}

/**
 * Exchange the refresh cookie for a new access token.
 *
 * Concurrent callers share one request. The server rotates the refresh token on every
 * use, so two parallel refreshes would race and the loser would be signed out.
 */
export function refreshSession(): Promise<Session | null> {
  refreshInFlight ??= (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh/`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'X-CSRFToken': await getCsrfToken() },
      });
      if (!response.ok) {
        if (response.status === 403) csrfToken = null;
        accessToken = null;
        return null;
      }
      const session = (await response.json()) as Session;
      accessToken = session.access;
      return session;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  body?: unknown;
  /** Send the CSRF header; needed only for the cookie-based auth endpoints. */
  csrf?: boolean;
  signal?: AbortSignal;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let response = await send(path, options);

  // A 403 on a CSRF-protected call usually means the cached token went stale (for
  // example, the cookie was cleared). Fetch a fresh one and try once more.
  if (response.status === 403 && options.csrf) {
    csrfToken = null;
    response = await send(path, options);
  }

  if (response.status === 401 && accessToken !== null && !path.startsWith('/auth/')) {
    const session = await refreshSession();
    if (session) {
      return parse<T>(await send(path, options));
    }
    onSessionExpired?.();
  }
  return parse<T>(response);
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  if (options.csrf) headers['X-CSRFToken'] = await getCsrfToken();

  return fetch(`${API_BASE}${path}`, {
    method: options.method ?? 'GET',
    headers,
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    credentials: 'same-origin',
    signal: options.signal,
  });
}

async function parse<T>(response: Response): Promise<T> {
  if (response.status === 204) return undefined as T;

  const body: unknown = await response.json().catch(() => null);
  if (response.ok) return body as T;

  throw toApiError(response.status, body);
}

function toApiError(status: number, body: unknown): ApiError {
  if (status === 429) {
    return new ApiError(status, 'Too many attempts. Please wait a minute and try again.');
  }
  if (body && typeof body === 'object') {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === 'string') return new ApiError(status, record.detail);

    const fieldErrors: FieldErrors = {};
    for (const [field, value] of Object.entries(record)) {
      if (Array.isArray(value)) fieldErrors[field] = value.map(String);
      else if (typeof value === 'string') fieldErrors[field] = [value];
    }
    const general = fieldErrors.non_field_errors ?? fieldErrors.detail;
    return new ApiError(
      status,
      general?.[0] ?? 'Please correct the highlighted fields.',
      fieldErrors,
    );
  }
  return new ApiError(
    status,
    status >= 500 ? 'The server had a problem. Please try again.' : 'Request failed.',
  );
}

/** Test hook: reset module state between tests. */
export function resetClientState(): void {
  accessToken = null;
  csrfToken = null;
  refreshInFlight = null;
  onSessionExpired = null;
}
