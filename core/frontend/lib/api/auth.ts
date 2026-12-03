// SPDX-License-Identifier: Apache-2.0
/**
 * Auth API — mirrors backend/app/auth/router.py.
 *
 * Server is the source of truth for the UserPublic + ProvidersResponse
 * shapes. The login page consults `getProviders()` on every render so the
 * UI matches the backend's current configuration without any rebuilds.
 */

import { api } from "./client";

export interface UserPublic {
  id: string;
  email: string;
  created_at: string;
  is_sane_admin: boolean;
  display_name?: string | null;
  /** BCP-47 tag the user chose (`es-MX`); null means "same as my browser". */
  preferred_language?: string | null;
}

/** PATCH /me body: send only what changes; `null` clears a field. */
export interface ProfileUpdate {
  display_name?: string | null;
  preferred_language?: string | null;
}

export interface RegisterInput {
  email: string;
  password: string;
}

export interface LoginInput {
  email: string;
  password: string;
}

/**
 * Methods the login page should render.
 *
 * A method appears here iff its enable flag is True AND any required
 * credentials are configured on the backend. Disabled OAuth providers
 * are absent from `oauth` — the frontend treats `oauth.includes("google")`
 * as the source of truth for that button's visibility (no false-with-flag
 * pattern).
 */
export interface ProvidersResponse {
  password: boolean;
  magic_link: boolean;
  oauth: string[];
  /** Present only on a demo site (backend DEMO on): the banner's facts, and
   * the login page offers the one-click demo sign-in. */
  demo?: DemoInfo | null;
}

/** Demo-site facts from `/auth/providers` (backend `sane_core.demo.DemoInfo`). */
export interface DemoInfo {
  /** Minutes between demo data resets (from DEMO_RESET_CRON). */
  reset_every_minutes: number;
  /** When the next reset is due, ISO 8601 UTC. */
  next_reset_at: string;
}

export function register(input: RegisterInput): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/register", {
    method: "POST",
    body: input,
  });
}

export function login(input: LoginInput): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/login", {
    method: "POST",
    body: input,
  });
}

export function logout(): Promise<void> {
  return api<void>("/api/v1/auth/logout", { method: "POST" });
}

export function me(): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/me");
}

export function updateProfile(input: ProfileUpdate): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/me", { method: "PATCH", body: input });
}

export function getProviders(): Promise<ProvidersResponse> {
  return api<ProvidersResponse>("/api/v1/auth/providers");
}

/**
 * One-click "try the demo" sign-in. Exists only on a demo site (the backend
 * answers 404 otherwise); opens a session as the demo user.
 */
export function demoSignIn(): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/demo", { method: "POST" });
}

/**
 * Magic-link request — always 202 with a neutral body whether or not the
 * account exists, whether or not delivery succeeded, and whether or not
 * the request was rate-limit-dropped (FR-009 / FR-013).
 */
export interface MagicLinkRequestInput {
  email: string;
  next?: string;
}

export interface MagicLinkRequested {
  detail: string;
}

export function requestMagicLink(
  input: MagicLinkRequestInput,
): Promise<MagicLinkRequested> {
  return api<MagicLinkRequested>("/api/v1/auth/magic-link/request", {
    method: "POST",
    body: { email: input.email, next: input.next ?? "/" },
  });
}

/**
 * Magic-link verify — POSTs the raw token off the emailed URL. Success
 * opens a session via the standard sane_session cookie; failure is the
 * standard neutral 401.
 */
export interface MagicLinkVerifyInput {
  token: string;
}

export function verifyMagicLink(
  input: MagicLinkVerifyInput,
): Promise<UserPublic> {
  return api<UserPublic>("/api/v1/auth/magic-link/verify", {
    method: "POST",
    body: input,
  });
}
