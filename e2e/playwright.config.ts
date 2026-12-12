import { defineConfig, devices } from '@playwright/test';
import { STORAGE_STATE } from './global-setup';

export default defineConfig({
  testDir: './tests',
  globalSetup: require.resolve('./global-setup'),
  timeout: 30_000,
  // Tests share one live database and change review state, so run them one at a time.
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: process.env.E2E_BASE_URL || 'http://127.0.0.1:5001',
    trace: 'on-first-retry',
    storageState: STORAGE_STATE,
  },
  projects: [
    // E2E_CHANNEL=chrome (or msedge) runs on an installed browser instead of a downloaded one.
    { name: 'chromium', use: { ...devices['Desktop Chrome'], ...(process.env.E2E_CHANNEL ? { channel: process.env.E2E_CHANNEL } : {}) } },
  ],
});
