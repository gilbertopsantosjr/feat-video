import { defineConfig, devices } from '@playwright/test';

// NOTE: the primary entry point of this tool is the `record-steps` CLI
// (src/record-steps.ts), which launches Chromium directly and records video —
// it does NOT use the Playwright test runner or playwright-bdd. This config is
// retained only as a standalone default set (viewport, recording, baseURL) for
// any optional `playwright test` usage and no longer references apps/e2e-tests.
export default defineConfig({
  use: {
    video: 'on',
    baseURL: process.env.BASE_URL ?? 'http://localhost:3000',
    ...devices['Desktop Chrome'],
  },
});
