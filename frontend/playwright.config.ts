import path from "node:path";

import { defineConfig, devices } from "@playwright/test";

import {
  APP_URL,
  BACKEND_DIR,
  BACKEND_PYTHON,
  BACKEND_URL,
  FRONTEND_DIR,
  FRONTEND_URL,
  baseEnv,
} from "./e2e/support";

const nodeExe = process.execPath;
const nextBin = path.join(FRONTEND_DIR, "node_modules", "next", "dist", "bin", "next");

export default defineConfig({
  testDir: "./e2e",
  testMatch: "**/*.spec.ts",
  globalSetup: "./e2e/global-setup.ts",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 180_000,
  expect: { timeout: 15_000 },
  reporter: [["list"]],
  use: {
    baseURL: FRONTEND_URL,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `"${BACKEND_PYTHON}" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`,
      cwd: BACKEND_DIR,
      url: `${BACKEND_URL}/api/v1/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        ...baseEnv(),
        PYTHONIOENCODING: "utf-8",
        DWORTH_APP_ENV: "development",
        DWORTH_DATABASE_URL: APP_URL,
        DWORTH_FIXTURE_MODE: "true",
        DWORTH_COOKIE_SECURE: "false",
        DWORTH_FRONTEND_ORIGIN: FRONTEND_URL,
        DWORTH_SCHEDULER_ENABLED: "false",
      },
    },
    {
      command: `"${nodeExe}" "${nextBin}" dev -p 3000`,
      cwd: FRONTEND_DIR,
      url: `${FRONTEND_URL}/sign-in`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: {
        ...baseEnv(),
        BACKEND_API_URL: BACKEND_URL,
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
