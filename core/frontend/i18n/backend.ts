// SPDX-License-Identifier: Apache-2.0
/**
 * Fetching the strings the backend adds to the screens' files: role and
 * permission names, and the overrides an admin saved
 * (`GET /api/v1/i18n/messages`). Server-side only.
 *
 * Never fatal: if the backend is slow or down, the screens use their own
 * files. Next caches the answer for a minute per locale, so an override
 * reaches the screens within about a minute.
 */

const REVALIDATE_SECONDS = 60;
const TIMEOUT_MS = 2000;

/** Where the server reaches the backend: `SANE_SERVER_API_URL`, then an
 * absolute `NEXT_PUBLIC_API_URL`, then the local dev backend. */
export function serverApiUrl(env: Record<string, string | undefined> = process.env): string {
  for (const candidate of [env.SANE_SERVER_API_URL, env.NEXT_PUBLIC_API_URL]) {
    if (candidate && /^https?:\/\//.test(candidate)) return candidate.replace(/\/+$/, "");
  }
  return "http://localhost:8000";
}

export async function fetchBackendMessages(
  locale: string,
  fetcher: typeof fetch = fetch,
): Promise<Record<string, string>> {
  try {
    const url = `${serverApiUrl()}/api/v1/i18n/messages?locale=${encodeURIComponent(locale)}`;
    const response = await fetcher(url, {
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(TIMEOUT_MS),
      next: { revalidate: REVALIDATE_SECONDS },
    } as RequestInit);
    if (!response.ok) return {};
    const body: unknown = await response.json();
    const messages = (body as { messages?: unknown })?.messages;
    if (!messages || typeof messages !== "object") return {};
    return Object.fromEntries(
      Object.entries(messages as Record<string, unknown>).filter(
        (entry): entry is [string, string] => typeof entry[1] === "string",
      ),
    );
  } catch {
    return {};
  }
}
