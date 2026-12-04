import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.js',
  use: {
    baseURL: process.env.SCD_UI_URL || 'http://127.0.0.1:8004',
    launchOptions: process.env.SCD_BROWSER_EXECUTABLE
      ? { executablePath: process.env.SCD_BROWSER_EXECUTABLE } : {},
    trace: 'retain-on-failure',
  },
});
