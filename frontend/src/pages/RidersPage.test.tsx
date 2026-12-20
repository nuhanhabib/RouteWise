import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { csrfOk, DISPATCHER, mockApi, signedInAs, VIEWER } from '../test/fakeApi';
import { page, RIDER, ZONES } from '../test/deliveryFixtures';
import { renderApp } from '../test/render';

describe('RidersPage', () => {
  it('shows each rider with their current load', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(VIEWER),
      'GET /api/riders/?page=1&active=true': () => ({ status: 200, body: page([RIDER]) }),
    });
    renderApp('/riders');

    const table = await screen.findByRole('table', { name: 'Riders' });
    expect(within(table).getByText('Shafiq Islam')).toBeVisible();
    expect(within(table).getByText('4 of 10')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Add rider' })).not.toBeInTheDocument();
  });

  it('shows server-side errors when a dispatcher adds a duplicate rider', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/riders/?page=1&active=true': () => ({ status: 200, body: page([RIDER]) }),
      'GET /api/zones/': () => ({ status: 200, body: ZONES }),
      'POST /api/riders/': () => ({
        status: 400,
        body: { phone: ['Another rider already uses this number.'] },
      }),
    });
    renderApp('/riders');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Add rider' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByLabelText(/full name/i), 'Second Rider');
    await user.type(within(dialog).getByLabelText(/phone/i), RIDER.phone);
    await user.click(within(dialog).getByRole('combobox', { name: /home zone/i }));
    await user.click(await screen.findByRole('option', { name: 'Gulshan' }));
    await user.click(within(dialog).getByRole('button', { name: 'Add rider' }));

    expect(
      await within(dialog).findByText('Another rider already uses this number.'),
    ).toBeVisible();
  });
});
