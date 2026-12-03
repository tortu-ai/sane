import { describe, expect, it } from "vitest";

import {
  cleanTotpInput,
  isTwoStepChallenge,
  safeNext,
  TWO_STEP_PATH,
} from "@/lib/auth/two-step";

describe("two-step helpers", () => {
  it("tells a challenge from a signed-in user", () => {
    expect(isTwoStepChallenge({ two_step_required: true })).toBe(true);
    expect(
      isTwoStepChallenge({
        id: "u1",
        email: "a@b.c",
        created_at: "2026-01-01T00:00:00Z",
        is_sane_admin: false,
      }),
    ).toBe(false);
  });

  it("only follows app-relative next paths", () => {
    expect(safeNext("/settings")).toBe("/settings");
    expect(safeNext("/groups/1?tab=a")).toBe("/groups/1?tab=a");
    expect(safeNext(null)).toBe("/dashboard");
    expect(safeNext("")).toBe("/dashboard");
    expect(safeNext("https://evil.example")).toBe("/dashboard");
    expect(safeNext("//evil.example")).toBe("/dashboard");
    expect(safeNext("/\\evil.example")).toBe("/dashboard");
    expect(safeNext(TWO_STEP_PATH)).toBe("/dashboard");
    expect(safeNext(`${TWO_STEP_PATH}?next=/x`)).toBe("/dashboard");
    expect(safeNext("//x", "/home")).toBe("/home");
  });

  it("keeps only six digits", () => {
    expect(cleanTotpInput("123 456")).toBe("123456");
    expect(cleanTotpInput("12a34b56789")).toBe("123456");
    expect(cleanTotpInput("")).toBe("");
  });
});
