import { NextIntlClientProvider, createTranslator } from "next-intl";
import { createElement, type ReactElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { DemoBannerView } from "@/components/demo/Demo_Banner";
import { DemoSignInView } from "@/components/demo/Demo_Sign_In";
import { demoSignIn, getProviders, type DemoInfo } from "@/lib/api/auth";
import { demoBannerText, type DemoT } from "@/lib/demo";
import en from "@/messages/en.json";
import es from "@/messages/es.json";

type Catalog = typeof en;

const SIX_HOURS: DemoInfo = { reset_every_minutes: 360, next_reset_at: "2026-12-03T12:00:00Z" };

/** Render `element` the way the app does, inside the translations provider. */
function render(element: ReactElement, locale = "en", messages: Catalog = en): string {
  return renderToStaticMarkup(
    createElement(NextIntlClientProvider, { locale, messages }, element),
  );
}

/** The app's own English `sane.demo` strings, as the banner reads them. */
const englishDemo: DemoT = createTranslator({ locale: "en", messages: en, namespace: "sane.demo" });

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
    expect(demoBannerText(englishDemo, { ...SIX_HOURS, reset_every_minutes: minutes })).toBe(text);
  });
});

describe("DemoBannerView", () => {
  it("renders nothing off a demo site", () => {
    expect(render(createElement(DemoBannerView, { info: null }))).toBe("");
  });

  it("shows the reset cadence on a demo site", () => {
    const html = render(createElement(DemoBannerView, { info: SIX_HOURS }));
    expect(html).toContain('role="status"');
    expect(html).toContain("Demo: data resets every 6 hours");
  });

  it("speaks the reader's language, plurals included", () => {
    expect(render(createElement(DemoBannerView, { info: SIX_HOURS }), "es", es)).toContain(
      "Demo: los datos se restablecen cada 6 horas",
    );
    const hourly = { ...SIX_HOURS, reset_every_minutes: 60 };
    expect(render(createElement(DemoBannerView, { info: hourly }))).toContain(
      "Demo: data resets every hour",
    );
    const half = { ...SIX_HOURS, reset_every_minutes: 30 };
    expect(render(createElement(DemoBannerView, { info: half }))).toContain(
      "Demo: data resets every 30 minutes",
    );
  });
});

describe("DemoSignInView", () => {
  const props = { pending: false, error: null, onTry: () => {} };

  it("is absent when demo mode is off", () => {
    expect(
      render(createElement(DemoSignInView, { ...props, available: false })),
    ).toBe("");
  });

  it("offers the one-click sign-in on a demo site", () => {
    const html = render(createElement(DemoSignInView, { ...props, available: true }));
    expect(html).toContain("Try the demo");
    expect(html).not.toContain('role="alert"');
  });

  it("shows progress and errors", () => {
    const html = render(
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
