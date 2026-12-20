import { readFile } from 'node:fs/promises';

import { expect, test } from '@playwright/test';

import { accessToken, signIn } from './helpers';

test('a viewer can read everything but change nothing', async ({ page, request }) => {
  await signIn(page, 'viewer');

  await page.goto('/shipments');
  await expect(page.getByRole('table', { name: 'Shipments' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'New shipment' })).toHaveCount(0);

  await page.getByRole('table', { name: 'Shipments' }).getByRole('link').first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/^RW-/);
  await expect(
    page.getByRole('button', { name: /assign|start delivery|cancel shipment|record attempt/i }),
  ).toHaveCount(0);

  await page.goto('/team');
  await expect(page.getByText('You do not have access to this page')).toBeVisible();

  // The server refuses too, not just the UI.
  const token = await accessToken(request, 'viewer');
  const create = await request.post('/api/shipments/', {
    headers: { Authorization: `Bearer ${token}` },
    data: {},
  });
  expect(create.status()).toBe(403);
});

test('a viewer sees analytics from the synthetic history and exports CSV', async ({ page }) => {
  await signIn(page, 'viewer');
  await page.goto('/analytics');

  await expect(page.getByRole('region', { name: 'On-time rate by day' })).toBeVisible();
  await expect(
    page.getByRole('table', { name: 'Late rate by zone and promised hour' }),
  ).toBeVisible();
  await expect(page.getByRole('region', { name: 'Top delay reasons' })).toContainText(
    /Traffic congestion|Recipient unavailable/,
  );

  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^routewise-shipments-.*\.csv$/);
  const csv = await readFile((await download.path()) ?? '', 'utf8');
  expect(csv.split('\n')[0]).toContain('tracking_code,status,pickup_zone');
  expect(csv.split('\n').length).toBeGreaterThan(10);
});
