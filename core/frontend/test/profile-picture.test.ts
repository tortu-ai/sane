import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { Avatar, avatarInitials } from "@tortu-ai/sane-ui/ui/avatar";
import { PICTURE_MAX_BYTES, removePicture, uploadPicture, type UserPublic } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

afterEach(() => {
  vi.unstubAllGlobals();
});

const user: UserPublic = {
  id: "u1",
  email: "pat.lee@example.com",
  created_at: "2026-12-03T10:00:00+00:00",
  is_sane_admin: false,
  display_name: null,
  picture_url: null,
  picture_small_url: null,
};

describe("the initials fallback", () => {
  it("uses the display name, then the email", () => {
    expect(avatarInitials("Pat Lee", user.email)).toBe("PL");
    expect(avatarInitials(user.display_name, user.email)).toBe("PL");
    expect(avatarInitials(null, "sam@example.com")).toBe("S");
  });

  it("renders initials when the user has no picture", () => {
    const html = renderToStaticMarkup(
      createElement(Avatar, {
        src: user.picture_url,
        name: user.display_name,
        email: user.email,
        seed: user.id,
        alt: "Your profile picture",
      }),
    );
    expect(html).toContain('aria-label="Your profile picture"');
    expect(html).toContain(">PL</span>");
    expect(html).not.toContain("<img");
  });

  it("renders the picture when the user has one", () => {
    const html = renderToStaticMarkup(
      createElement(Avatar, {
        src: "/api/v1/auth/me/picture?v=0123456789abcdef",
        email: user.email,
        alt: "Your profile picture",
      }),
    );
    expect(html).toContain('src="/api/v1/auth/me/picture?v=0123456789abcdef"');
    expect(html).toContain('alt="Your profile picture"');
  });
});

describe("the picture API", () => {
  it("uploads the file as multipart, without a JSON content type", async () => {
    const updated = { ...user, picture_url: "/api/v1/auth/me/picture?v=1" };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(updated), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const file = new Blob([new Uint8Array([0xff, 0xd8, 0xff])], { type: "image/jpeg" });

    await expect(uploadPicture(file)).resolves.toEqual(updated);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/api\/v1\/auth\/me\/picture$/);
    expect(init.method).toBe("POST");
    expect(init.credentials).toBe("include");
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).get("file")).toBeInstanceOf(Blob);
    expect(init.headers["Content-Type"]).toBeUndefined();
  });

  it("surfaces a refused picture as an ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            error: "picture_unreadable",
            message: "That file isn't a picture Sane can read. Try a JPEG or PNG.",
            trace_id: "t1",
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );
    const err = await uploadPicture(new Blob(["nope"])).catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect((err as ApiError).code).toBe("picture_unreadable");
  });

  it("removes with DELETE", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    await expect(removePicture()).resolves.toBeUndefined();
    expect(fetchMock.mock.calls[0][1].method).toBe("DELETE");
  });

  it("knows the backend's size cap", () => {
    expect(PICTURE_MAX_BYTES).toBe(10 * 1024 * 1024);
  });
});
