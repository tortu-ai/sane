// SPDX-License-Identifier: Apache-2.0
import { ApiError } from "@/lib/api/client";

/** Where a deleted account goes: the login page shows the notice. */
export const ACCOUNT_DELETED_LOGIN = "/login?notice=account_deleted";

/**
 * What the magic-link verify page does when verifying fails.
 *
 * - `account_deleted`: go to the login page with its notice, the same place
 *   the OAuth callback sends a deleted account.
 * - `signup_not_allowed`: say sign-ups are closed. The link proved the email,
 *   so only its owner learns either answer.
 * - Anything else (401 expired / used / unknown, 404 method disabled, a
 *   network error): the same friendly refusal, so the verify surface
 *   enumerates nothing (FR-009).
 */
export type VerifyFailure =
  | { kind: "redirect"; href: string }
  | { kind: "closed" }
  | { kind: "refused" };

export function verifyFailure(err: unknown): VerifyFailure {
  if (err instanceof ApiError && err.code === "account_deleted") {
    return { kind: "redirect", href: ACCOUNT_DELETED_LOGIN };
  }
  if (err instanceof ApiError && err.code === "signup_not_allowed") {
    return { kind: "closed" };
  }
  return { kind: "refused" };
}
