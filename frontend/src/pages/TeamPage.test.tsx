import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { ADMIN, csrfOk, mockApi, signedInAs, VIEWER } from '../test/fakeApi';
import { renderApp } from '../test/render';
import { validateMember } from '../validation';

const page =
  (results = [ADMIN, VIEWER]) =>
  () => ({
    status: 200,
    body: { count: results.length, next: null, previous: null, results },
  });

describe('validateMember', () => {
  it('checks name, email and password length', () => {
    expect(
      validateMember({ full_name: ' ', email: 'x', role: 'viewer', password: 'short' }),
    ).toEqual({
      full_name: 'Enter a name.',
      email: 'Enter a valid email address.',
      password: 'Use at least 10 characters.',
    });
  });
});

describe('TeamPage', () => {
  it('lists members and prevents admins from deactivating themselves', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
      'GET /api/users/?page=1': page(),
    });
    renderApp('/team');

    const table = await screen.findByRole('table', { name: 'Team members' });
    expect(within(table).getAllByText(VIEWER.email).length).toBeGreaterThan(0);
    expect(
      within(table).getByRole('switch', { name: `${ADMIN.full_name} is active` }),
    ).toBeDisabled();
    expect(
      within(table).getByRole('switch', { name: `${VIEWER.full_name} is active` }),
    ).toBeEnabled();
  });

  it('shows an empty state', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
      'GET /api/users/?page=1': page([]),
    });
    renderApp('/team');
    expect(await screen.findByText('No members yet')).toBeVisible();
  });

  it('shows server-side field errors in the add member form', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(ADMIN),
      'GET /api/users/?page=1': page(),
      'POST /api/users/': () => ({
        status: 400,
        body: { email: ['A user with this email already exists.'] },
      }),
    });
    renderApp('/team');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Add member' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/full name/i), 'Rahim Uddin');
    await user.type(within(dialog).getByLabelText(/email/i), VIEWER.email);
    await user.type(within(dialog).getByLabelText(/temporary password/i), 'a-long-passphrase');
    await user.click(within(dialog).getByRole('button', { name: 'Add member' }));

    expect(await within(dialog).findByText('A user with this email already exists.')).toBeVisible();
  });
});
