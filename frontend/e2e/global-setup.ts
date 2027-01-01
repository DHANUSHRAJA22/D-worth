import { execFileSync } from "node:child_process";
import path from "node:path";

import {
  APP_URL,
  BACKEND_DIR,
  BACKEND_PYTHON,
  E2E_DB_NAME,
  E2E_PGHOST,
  E2E_PGPORT,
  OWNER_URL,
  baseEnv,
} from "./support";

/** Reset the dedicated e2e database, migrate it and create the test user. */
export default function globalSetup(): void {
  execFileSync(BACKEND_PYTHON, [path.join(BACKEND_DIR, "scripts", "e2e_setup.py")], {
    cwd: BACKEND_DIR,
    stdio: "inherit",
    env: {
      ...baseEnv(),
      PYTHONIOENCODING: "utf-8",
      DWORTH_E2E_OWNER_DATABASE_URL: OWNER_URL,
      DWORTH_E2E_DATABASE_URL: APP_URL,
      DWORTH_E2E_DB_NAME: E2E_DB_NAME,
      DWORTH_E2E_PGHOST: E2E_PGHOST,
      DWORTH_E2E_PGPORT: E2E_PGPORT,
    },
  });
}
