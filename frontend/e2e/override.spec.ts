import { expect, test } from '@playwright/test';

import { chooseOption, createShipment, signIn } from './helpers';

test('overriding the recommended rider needs a reason and is audited', async ({
  page,
  browser,
}) => {
  await signIn(page, 'dispatcher');
  const trackingCode = await createShipment(page, 'Override Recipient');

  await page.getByRole('button', { name: 'Assign rider' }).click();
  const dialog = page.getByRole('dialog');
  const second = dialog.getByRole('radio').nth(1);
  const secondName = (await dialog.locator('[id^="rider-option-"]').nth(1).textContent())?.replace(
    /^\d+\.\s*/,
    '',
  );
  await second.check();

  await dialog.getByRole('button', { name: 'Assign with override' }).click();
  await expect(dialog.getByText('Choose a reason.')).toBeVisible();

  await chooseOption(
    page,
    dialog.getByRole('combobox', { name: /reason for override/i }),
    'Balancing workload',
  );
  await dialog.getByRole('button', { name: 'Assign with override' }).click();
  await expect(page.getByText('Assigned', { exact: true })).toBeVisible();

  const admin = await (await browser.newContext()).newPage();
  await signIn(admin, 'admin');
  await admin.goto('/audit-log');
  const entry = admin
    .getByRole('row')
    .filter({ hasText: 'Recommendation overridden' })
    .filter({ hasText: trackingCode });
  await expect(entry).toContainText(`chose ${secondName}`);
  await expect(entry).toContainText('reason: Balancing workload');
});
