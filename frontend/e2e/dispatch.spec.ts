import { expect, test } from '@playwright/test';

import { createShipment, signIn } from './helpers';

test('a dispatcher takes a shipment from creation to delivery', async ({ page }) => {
  await signIn(page, 'dispatcher');
  await createShipment(page, 'Playwright Recipient');

  await expect(page.getByText('Pending', { exact: true })).toBeVisible();
  const risk = page.getByRole('region', { name: 'Delay risk' });
  await expect(risk).toBeVisible();
  await expect(risk.getByText('Zone congestion')).toBeVisible();

  await page.getByRole('button', { name: 'Assign rider' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByText('Recommended', { exact: true })).toBeVisible();
  await dialog.getByRole('button', { name: 'Assign recommended rider' }).click();
  await expect(page.getByText('Assigned', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Start delivery' }).click();
  await expect(page.getByText('Out for delivery', { exact: true })).toBeVisible();

  await page.getByRole('button', { name: 'Record attempt' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Save attempt' }).click();

  await expect(page.getByText('Delivered', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('list', { name: 'Delivery attempts' })).toContainText('Delivered');
  // Finished shipments have no remaining risk to score.
  await expect(risk).toBeHidden();
});
