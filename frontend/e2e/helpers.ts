import { expect, type APIRequestContext, type Page } from '@playwright/test';

export type Role = 'admin' | 'dispatcher' | 'viewer';

export function emailFor(role: Role): string {
  return `${role}@${process.env.E2E_ORG_SLUG}.example.com`;
}

export async function signIn(page: Page, role: Role): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('Email').fill(emailFor(role));
  await page.getByLabel('Password').fill(process.env.E2E_PASSWORD ?? '');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
}

/** Create a shipment through the UI and return its tracking code. */
export async function createShipment(page: Page, recipient: string): Promise<string> {
  await page.goto('/shipments');
  await page.getByRole('button', { name: 'New shipment' }).click();
  const dialog = page.getByRole('dialog', { name: 'New shipment' });
  await dialog.getByLabel('Recipient name').fill(recipient);
  await dialog.getByLabel('Recipient phone').fill('01712345678');
  await dialog.getByLabel('Delivery address').fill('House 7, Road 3, Dhanmondi');
  await chooseOption(page, dialog.getByRole('combobox', { name: /pickup zone/i }), 'Tejgaon');
  await chooseOption(page, dialog.getByRole('combobox', { name: /drop-off zone/i }), 'Dhanmondi');
  await dialog.getByRole('button', { name: 'Create shipment' }).click();

  const heading = page.getByRole('heading', { level: 1 });
  await expect(heading).toHaveText(/^RW-/);
  return (await heading.textContent()) ?? '';
}

export async function chooseOption(
  page: Page,
  combobox: ReturnType<Page['getByRole']>,
  option: string,
): Promise<void> {
  await combobox.click();
  await page.getByRole('option', { name: option, exact: true }).click();
}

/** Sign in through the API, as the SPA does, and return an access token. */
export async function accessToken(request: APIRequestContext, role: Role): Promise<string> {
  const csrf = await (await request.get('/api/auth/csrf/')).json();
  const response = await request.post('/api/auth/login/', {
    headers: { 'X-CSRFToken': csrf.csrfToken },
    data: { email: emailFor(role), password: process.env.E2E_PASSWORD },
  });
  expect(response.ok()).toBe(true);
  return (await response.json()).access;
}
