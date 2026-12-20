import { vi } from 'vitest';

import type { User } from '../auth/types';

export const ADMIN: User = {
  id: 1,
  email: 'admin@gulshan.example.com',
  full_name: 'Ayesha Rahman',
  role: 'admin',
  is_active: true,
  organization: { id: 10, name: 'Gulshan Express', slug: 'gulshan-express' },
  date_joined: '2026-12-01T09:00:00Z',
  last_login: null,
};

export const VIEWER: User = {
  ...ADMIN,
  id: 2,
  email: 'viewer@gulshan.example.com',
  full_name: 'Karim Hossain',
  role: 'viewer',
};

type Handler = (init: RequestInit | undefined) => { status: number; body?: unknown };

/** Install a fetch mock that routes by "METHOD /path". Unmatched calls fail the test. */
export function mockApi(handlers: Record<string, Handler>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input.toString();
    const key = `${init?.method ?? 'GET'} ${url}`;
    const handler = handlers[key];
    if (!handler) throw new Error(`Unexpected request: ${key}`);
    const { status, body } = handler(init);
    return new Response(body === undefined ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    });
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

export const csrfOk: Handler = () => ({ status: 200, body: { csrfToken: 'csrf-token' } });
export const signedOut: Handler = () => ({ status: 401, body: { detail: 'Not signed in.' } });
export const signedInAs =
  (user: User): Handler =>
  () => ({ status: 200, body: { access: 'access-token', user } });

export const DISPATCHER: User = {
  ...ADMIN,
  id: 3,
  email: 'dispatcher@gulshan.example.com',
  full_name: 'Sadia Islam',
  role: 'dispatcher',
};
