import { defineConfig, devices } from '@playwright/test';

/**
 * Tests de bout en bout : démarrent l'application Streamlit (interface compilée et API, port 8501)
 * si elle ne tourne pas déjà. L'interface testée est celle versionnée dans webapp/static (npm run build).
 */
export default defineConfig({
  testDir: './e2e',
  // Les captures d'écran du dépôt ont leur propre configuration (npm run captures).
  testIgnore: '**/captures.spec.ts',
  timeout: 60_000,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: 'http://localhost:8501',
    trace: 'retain-on-failure',
    locale: 'fr-FR',
  },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'mobile', use: { ...devices['Pixel 7'] } },
  ],
  webServer: {
    command: `${process.env.PYTHON ?? 'python'} -m streamlit run app.py --server.port 8501 --server.headless true`,
    cwd: '..',
    url: 'http://localhost:8501/_stcore/health',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
    env: { INVOICE_RATE_LIMIT_PER_MINUTE: '1000' },
  },
});
