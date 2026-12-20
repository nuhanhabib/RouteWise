import { apiRequest, setAccessToken, type Session } from './client';

export async function login(email: string, password: string): Promise<Session> {
  const session = await apiRequest<Session>('/auth/login/', {
    method: 'POST',
    body: { email, password },
    csrf: true,
  });
  setAccessToken(session.access);
  return session;
}

export async function logout(): Promise<void> {
  try {
    await apiRequest<undefined>('/auth/logout/', { method: 'POST', csrf: true });
  } finally {
    setAccessToken(null);
  }
}
