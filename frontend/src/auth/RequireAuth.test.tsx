import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { ADMIN, csrfOk, mockApi, signedInAs, VIEWER } from '../test/fakeApi';
import { renderApp } from '../test/render';

describe('role-based navigation', () => {
  it('restores the session from the refresh cookie on load', async () => {
    mockApi({ 'GET /api/auth/csrf/': csrfOk, 'POST /api/auth/refresh/': signedInAs(ADMIN) });
    renderApp('/');
    expect(await screen.findByRole('heading', { name: 'Overview' })).toBeVisible();
  });

  it('shows admin-only links to admins', async () => {
    mockApi({ 'GET /api/auth/csrf/': csrfOk, 'POST /api/auth/refresh/': signedInAs(ADMIN) });
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.getAllByRole('link', { name: 'Team' }).length).toBeGreaterThan(0);
  });

  it('hides admin-only links from viewers', async () => {
    mockApi({ 'GET /api/auth/csrf/': csrfOk, 'POST /api/auth/refresh/': signedInAs(VIEWER) });
    renderApp('/');
    await screen.findByRole('heading', { name: 'Overview' });
    expect(screen.queryByRole('link', { name: 'Team' })).not.toBeInTheDocument();
  });

  it('blocks viewers who open an admin page directly', async () => {
    mockApi({ 'GET /api/auth/csrf/': csrfOk, 'POST /api/auth/refresh/': signedInAs(VIEWER) });
    renderApp('/team');
    expect(await screen.findByText('You do not have access to this page')).toBeVisible();
  });
});
