import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, csrfOk, mockApi, signedOut } from '../test/fakeApi';
import { renderApp } from '../test/render';
import { validateLogin } from '../validation';

describe('validateLogin', () => {
  it('requires a valid email and a password', () => {
    expect(validateLogin('', '')).toEqual({
      email: 'Enter your email address.',
      password: 'Enter your password.',
    });
    expect(validateLogin('not-an-email', 'x')).toEqual({ email: 'Enter a valid email address.' });
    expect(validateLogin('a@b.co', 'secret')).toEqual({});
  });
});

describe('LoginPage', () => {
  it('redirects anonymous visitors to the sign-in form', async () => {
    mockApi({ 'GET /api/auth/csrf/': csrfOk, 'POST /api/auth/refresh/': signedOut });
    const { router } = renderApp('/team');

    expect(await screen.findByRole('heading', { name: 'Sign in to RouteWise' })).toBeVisible();
    expect(router.state.location.pathname).toBe('/login');
  });

  it('shows validation messages without calling the server', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedOut,
    });
    renderApp('/login');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Sign in' }));

    expect(screen.getByText('Enter your email address.')).toBeVisible();
    expect(screen.getByText('Enter your password.')).toBeVisible();
    expect(fetchMock.mock.calls.some(([url]) => url === '/api/auth/login/')).toBe(false);
  });

  it('signs in and lands on the overview', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedOut,
      'POST /api/auth/login/': () => ({
        status: 200,
        body: { access: 'access-token', user: ADMIN },
      }),
    });
    const { router } = renderApp('/login');
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText(/email/i), ADMIN.email);
    await user.type(screen.getByLabelText(/password/i), 'correct-password');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeVisible();
    await waitFor(() => expect(router.state.location.pathname).toBe('/'));
    expect(screen.getByText(ADMIN.full_name)).toBeVisible();
  });

  it('shows the server message when credentials are wrong', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedOut,
      'POST /api/auth/login/': () => ({
        status: 401,
        body: { detail: 'Invalid email or password.' },
      }),
    });
    renderApp('/login');
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText(/email/i), 'someone@example.com');
    await user.type(screen.getByLabelText(/password/i), 'wrong');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.');
  });
});
