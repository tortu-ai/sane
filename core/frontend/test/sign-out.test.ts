import { describe, expect, it, vi } from "vitest";

import { signOut } from "@/lib/auth/sign-out";

describe("signOut (H4)", () => {
  it("calls logout, then returns to /login", async () => {
    const calls: string[] = [];
    const logout = vi.fn(async () => {
      calls.push("logout");
    });
    const replace = vi.fn((href: string) => {
      calls.push(`replace:${href}`);
    });
    await signOut(logout, replace);
    expect(calls).toEqual(["logout", "replace:/login"]);
  });

  it("still returns to /login when the logout request fails", async () => {
    const logout = vi.fn(async () => {
      throw new TypeError("Failed to fetch");
    });
    const replace = vi.fn();
    await expect(signOut(logout, replace)).resolves.toBeUndefined();
    expect(replace).toHaveBeenCalledWith("/login");
  });
});
