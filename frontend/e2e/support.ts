import os from "node:os";
import path from "node:path";

// Shared constants for the local Playwright smoke journey. Credentials here are
// test-only fixtures for the dedicated `dworth_e2e` database.
export const E2E_EMAIL = "e2e@example.com";
export const E2E_PASSWORD = "E2eTestPassword!2026";
export const E2E_DB_NAME = "dworth_e2e";
export const E2E_PGHOST = process.env.DWORTH_E2E_PGHOST ?? "localhost";
export const E2E_PGPORT = process.env.DWORTH_E2E_PGPORT ?? "5433";
export const BACKEND_URL = "http://127.0.0.1:8000";
export const FRONTEND_URL = "http://localhost:3000";

export const OWNER_URL = `postgresql+psycopg://dworth_owner@${E2E_PGHOST}:${E2E_PGPORT}/${E2E_DB_NAME}`;
export const APP_URL = `postgresql+psycopg://dworth_app@${E2E_PGHOST}:${E2E_PGPORT}/${E2E_DB_NAME}`;

export const FRONTEND_DIR = process.cwd();
export const BACKEND_DIR = path.resolve(process.cwd(), "..", "backend");
export const BACKEND_PYTHON = process.platform === "win32"
  ? path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
  : path.join(BACKEND_DIR, ".venv", "bin", "python");

function pgBinDir(): string | undefined {
  if (process.env.DWORTH_E2E_PGBIN) return process.env.DWORTH_E2E_PGBIN;
  if (process.platform !== "win32") return undefined;
  const localAppData = process.env.LOCALAPPDATA ?? path.join(os.homedir(), "AppData", "Local");
  return path.join(localAppData, "Tools", "pg17", "bin");
}

/**
 * Environment for child processes with the local libpq and Node directories on
 * PATH. psycopg falls back to the system libpq on this machine because the
 * binary wheel is blocked by Application Control policy.
 */
export function baseEnv(): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = { NODE_ENV: process.env.NODE_ENV ?? "test" };
  for (const [key, value] of Object.entries(process.env)) {
    if (value !== undefined) env[key] = value;
  }
  const nodeBinDir = path.dirname(process.execPath);
  env.PATH = [pgBinDir(), nodeBinDir, env.PATH].filter(Boolean).join(path.delimiter);
  return env;
}
