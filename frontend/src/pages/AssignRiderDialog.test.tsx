import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { csrfOk, DISPATCHER, mockApi, signedInAs } from '../test/fakeApi';
import { RECOMMENDATIONS, SHIPMENT } from '../test/deliveryFixtures';
import { renderApp } from '../test/render';

const PENDING = { ...SHIPMENT, status: 'pending' as const, rider: null };

function setup(assignStatus = 200) {
  const fetchMock = mockApi({
    'GET /api/auth/csrf/': csrfOk,
    'POST /api/auth/refresh/': signedInAs(DISPATCHER),
    'GET /api/shipments/42/': () => ({ status: 200, body: PENDING }),
    'GET /api/shipments/42/recommendations/': () => ({ status: 200, body: RECOMMENDATIONS }),
    'POST /api/shipments/42/assign/': () => ({
      status: assignStatus,
      body:
        assignStatus === 200
          ? SHIPMENT
          : { rider: ['Rubel Hossain is at capacity (15 active shipments).'] },
    }),
  });
  renderApp('/shipments/42');
  return { fetchMock, user: userEvent.setup() };
}

async function openDialog(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('button', { name: 'Assign rider' }));
  const dialog = await screen.findByRole('dialog');
  await within(dialog).findByRole('radiogroup', { name: 'Ranked riders' });
  return dialog;
}

function assignBody(fetchMock: ReturnType<typeof mockApi>) {
  const call = fetchMock.mock.calls.find(([url]) => url === '/api/shipments/42/assign/');
  return call ? JSON.parse(String(call[1]?.body)) : undefined;
}

describe('AssignRiderDialog', () => {
  it('pre-selects the top recommendation and explains every rider', async () => {
    const { user } = setup();
    const dialog = await openDialog(user);

    expect(within(dialog).getByRole('radio', { name: '1. Shafiq Islam' })).toBeChecked();
    expect(within(dialog).getByText('Recommended')).toBeVisible();
    expect(
      within(dialog).getByText('Based in Mirpur, about 8.5 km from pickup in Gulshan.'),
    ).toBeVisible();
    expect(within(dialog).getByText('1 rider is at capacity and not listed.')).toBeVisible();
    expect(within(dialog).queryByLabelText(/reason for override/i)).toBeNull();
  });

  it('assigns the recommended rider without asking for a reason', async () => {
    const { user, fetchMock } = setup();
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole('button', { name: 'Assign recommended rider' }));

    expect(await screen.findByRole('button', { name: 'Start delivery' })).toBeVisible();
    expect(assignBody(fetchMock)).toEqual({ rider: 7 });
  });

  it('requires a reason before overriding, then sends it', async () => {
    const { user, fetchMock } = setup();
    const dialog = await openDialog(user);

    await user.click(within(dialog).getByRole('radio', { name: '2. Rubel Hossain' }));
    await user.click(within(dialog).getByRole('button', { name: 'Assign with override' }));
    expect(within(dialog).getByText('Choose a reason.')).toBeVisible();
    expect(assignBody(fetchMock)).toBeUndefined();

    await user.click(within(dialog).getByRole('combobox', { name: /reason for override/i }));
    await user.click(
      await screen.findByRole('option', { name: 'Rider knows the area or customer' }),
    );
    await user.type(within(dialog).getByLabelText(/note/i), 'Regular customer');
    await user.click(within(dialog).getByRole('button', { name: 'Assign with override' }));

    await screen.findByRole('button', { name: 'Start delivery' });
    expect(assignBody(fetchMock)).toEqual({
      rider: 9,
      override_reason: 'knows_area',
      override_note: 'Regular customer',
    });
  });

  it('shows the server reason when the assignment is refused', async () => {
    const { user } = setup(400);
    const dialog = await openDialog(user);
    await user.click(within(dialog).getByRole('button', { name: 'Assign recommended rider' }));
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('at capacity');
  });
});
