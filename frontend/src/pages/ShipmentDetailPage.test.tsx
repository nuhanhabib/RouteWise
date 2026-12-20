import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { csrfOk, DISPATCHER, mockApi, signedInAs, VIEWER } from '../test/fakeApi';
import { SHIPMENT } from '../test/deliveryFixtures';
import { renderApp } from '../test/render';

describe('ShipmentDetailPage', () => {
  it('lets a dispatcher start delivery and reflects the new status', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/shipments/42/': () => ({ status: 200, body: SHIPMENT }),
      'POST /api/shipments/42/start/': () => ({
        status: 200,
        body: { ...SHIPMENT, status: 'out_for_delivery', status_label: 'Out for delivery' },
      }),
    });
    renderApp('/shipments/42');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Start delivery' }));

    expect(await screen.findByText('Out for delivery')).toBeVisible();
    expect(screen.getByRole('button', { name: 'Record attempt' })).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Cancel shipment' })).not.toBeInTheDocument();
  });

  it('shows no actions to a viewer', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(VIEWER),
      'GET /api/shipments/42/': () => ({ status: 200, body: SHIPMENT }),
    });
    renderApp('/shipments/42');

    expect(await screen.findByText('Nusrat Jahan')).toBeVisible();
    expect(screen.queryByRole('button', { name: /start delivery|assign|cancel/i })).toBeNull();
    expect(screen.getByRole('region', { name: 'Delay risk' })).toBeVisible();
  });

  it('requires a reason for a failed attempt', async () => {
    const fetchMock = mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/shipments/42/': () => ({
        status: 200,
        body: { ...SHIPMENT, status: 'out_for_delivery' },
      }),
    });
    renderApp('/shipments/42');
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Record attempt' }));
    const dialog = await screen.findByRole('dialog');
    await user.click(within(dialog).getByRole('radio', { name: 'Failed' }));
    await user.click(within(dialog).getByRole('button', { name: 'Save attempt' }));

    expect(within(dialog).getByText('Choose why the delivery failed.')).toBeVisible();
    expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/attempts/'))).toBe(false);
  });

  it('shows a not-found page for a shipment outside the organization', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(DISPATCHER),
      'GET /api/shipments/999/': () => ({ status: 404, body: { detail: 'Not found.' } }),
    });
    renderApp('/shipments/999');
    expect(await screen.findByText('Page not found')).toBeVisible();
  });
});

describe('ShipmentDetailPage risk card', () => {
  it('is hidden once the shipment is delivered', async () => {
    mockApi({
      'GET /api/auth/csrf/': csrfOk,
      'POST /api/auth/refresh/': signedInAs(VIEWER),
      'GET /api/shipments/42/': () => ({
        status: 200,
        body: { ...SHIPMENT, status: 'delivered', risk: null },
      }),
    });
    renderApp('/shipments/42');
    expect(await screen.findByText('Nusrat Jahan')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Delay risk' })).toBeNull();
  });
});
