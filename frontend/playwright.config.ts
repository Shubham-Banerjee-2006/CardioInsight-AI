import { defineConfig } from "@playwright/test";

// Optional: PW_CHROME_PATH points Playwright at an already-installed Chrome/Chromium.
const executablePath = process.env.PW_CHROME_PATH || undefined;
const E2E_DB = process.env.E2E_DB ?? "/tmp/cardioinsight_e2e.db";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:4173", trace: "retain-on-failure", launchOptions: { executablePath } },
  projects: [
    { name: "desktop", use: { viewport: { width: 1280, height: 800 } }, grepInvert: /@mobile/ },
    { name: "mobile", use: { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true }, grep: /@mobile/ },
  ],
  webServer: [
    {
      // Backend on a throw-away SQLite database, created by the real Alembic migration.
      command: `rm -f ${E2E_DB} && python3 -m alembic upgrade head && python3 -m uvicorn app.main:app --port 8000`,
      cwd: "../backend", url: "http://127.0.0.1:8000/health/ready", timeout: 120_000, reuseExistingServer: false,
      env: { DATABASE_URL: `sqlite:///${E2E_DB}`, SECRET_KEY: "e2e-only-secret-e2e-only-secret-e2e-only-1234", ENVIRONMENT: "development",
        RATE_LIMIT_ENABLED: "false", LOG_JSON: "false", LOG_LEVEL: "WARNING", ADMIN_BOOTSTRAP_EMAIL: "e2e-admin@example.com", ADMIN_BOOTSTRAP_PASSWORD: "E2eAdminPassw0rd!" },
    },
    { command: "npx vite build && npx vite preview --port 4173 --host 127.0.0.1", url: "http://127.0.0.1:4173", timeout: 120_000, reuseExistingServer: false },
  ],
});
