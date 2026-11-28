import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: 1,
  reporter: "list",
  timeout: 60_000,
  use: {
    baseURL: "http://127.0.0.1:5173",
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    acceptDownloads: true,
  },
  webServer: process.env.PW_EXTERNAL_SERVERS
    ? undefined
    : [
        {
          command:
            ".venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000",
          cwd: "../backend",
          url: "http://127.0.0.1:8000/api/health",
          reuseExistingServer: false,
          env: {
            APP_ENV: "test",
            DATABASE_URL: "sqlite:///./data/e2e_test.db",
          },
        },
        {
          command: "node ./node_modules/vite/bin/vite.js --host 127.0.0.1 --port 5173",
          cwd: ".",
          url: "http://127.0.0.1:5173",
          reuseExistingServer: false,
        },
      ],
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
      },
    },
  ],
});
