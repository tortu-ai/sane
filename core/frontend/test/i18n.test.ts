import { afterEach, describe, expect, it, vi } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";
import { fetchBackendMessages, serverApiUrl } from "@/i18n/backend";
import {
  LANGUAGES,
  MACHINE_TRANSLATED_LANGUAGES,
  languageOf,
  negotiateLocale,
  parseAcceptLanguage,
  resolveLocale,
  supportedLocale,
} from "@/i18n/config";
import {
  META_KEY,
  buildMessages,
  isMachineTranslated,
  mergeMessages,
  unflatten,
  type Messages,
} from "@/i18n/messages";
import { api } from "@/lib/api/client";
import { readLocaleCookie, syncLocaleCookie } from "@/lib/i18n/locale-cookie";

const FILES = { en, es, fr } as unknown as Record<(typeof LANGUAGES)[number], Messages>;

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("locale choice", () => {
  it("canonicalises supported tags and refuses others", () => {
    expect(supportedLocale("es_mx")).toBe("es-MX");
    expect(supportedLocale(" FR ")).toBe("fr");
    expect(supportedLocale("en-hant-tw")).toBe("en-Hant-TW");
    expect(supportedLocale("de")).toBeNull();
    expect(supportedLocale("not a tag")).toBeNull();
    expect(supportedLocale("")).toBeNull();
    expect(supportedLocale(null)).toBeNull();
    expect(supportedLocale(`en-${"x".repeat(40)}`)).toBeNull();
  });

  it("names the language whose strings a locale uses", () => {
    expect(languageOf("fr-CA")).toBe("fr");
    expect(languageOf("de")).toBe("en");
    expect(languageOf(undefined)).toBe("en");
  });

  it("orders Accept-Language by quality, dropping q=0, bad q and *", () => {
    expect(parseAcceptLanguage("de;q=0.5, fr-CA, *, es;q=0, it;q=x, en;q=0.8")).toEqual([
      "fr-CA",
      "en",
      "de",
    ]);
    expect(parseAcceptLanguage(undefined)).toEqual([]);
    expect(parseAcceptLanguage("a".repeat(600))).toEqual([]);
  });

  it("negotiates the best shipped locale, keeping a region", () => {
    expect(negotiateLocale("de-DE, es-MX;q=0.9")).toBe("es-MX");
    expect(negotiateLocale("fr-!!")).toBe("fr");
    expect(negotiateLocale("de, it")).toBeNull();
  });

  it("prefers the user's cookie, then the browser, then English", () => {
    expect(resolveLocale({ cookie: "fr", acceptLanguage: "es" })).toBe("fr");
    expect(resolveLocale({ cookie: "de", acceptLanguage: "es" })).toBe("es");
    expect(resolveLocale({})).toBe("en");
  });
});

describe("message merging", () => {
  it("lays one tree over another without replacing a branch by a string", () => {
    const base: Messages = { sane: { a: "A", b: { c: "C" } } };
    const merged = mergeMessages(base, {
      sane: { a: "A2", b: "flat" as unknown as Messages, d: "D" },
      [META_KEY]: { machine_translated: "true" },
    });
    expect(merged).toEqual({ sane: { a: "A2", b: { c: "C" }, d: "D" } });
    expect(base).toEqual({ sane: { a: "A", b: { c: "C" } } });
  });

  it("unflattens dotted keys, skipping unsafe or clashing ones", () => {
    const tree = unflatten({
      "sane.role.admin": "Admin",
      "sane.role": "clash",
      "sane.role.admin.extra": "clash",
      "sane..empty": "x",
      "__proto__.polluted": "x",
      "sane._meta": "x",
      "sane.bad": 3 as unknown as string,
    });
    expect(tree).toEqual({ sane: { role: { admin: "Admin" } } });
    expect(({} as Record<string, unknown>).polluted).toBeUndefined();
  });

  it("builds a language over English, with the backend's strings on top", () => {
    const files = {
      en: { sane: { a: "A", b: "B" } },
      es: { sane: { a: "A-es" }, [META_KEY]: { machine_translated: "true" } },
      fr: { sane: {} },
    } as Record<(typeof LANGUAGES)[number], Messages>;
    expect(buildMessages(files, "es", { "sane.b": "B-override" })).toEqual({
      sane: { a: "A-es", b: "B-override" },
    });
    expect(buildMessages(files, "en")).toEqual({ sane: { a: "A", b: "B" } });
  });
});

function leaves(tree: Messages, prefix = ""): Map<string, string> {
  const out = new Map<string, string>();
  for (const [key, value] of Object.entries(tree)) {
    if (key === META_KEY) continue;
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out.set(path, value);
    else for (const [k, v] of leaves(value, path)) out.set(k, v);
  }
  return out;
}

