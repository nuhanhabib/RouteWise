import { expect, test } from '@playwright/test';

import { signIn } from './helpers';

test('every screen works under the production Content-Security-Policy', async ({ page }) => {
  const violations: string[] = [];
  page.on('console', (message) => {
    if (message.text().includes('Content Security Policy')) violations.push(message.text());
  });

  const response = await page.goto('/login');
  const headers = response?.headers() ?? {};
  expect(headers['content-security-policy']).toContain("script-src 'self'");
  expect(headers['x-frame-options']).toBe('DENY');
  expect(headers['x-content-type-options']).toBe('nosniff');

  await signIn(page, 'dispatcher');
  await page.goto('/shipments');
  await expect(page.getByRole('table', { name: 'Shipments' })).toBeVisible();
  await page.getByRole('table', { name: 'Shipments' }).getByRole('link').first().click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/^RW-/);
  await page.goto('/riders');
  await expect(page.getByRole('table', { name: 'Riders' })).toBeVisible();
  await page.goto('/analytics');
  await expect(
    page.getByRole('table', { name: 'Late rate by zone and promised hour' }),
  ).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export CSV' }).click();
  await download;

  expect(violations).toEqual([]);
});

test('the built app serves no source maps or stray files', async ({ request }) => {
  for (const path of ['/.git/config', '/.env', '/index.html.bak', '/vite.config.ts']) {
    const response = await request.get(path);
    // Unknown paths fall back to the app shell, never to the file itself.
    expect(await response.text()).not.toMatch(/\[core\]|SECRET|defineConfig/);
  }
  const html = await (await request.get('/')).text();
  const script = html.match(/src="(\/assets\/index-[^"]+\.js)"/)?.[1];
  expect(script).toBeTruthy();
  const bundle = await (await request.get(script ?? '')).text();
  expect(bundle).not.toContain('sourceMappingURL');
  expect((await request.get(`${script}.map`)).headers()['content-type']).not.toContain('json');
});
