import { describe, expect, it } from "vitest";
import { NextRequest } from "next/server";

import { middleware } from "@/middleware";

function request(path: string, cookie?: string): NextRequest {
  return new NextRequest(`http://localhost:3000${path}`, {
    headers: cookie ? { cookie } : {},
  });
}

function redirectTarget(res: Response): string | null {
  const location = res.headers.get("location");
  return location ? new URL(location).pathname : null;
}

describe("middleware auth guard (H1)", () => {
  it("lets /login through even when a (possibly stale) session cookie is present", () => {
    const res = middleware(request("/login", "sane_session=stale-token"));
    expect(redirectTarget(res)).toBeNull();
    expect(res.headers.get("x-middleware-next")).toBe("1");
  });

  it("sends cookie-less visitors on protected routes to /login", () => {
    const res = middleware(request("/dashboard"));
    expect(redirectTarget(res)).toBe("/login");
  });

  it("lets a request with a session cookie reach protected routes", () => {
    const res = middleware(request("/dashboard", "sane_session=abc"));
    expect(redirectTarget(res)).toBeNull();
  });

  it("keeps the magic-link pages public", () => {
    expect(redirectTarget(middleware(request("/auth/verify?token=x")))).toBeNull();
    expect(redirectTarget(middleware(request("/auth/check-email")))).toBeNull();
  });
});
