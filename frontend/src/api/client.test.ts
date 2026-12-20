import { describe, expect, it, vi } from 'vitest';

import { ADMIN, csrfOk, mockApi, signedInAs } from '../test/fakeApi';
import {
  ApiError,
  apiRequest,
  refreshSession,
  setAccessToken,
  setSessionExpiredHandler,
} from './client';

describe('refreshSession', () => {
  it('shares one network call between concurrent callers', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
    });

    const [first, second] = await Promise.all([refreshSession(), refreshSession()]);

    expect(first?.user.email).toBe(ADMIN.email);
    expect(second).toBe(first);
    const refreshCalls = fetchMock.mock.calls.filter(([url]) => url === '/api/auth/refresh/');
    expect(refreshCalls).toHaveLength(1);
  });

  it('sends the CSRF token header', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
    });
    await refreshSession();
    const init = fetchMock.mock.calls.find(([url]) => url === '/api/auth/refresh/')?.[1];
    expect(init?.headers).toMatchObject({ 'X-CSRFToken': 'csrf-token' });
  });
});

describe('apiRequest', () => {
  it('refreshes once on 401 and retries with the new token', async () => {
    setAccessToken('expired-token');
    let userCalls = 0;
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
      'GET /api/users/': () => {
        userCalls += 1;
        return userCalls === 1
          ? { status: 401, body: { detail: 'expired' } }
          : { status: 200, body: [] };
      },
    });

    await expect(apiRequest('/users/')).resolves.toEqual([]);

    const retry = fetchMock.mock.calls.filter(([url]) => url === '/api/users/')[1]?.[1];
    expect(retry?.headers).toMatchObject({ Authorization: 'Bearer access-token' });
  });

  it('reports an expired session when the refresh also fails', async () => {
    setAccessToken('expired-token');
    const expired = vi.fn();
    setSessionExpiredHandler(expired);
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': () => ({ status: 401, body: { detail: 'no' } }),
      'GET /api/users/': () => ({ status: 401, body: { detail: 'expired' } }),
    });

    await expect(apiRequest('/users/')).rejects.toBeInstanceOf(ApiError);
    expect(expired).toHaveBeenCalledOnce();
  });

  it('exposes field errors from validation responses', async () => {
    mockApi({
      'POST /api/users/': () => ({ status: 400, body: { email: ['Already taken.'] } }),
    });

    const error = await apiRequest('/users/', { method: 'POST', body: {} }).catch(
      (e: unknown) => e,
    );

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).fieldErrors.email).toEqual(['Already taken.']);
  });

  it('turns rate limiting into a readable message', async () => {
    mockApi({
      'GET /api/users/': () => ({ status: 429, body: { detail: 'Request was throttled.' } }),
    });
    await expect(apiRequest('/users/')).rejects.toThrow('Too many attempts');
  });
});
