import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { ANALYTICS } from '../test/analyticsFixtures';
import { csrfOk, signedInAs, VIEWER } from '../test/fakeApi';
import { renderApp } from '../test/render';

const summaryUrl = /^\/api\/analytics\/summary\/\?from=\d{4}-\d{2}-\d{2}&to=\d{4}-\d{2}-\d{2}$/;

function setup(summary = ANALYTICS) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const json = (status: number, body: unknown) =>
      new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      });
    if (url === '/api/auth/csrf/') return json(200, csrfOk(init).body);
    if (url === '/api/auth/refresh/') return json(200, signedInAs(VIEWER)(init).body);
    if (summaryUrl.test(url)) return json(200, summary);
    if (url.startsWith('/api/analytics/export/')) {
      return new Response('tracking_code\nRW-1\n', {
        status: 200,
        headers: { 'Content-Type': 'text/csv' },
      });
    }
    throw new Error(`Unexpected request: ${url}`);
  });
  vi.stubGlobal('fetch', fetchMock);
  renderApp('/analytics');
  return fetchMock;
}

describe('AnalyticsPage', () => {
  it('shows headline figures to a viewer', async () => {
    setup();
    expect(await screen.findByText('75.0%')).toBeVisible();
    expect(screen.getByText('90 of 120 delivered')).toBeVisible();
    expect(screen.getByText('48 min')).toBeVisible();
    expect(screen.getByText('20 of 100 assignments')).toBeVisible();
    for (const title of [
      'On-time rate by day',
      'Late deliveries by zone',
      'Late rate by zone and hour',
      'Top delay reasons',
      'Recommendations versus overrides',
    ]) {
      expect(screen.getByRole('region', { name: title })).toBeInTheDocument();
    }
  });

  it('asks for a new period when the range changes', async () => {
    const fetchMock = setup();
    const user = userEvent.setup();
    await screen.findByText('75.0%');

    await user.click(screen.getByRole('combobox', { name: 'Period' }));
    await user.click(await screen.findByRole('option', { name: 'Last 7 days' }));

    await waitFor(() => {
      const urls = fetchMock.mock.calls
        .map(([url]) => String(url))
        .filter((u) => summaryUrl.test(u));
      expect(new Set(urls).size).toBe(2);
    });
  });

  it('shows an empty state when nothing happened in the period', async () => {
    setup({ ...ANALYTICS, totals: { ...ANALYTICS.totals, delivered: 0, failed_attempts: 0 } });
    expect(await screen.findByText('No deliveries in this period')).toBeVisible();
  });

  it('downloads the CSV with the access token', async () => {
    const createObjectURL = vi.fn(() => 'blob:export');
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() }));
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    const fetchMock = setup();
    const user = userEvent.setup();

    await user.click(await screen.findByRole('button', { name: 'Export CSV' }));

    await waitFor(() => expect(click).toHaveBeenCalledOnce());
    const exportCall = fetchMock.mock.calls.find(([url]) =>
      String(url).startsWith('/api/analytics/export/'),
    );
    expect(exportCall?.[1]?.headers).toMatchObject({
      Accept: 'text/csv',
      Authorization: 'Bearer access-token',
    });
    expect(createObjectURL).toHaveBeenCalledOnce();
  });

  it('appears in the navigation for every role', async () => {
    setup();
    const nav = await screen.findByRole('navigation', { name: 'Main' });
    expect(within(nav).getByRole('link', { name: 'Analytics' })).toBeVisible();
  });
});
