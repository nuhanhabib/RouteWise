import { expect, test } from '@playwright/test';

import { emailFor, signIn } from './helpers';

test('the session survives a reload and ends on sign-out', async ({ page }) => {
  await signIn(page, 'admin');

  // The access token lives only in memory; a reload restores it from the httpOnly cookie.
  await page.reload();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  const cookies = await page.context().cookies();
  const refresh = cookies.find((cookie) => cookie.name === 'rw_refresh');
  expect(refresh?.httpOnly).toBe(true);
  expect(refresh?.path).toBe('/api/auth/');
  expect(await page.evaluate(() => document.cookie)).not.toContain('rw_refresh');

  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to RouteWise' })).toBeVisible();

  await page.goto('/shipments');
  await expect(page).toHaveURL(/\/login$/);
});

test('a wrong password is rejected with a generic message', async ({ page }) => {
  await page.goto('/login');
  await page.getByLabel('Email').fill(emailFor('admin'));
  await page.getByLabel('Password').fill('not-the-password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('alert')).toHaveText('Invalid email or password.');
});
