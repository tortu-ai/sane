import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/client";
import { ACCOUNT_DELETED_LOGIN, verifyFailure } from "@/lib/auth/verify-outcome";

const apiError = (status: number, code?: string) =>
  new ApiError(status, "refused", undefined, { code });

describe("verifyFailure (magic-link verify page)", () => {
  it("sends a deleted account to the login page with its notice", () => {
    expect(verifyFailure(apiError(403, "account_deleted"))).toEqual({
      kind: "redirect",
      href: "/login?notice=account_deleted",
    });
    expect(ACCOUNT_DELETED_LOGIN).toBe("/login?notice=account_deleted");
  });

  it("says sign-ups are closed when the gate refuses a new account", () => {
    expect(verifyFailure(apiError(403, "signup_not_allowed"))).toEqual({ kind: "closed" });
  });

  it("refuses everything else the same way", () => {
    expect(verifyFailure(apiError(401))).toEqual({ kind: "refused" });
    expect(verifyFailure(apiError(404, "not_found"))).toEqual({ kind: "refused" });
    expect(verifyFailure(new TypeError("Failed to fetch"))).toEqual({ kind: "refused" });
  });
});
