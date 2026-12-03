// SPDX-License-Identifier: Apache-2.0
/**
 * Ports, URLs and the API's environment for the accessibility suite, shared
 * by playwright.config.ts and global-setup.ts.
 *
 * Everything here is a throwaway test value: ENV=test, a scratch Postgres
 * database (dropped and made again by start-backend.sh on every run), a
 * placeholder secret. Sane runs only on Postgres; A11Y_DATABASE_URL picks
 * the server and database, default postgres:postgres@localhost:5432.
 *
 * Next bakes its /api/* rewrite into the build, so the API listens wherever
 * the build points: NEXT_PUBLIC_API_URL, else http://localhost:8000 (the
 * default in next.config.ts). Build and test with the same value. The
 * screens' port is A11Y_WEB_PORT, else 3000.
 */
import path from "node:path";

export const apiUrl = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const apiPort = new URL(apiUrl).port || "80";
export const webPort = process.env.A11Y_WEB_PORT ?? "3000";
export const webUrl = `http://localhost:${webPort}`;

/** The frontend folder (where package.json lives). */
export const frontendDir = path.resolve(__dirname, "..");
/** The backend folder (where the uv project lives). */
export const backendDir = path.resolve(__dirname, "..", "..", "backend");
/** Where global-setup.ts saves the signed-in session. */
export const storageStatePath = path.join(__dirname, ".auth", "admin.json");

// Never a real database: start-backend.sh drops and recreates it.
const databaseUrl =
  process.env.A11Y_DATABASE_URL ??
  `postgresql+asyncpg://postgres:postgres@localhost:5432/sane_a11y_${apiPort}`;

export const backendEnv: Record<string, string> = {
  ENV: "test",
  DEBUG: "false",
  SECRET_KEY: "a11y-secret-key-placeholder-not-used-in-production-0000000000",
  ALLOWED_ORIGINS: webUrl,
  DATABASE_URL: databaseUrl,
  // Logs magic links instead of mailing them, so the login page offers the
  // magic-link form without a mail provider key.
  MAGIC_LINK_PROVIDER: "console",
  EMAIL_FROM: "Sane a11y <a11y@example.com>",
  // The scanned admin has no authenticator app, so the admin pages would only
  // send them to turn two-step on. ENV=test allows switching the rule off; the
  // two-step screens themselves are scanned on their own.
  TWO_STEP_REQUIRED_FOR_ADMINS: "false",
  A11Y_API_PORT: apiPort,
};
