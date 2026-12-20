import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end tests run the real Django API and the production build of the frontend.
 *
 * Each run seeds a fresh synthetic organization under a unique slug, so tests never
 * depend on leftovers from earlier runs and can share a database with development.
 */
const isCI = Boolean(process.env.CI);
process.env.E2E_ORG_SLUG ??= `e2e-${Date.now()}`;
process.env.E2E_PASSWORD ??= 'e2e-only-password-0001';

const backendEnv = {
  DJANGO_SETTINGS_MODULE: 'config.settings.dev',
  FRONTEND_ORIGIN: 'http://localhost:4173',
  // Tests sign in many times a minute; production limits are covered by unit tests.
  THROTTLE_LOGIN_IP: '1000/min',
  THROTTLE_LOGIN_EMAIL: '1000/min',
  THROTTLE_TOKEN_REFRESH: '1000/min',
  THROTTLE_WRITES: '1000/min',
};
const python = process.env.E2E_PYTHON ?? 'python';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  forbidOnly: isCI,
  retries: isCI ? 1 : 0,
  reporter: isCI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://localhost:4173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    launchOptions: process.env.E2E_CHROME_PATH
      ? { executablePath: process.env.E2E_CHROME_PATH }
      : {},
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command:
        `${python} manage.py migrate --noinput && ` +
        `${python} manage.py seed_demo --slug ${process.env.E2E_ORG_SLUG} --shipments 300 ` +
        `--days 14 --riders 8 --password-env E2E_PASSWORD && ` +
        `${python} manage.py runserver 127.0.0.1:8000 --noreload`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8000/api/health/',
      env: backendEnv,
      reuseExistingServer: false,
      timeout: 120_000,
    },
    {
      command: 'npm run build && npm run preview -- --strictPort',
      url: 'http://localhost:4173',
      env: { VITE_API_PROXY_TARGET: 'http://127.0.0.1:8000' },
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});
