import { afterEach, describe, expect, it, vi } from "vitest";

import { deleteMyData, exportFileName, exportMyData } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("your data", () => {
  it("exports from /auth/me/export with the session cookie", async () => {
    const body = { format: "sane.user_data_export", exported_at: "2026-12-03T10:00:00+00:00", sources: {} };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, body));
    vi.stubGlobal("fetch", fetchMock);

    await expect(exportMyData()).resolves.toEqual(body);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/auth\/me\/export$/);
    expect(init.credentials).toBe("include");
    expect(init.method).toBeUndefined();
  });

  it("deletes with the email typed again as confirm", async () => {
    const result = { deleted: true, erased: { "sane.account": 1 }, kept: [] };
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, result));
    vi.stubGlobal("fetch", fetchMock);

    await expect(deleteMyData("pat@example.com")).resolves.toEqual(result);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/auth\/me\/delete$/);
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ confirm: "pat@example.com" });
  });

  it("surfaces a confirmation mismatch as an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          error: "confirmation_mismatch",
          message: "Type your account's email to confirm.",
          trace_id: "t1",
        }),
      ),
    );
    const err = await deleteMyData("nope").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("confirmation_mismatch");
    expect((err as ApiError).detail).toBe("Type your account's email to confirm.");
  });

  it("names the download after the export's date", () => {
    expect(exportFileName("2026-12-03T10:00:00+00:00")).toBe("sane-data-2026-12-03.json");
  });
});