/** The ICU arguments a message uses: `{name}`, `{n, plural, ...}`, `{n, number}`. */
function argumentsOf(text: string): string[] {
  return [...new Set([...text.matchAll(/\{\s*([A-Za-z_]\w*)\s*[,}]/g)].map((m) => m[1]))].sort();
}

describe("the message files", () => {
  const english = leaves(FILES.en);

  it("all live under the sane namespace", () => {
    for (const language of LANGUAGES) {
      expect(Object.keys(FILES[language]).filter((k) => k !== META_KEY)).toEqual(["sane"]);
    }
  });

  it.each(["es", "fr"] as const)("%s has exactly English's keys and arguments", (language) => {
    const own = leaves(FILES[language]);
    expect([...own.keys()].sort()).toEqual([...english.keys()].sort());
    for (const [key, text] of english) {
      expect(argumentsOf(own.get(key) ?? ""), key).toEqual(argumentsOf(text));
    }
  });

  it("mark exactly the machine-translated languages", () => {
    for (const language of LANGUAGES) {
      expect(isMachineTranslated(FILES[language]), language).toBe(
        MACHINE_TRANSLATED_LANGUAGES.includes(language),
      );
    }
    expect(isMachineTranslated({ [META_KEY]: "true" })).toBe(false);
  });
});

describe("backend strings", () => {
  it("picks an absolute backend URL", () => {
    expect(serverApiUrl({ SANE_SERVER_API_URL: "http://backend:8000/" })).toBe(
      "http://backend:8000",
    );
    expect(serverApiUrl({ NEXT_PUBLIC_API_URL: "" })).toBe("http://localhost:8000");
    expect(serverApiUrl({ NEXT_PUBLIC_API_URL: "https://api.example.test" })).toBe(
      "https://api.example.test",
    );
    expect(serverApiUrl({ NEXT_PUBLIC_API_URL: "/relative" })).toBe("http://localhost:8000");
  });

  it("keeps only string messages", async () => {
    const fetcher = vi.fn(
      async () =>
        new Response(JSON.stringify({ messages: { "sane.role.admin": "Admin", bad: 1 } }), {
          status: 200,
        }),
    );
    expect(await fetchBackendMessages("es-MX", fetcher as unknown as typeof fetch)).toEqual({
      "sane.role.admin": "Admin",
    });
    expect(String((fetcher.mock.calls[0] as unknown[])[0])).toContain(
      "/api/v1/i18n/messages?locale=es-MX",
    );
  });

  it("never fails: an error, a bad body or a refusal gives no strings", async () => {
    const refuse = vi.fn(async () => new Response("{}", { status: 500 }));
    const empty = vi.fn(async () => new Response(JSON.stringify({ messages: null })));
    const broken = vi.fn(async () => {
      throw new Error("down");
    });
    for (const fetcher of [refuse, empty, broken]) {
      expect(await fetchBackendMessages("en", fetcher as unknown as typeof fetch)).toEqual({});
    }
  });
});

describe("the locale cookie", () => {
  it("reads a supported locale from a cookie string", () => {
    expect(readLocaleCookie("a=1; sane_locale=es-mx; b=2")).toBe("es-MX");
    expect(readLocaleCookie("sane_locale=de")).toBeNull();
    expect(readLocaleCookie("")).toBeNull();
    expect(readLocaleCookie()).toBeNull();
  });

  it("does nothing outside a browser", () => {
    expect(syncLocaleCookie("fr")).toBe(false);
  });

  it("sets and clears the cookie, reporting a change", () => {
    const doc = { cookie: "" };
    vi.stubGlobal("document", doc);
    vi.stubGlobal("window", { location: { protocol: "https:" } });
    expect(syncLocaleCookie("fr")).toBe(true);
    expect(doc.cookie).toContain("sane_locale=fr");
    expect(doc.cookie).toContain("Secure");
    doc.cookie = "sane_locale=fr";
    expect(syncLocaleCookie("fr")).toBe(false);
    expect(syncLocaleCookie(null)).toBe(true);
    expect(doc.cookie).toContain("Max-Age=0");
  });

  it("is sent as Accept-Language by the API client", async () => {
    vi.stubGlobal("document", { cookie: "sane_locale=es" });
    const fetchMock = vi.fn(async () => new Response(JSON.stringify({ ok: true })));
    vi.stubGlobal("fetch", fetchMock);
    await api("/api/v1/thing");
    const init = (fetchMock.mock.calls[0] as unknown[])[1] as RequestInit;
    expect((init.headers as Record<string, string>)["Accept-Language"]).toBe("es");
  });
});
