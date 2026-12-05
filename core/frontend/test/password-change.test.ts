import { afterEach, describe, expect, it, vi } from "vitest";

import en from "@/messages/en.json";
import es from "@/messages/es.json";
import fr from "@/messages/fr.json";
import { PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, changePassword } from "@/lib/api/auth";
import { ApiError, setUnauthorizedHandler } from "@/lib/api/client";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(null);
});

describe("changing your password", () => {
  it("posts the current and the new password to /auth/me/password", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(200, { other_sessions_ended: 2 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      changePassword({ current_password: "old-one-here", new_password: "a-new-passphrase" }),
    ).resolves.toEqual({ other_sessions_ended: 2 });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/auth\/me\/password$/);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(JSON.parse(init.body)).toEqual({
      current_password: "old-one-here",
      new_password: "a-new-passphrase",
    });
  });

  it("surfaces a wrong current password without signing the user out", async () => {
    const onUnauthorized = vi.fn();
    setUnauthorizedHandler(onUnauthorized);
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(403, {
          error: "wrong_password",
          message: "Your current password isn't right.",
          trace_id: "t1",
        }),
      ),
    );
    const err = await changePassword({
      current_password: "nope-nope",
      new_password: "a-new-passphrase",
    }).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("wrong_password");
    expect((err as ApiError).detail).toBe("Your current password isn't right.");
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("surfaces a common new password with the backend's message", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        jsonResponse(422, {
          error: "password_too_common",
          message: "That password is one of the most common passwords, so it's easy to guess. Choose another.",
          trace_id: "t2",
        }),
      ),
    );
    const err = await changePassword({
      current_password: "old-one-here",
      new_password: "password1",
    }).catch((e: unknown) => e);
    expect((err as ApiError).code).toBe("password_too_common");
  });

  it("matches the backend's length rule", () => {
    expect(PASSWORD_MIN_LENGTH).toBe(8);
    expect(PASSWORD_MAX_LENGTH).toBe(256);
  });

  it("has every string of the section in every language", () => {
    const keys = Object.keys(en.sane.account.password).sort();
    expect(Object.keys(es.sane.account.password).sort()).toEqual(keys);
    expect(Object.keys(fr.sane.account.password).sort()).toEqual(keys);
    for (const messages of [en, es, fr]) {
      expect(messages.sane.account.password.newHelp).toContain("{min}");
    }
  });
});
