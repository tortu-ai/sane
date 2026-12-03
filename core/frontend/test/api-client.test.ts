import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  api,
  parseErrorBody,
  setTwoStepSetupHandler,
  setUnauthorizedHandler,
} from "@/lib/api/client";

function jsonResponse(status: number, body: unknown, statusText = ""): Response {
  return new Response(JSON.stringify(body), {
    status,
    statusText,
    headers: { "Content-Type": "application/json" },
  });
}

async function captureError(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise;
  } catch (err) {
    expect(err).toBeInstanceOf(ApiError);
    return err as ApiError;
  }
  throw new Error("expected the request to fail");
}

afterEach(() => {
  vi.unstubAllGlobals();
  setUnauthorizedHandler(null);
  setTwoStepSetupHandler(null);
});

describe("parseErrorBody", () => {
  it("reads Sane's error envelope, keeping code, hint and trace_id", () => {
    const { detail, info } = parseErrorBody(
      {
        error: "not_found",
        message: "Connection not found.",
        hint: "It may have been deleted.",
        trace_id: "abc-123",
      },
      404,
    );
    expect(detail).toBe("Connection not found. It may have been deleted.");
    expect(info).toEqual({
      code: "not_found",
      message: "Connection not found.",
      hint: "It may have been deleted.",
      traceId: "abc-123",
    });
  });

  it("uses the envelope message alone when there is no hint", () => {
    const { detail, info } = parseErrorBody(
      { error: "not_allowed", message: "Not allowed", trace_id: "t1" },
      403,
    );
    expect(detail).toBe("Not allowed");
    expect(info.hint).toBeUndefined();
    expect(info.traceId).toBe("t1");
  });

  it("falls back to FastAPI's string detail", () => {
    expect(parseErrorBody({ detail: "Invalid credentials" }, 401).detail).toBe(
      "Invalid credentials",
    );
  });

  it("renders a FastAPI 422 detail list as readable text", () => {
    const { detail } = parseErrorBody(
      {
        detail: [
          { loc: ["body", "email"], msg: "value is not a valid email address", type: "x" },
          { loc: ["query", "limit"], msg: "must be positive", type: "y" },
        ],
      },
      422,
    );
    expect(detail).toBe(
      "email: value is not a valid email address; query.limit: must be positive",
    );
    expect(detail).not.toContain("[object Object]");
  });

  it("falls back to the status text, then a generic message", () => {
    expect(parseErrorBody({}, 500, "Internal Server Error").detail).toBe(
      "Internal Server Error",
    );
    expect(parseErrorBody({}, 502, "").detail).toBe("Request failed (502)");
    expect(parseErrorBody(null, 503).detail).toBe("Request failed (503)");
  });
});

describe("api()", () => {
  it("throws an ApiError built from the envelope", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(404, { error: "not_found", message: "No such app", trace_id: "tr-9" }),
      ),
    );
    const err = await captureError(api("/api/v1/registry/apps/x"));
    expect(err.status).toBe(404);
    expect(err.detail).toBe("No such app");
    expect(err.message).toBe("No such app");
    expect(err.code).toBe("not_found");
    expect(err.traceId).toBe("tr-9");
  });

  it("reports a 401 from a non-auth endpoint to the unauthorized handler", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(401, { detail: "Not authenticated" })),
    );
    await captureError(api("/api/v1/connections"));
    expect(handler).toHaveBeenCalledWith("/api/v1/connections");
  });

  it("does not report 401s from auth endpoints (bad password, no session)", async () => {
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(401, { detail: "Invalid credentials" })),
    );
    await captureError(api("/api/v1/auth/login", { method: "POST", body: {} }));
    await captureError(api("/api/v1/auth/me"));
    expect(handler).not.toHaveBeenCalled();
  });

  it("sends an admin without two-step to set it up", async () => {
    const handler = vi.fn();
    setTwoStepSetupHandler(handler);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        jsonResponse(403, {
          error: "two_step_setup_required",
          message: "Admins must turn on two-step sign-in first.",
          hint: "Turn it on under Account, Two-step sign-in.",
        }),
      ),
    );
    const err = await captureError(api("/api/v1/dev/config"));
    expect(err.code).toBe("two_step_setup_required");
    expect(handler).toHaveBeenCalledWith("/api/v1/dev/config");
  });

  it("leaves other 403s alone", async () => {
    const handler = vi.fn();
    setTwoStepSetupHandler(handler);
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => jsonResponse(403, { error: "forbidden", message: "No." })),
    );
    await captureError(api("/api/v1/groups/x"));
    expect(handler).not.toHaveBeenCalled();
  });

  it("returns undefined for 204 responses", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    await expect(api("/api/v1/auth/logout", { method: "POST" })).resolves.toBeUndefined();
  });
});
