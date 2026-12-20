import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { csrfOk, DISPATCHER, mockApi, signedInAs, VIEWER } from '../test/fakeApi';
import { page, SHIPMENT, ZONES } from '../test/deliveryFixtures';
import { renderApp } from '../test/render';

const zonesOk = () => ({ status: 200, body: ZONES });

describe('ShipmentsPage', () => {
  it('lists shipments for a viewer without write actions', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(VIEWER),
      'GET /api/zones/': zonesOk,
      'GET /api/shipments/?page=1': () => ({ status: 200, body: page([SHIPMENT]) }),
    });
    renderApp('/shipments');

    const table = await screen.findByRole('table', { name: 'Shipments' });
    expect(within(table).getByText('RW-ABCD2345')).toBeVisible();
    expect(within(table).getByText('Gulshan to Dhanmondi')).toBeVisible();
    expect(within(table).getByText('Assigned')).toBeVisible();
    expect(within(table).getByLabelText('Delay risk medium, 58 out of 100')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'New shipment' })).not.toBeInTheDocument();
  });

  it('filters by status through the API', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/zones/': zonesOk,
      'GET /api/shipments/?page=1': () => ({ status: 200, body: page([SHIPMENT]) }),
      'GET /api/shipments/?page=1&status=failed': () => ({ status: 200, body: page([]) }),
    });
    renderApp('/shipments');
    const user = userEvent.setup();

    await screen.findByRole('table', { name: 'Shipments' });
    await user.click(screen.getByRole('combobox', { name: 'Status' }));
    await user.click(await screen.findByRole('option', { name: 'Failed' }));

    expect(await screen.findByText('No shipments match these filters')).toBeVisible();
    expect(
      fetchMock.mock.calls.some(([url]) => url === '/api/shipments/?page=1&status=failed'),
    ).toBe(true);
  });

  it('validates the new shipment form before sending it', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/zones/': zonesOk,
      'GET /api/shipments/?page=1': () => ({ status: 200, body: page([]) }),
    });
    renderApp('/shipments');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'New shipment' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('button', { name: 'Create shipment' }));

    expect(within(dialog).getByText("Enter the recipient's name.")).toBeVisible();
    expect(within(dialog).getByText('Choose a pickup zone.')).toBeVisible();
    expect(
      fetchMock.mock.calls.some(
        ([url, init]) => url === '/api/shipments/' && init?.method === 'POST',
      ),
    ).toBe(false);
  });
});
