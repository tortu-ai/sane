import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api/client";

vi.mock("@/lib/api/auth", () => ({
  me: vi.fn(),
  login: vi.fn(),
  logout: vi.fn(),
  register: vi.fn(),
}));

const authApi = await import("@/lib/api/auth");
const { useAuthStore } = await import("@/lib/stores/auth");

const USER = {
  id: "u1",
  email: "someone@example.com",
  created_at: "2026-01-01T00:00:00Z",
  is_sane_admin: false,
};

beforeEach(() => {
  vi.mocked(authApi.me).mockReset();
  vi.mocked(authApi.logout).mockReset().mockResolvedValue(undefined);
  useAuthStore.setState({ user: null, hydrated: false, loading: false, error: null });
});

describe("auth store — stale sessions (H1)", () => {
  it("hydrates the user on success", async () => {
    vi.mocked(authApi.me).mockResolvedValue(USER);
    await useAuthStore.getState().hydrate();
    const state = useAuthStore.getState();
    expect(state.user).toEqual(USER);
    expect(state.hydrated).toBe(true);
    expect(state.error).toBeNull();
    expect(authApi.logout).not.toHaveBeenCalled();
  });

  it("clears the stale cookie via logout when /me answers 401", async () => {
    vi.mocked(authApi.me).mockRejectedValue(new ApiError(401, "Not authenticated"));
    await useAuthStore.getState().hydrate();
    const state = useAuthStore.getState();
    expect(authApi.logout).toHaveBeenCalledTimes(1);
    expect(state.user).toBeNull();
    expect(state.hydrated).toBe(true);
    // No error, so the shell redirects to /login.
    expect(state.error).toBeNull();
  });

  it("still ends signed out if the cookie-clearing logout call fails", async () => {
    vi.mocked(authApi.me).mockRejectedValue(new ApiError(401, "Not authenticated"));
    vi.mocked(authApi.logout).mockRejectedValue(new TypeError("Failed to fetch"));
    await useAuthStore.getState().hydrate();
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().hydrated).toBe(true);
  });

  it("keeps the session and reports an error on network failures", async () => {
    vi.mocked(authApi.me).mockRejectedValue(new TypeError("Failed to fetch"));
    await useAuthStore.getState().hydrate();
    const state = useAuthStore.getState();
    expect(authApi.logout).not.toHaveBeenCalled();
    expect(state.user).toBeNull();
    expect(state.error).toBe("Couldn't reach the server.");
  });

  it("expires the session when another API call answers 401 mid-use", async () => {
    useAuthStore.setState({ user: USER, hydrated: true });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        new Response(JSON.stringify({ detail: "Not authenticated" }), { status: 401 }),
      ),
    );
    const { api } = await import("@/lib/api/client");
    await expect(api("/api/v1/connections")).rejects.toBeInstanceOf(ApiError);
    await vi.waitFor(() => expect(useAuthStore.getState().user).toBeNull());
    expect(authApi.logout).toHaveBeenCalledTimes(1);
    vi.unstubAllGlobals();
  });
});

describe("auth store — sign out (H4)", () => {
  it("calls the backend logout and clears the user", async () => {
    useAuthStore.setState({ user: USER, hydrated: true });
    await useAuthStore.getState().logout();
    expect(authApi.logout).toHaveBeenCalledTimes(1);
    expect(useAuthStore.getState().user).toBeNull();
    expect(useAuthStore.getState().hydrated).toBe(true);
  });
});
