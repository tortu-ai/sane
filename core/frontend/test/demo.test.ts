import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DemoBannerView } from "@/components/demo/Demo_Banner";
import { DemoSignInView } from "@/components/demo/Demo_Sign_In";
import { demoSignIn, getProviders, type DemoInfo } from "@/lib/api/auth";
import { DEMO_SIGN_IN_LABEL, demoBannerText } from "@/lib/demo";

const SIX_HOURS: DemoInfo = { reset_every_minutes: 360, next_reset_at: "2026-12-03T12:00:00Z" };

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("demoBannerText", () => {
  it.each([
    [360, "Demo: data resets every 6 hours"],
    [60, "Demo: data resets every hour"],
    [30, "Demo: data resets every 30 minutes"],
    [90, "Demo: data resets every 90 minutes"],
    [1, "Demo: data resets every minute"],
  ])("%i minutes reads %s", (minutes, text) => {
    expect(demoBannerText({ ...SIX_HOURS, reset_every_minutes: minutes })).toBe(text);
  });
});

describe("DemoBannerView", () => {
  it("renders nothing off a demo site", () => {
    expect(renderToStaticMarkup(createElement(DemoBannerView, { info: null }))).toBe("");
  });

  it("shows the reset cadence on a demo site", () => {
    const html = renderToStaticMarkup(createElement(DemoBannerView, { info: SIX_HOURS }));
    expect(html).toContain('role="status"');
    expect(html).toContain("Demo: data resets every 6 hours");
  });
});

describe("DemoSignInView", () => {
  const props = { pending: false, error: null, onTry: () => {} };

  it("is absent when demo mode is off", () => {
    expect(
      renderToStaticMarkup(createElement(DemoSignInView, { ...props, available: false })),
    ).toBe("");
  });

  it("offers the one-click sign-in on a demo site", () => {
    const html = renderToStaticMarkup(createElement(DemoSignInView, { ...props, available: true }));
    expect(html).toContain(DEMO_SIGN_IN_LABEL);
    expect(html).not.toContain('role="alert"');
  });

  it("shows progress and errors", () => {
    const html = renderToStaticMarkup(
      createElement(DemoSignInView, {
        ...props,
        available: true,
        pending: true,
        error: "The demo isn't ready yet.",
      }),
    );
    expect(html).toContain("disabled");
    expect(html).toContain("Opening the demo");
    expect(html).toContain('role="alert"');
  });
});

describe("demo API", () => {
  it("signs in with POST /auth/demo", async () => {
    const user = { id: "u", email: "demo@example.com", created_at: "", is_sane_admin: false };
    const fetchMock = vi.fn(async () => new Response(JSON.stringify(user), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(demoSignIn()).resolves.toEqual(user);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/api\/v1\/auth\/demo$/);
    expect(init.method).toBe("POST");
  });

  it("reads the demo facts from /auth/providers", async () => {
    const body = { password: true, magic_link: false, oauth: [], demo: SIX_HOURS };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(body), { status: 200 })));
    await expect(getProviders()).resolves.toMatchObject({ demo: SIX_HOURS });
  });
});
