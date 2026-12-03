// SPDX-License-Identifier: Apache-2.0
/**
 * Two-step sign-in helpers shared by the sign-in screens and the auth store.
 *
 * Pure functions (no API calls), so they are easy to test and safe to import
 * where `@/lib/api/auth` is mocked.
 */

import type { SignInResult, TwoStepChallenge } from "@/lib/api/auth";

/** The sign-in step that asks for the authenticator code. */
export const TWO_STEP_PATH = "/login/two-step";

/** Where an admin without two-step is sent to turn it on. */
export const TWO_STEP_SETUP_PATH = "/account?two_step=required#two-step";

/** True when a sign-in answered "now enter your code" instead of the user. */
export function isTwoStepChallenge(result: SignInResult): result is TwoStepChallenge {
  return (result as TwoStepChallenge).two_step_required === true;
}

/**
 * Where to go after the second step: `next` when it is an app-relative path,
 * otherwise the dashboard. Refuses `//host`, `/\host` and absolute URLs so the
 * query string can't send someone off-site.
 */
export function safeNext(next: string | null | undefined, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) {
    return fallback;
  }
  if (next === TWO_STEP_PATH || next.startsWith(`${TWO_STEP_PATH}?`)) return fallback;
  return next;
}

/** Digits only, at most six: what the code box keeps from typing or pasting. */
export function cleanTotpInput(value: string): string {
  return value.replace(/\D/g, "").slice(0, 6);
}
