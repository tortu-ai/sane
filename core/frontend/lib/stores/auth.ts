/**
 * Global auth store.
 *
 * Holds the currently-authenticated user and hydration status. Components
 * subscribe to just the slice they need to avoid re-renders on unrelated
 * state changes.
 *
 * The source of truth is always the backend — this store is a cache that
 * mirrors the last successful /me response. Any mutation (login, logout)
 * updates both the backend and this store.
 */

import { create } from "zustand";

import { login as apiLogin, logout as apiLogout, me as apiMe } from "@/lib/api/auth";
import type { LoginInput, RegisterInput, SignInResult, UserPublic } from "@/lib/api/auth";
import { register as apiRegister } from "@/lib/api/auth";
import { ApiError, setTwoStepSetupHandler, setUnauthorizedHandler } from "@/lib/api/client";
import { isTwoStepChallenge, TWO_STEP_SETUP_PATH } from "@/lib/auth/two-step";

interface AuthState {
  user: UserPublic | null;
  /** True once we've checked the server at least once this session. */
  hydrated: boolean;
  /** True while a login/register/logout/hydrate request is in flight. */
  loading: boolean;
  /**
   * Set when hydration failed for a reason other than a rejected session
   * (backend down, network error). The shell shows a retry instead of
   * sending the user to /login.
   */
  error: string | null;

  hydrate: () => Promise<void>;
  /**
   * The backend rejected the session (401). Ask it to clear the httpOnly
   * cookie, which the browser can't do itself, then drop the cached user so
   * the shell redirects to /login.
   */
  expireSession: () => Promise<void>;
  /**
   * Password sign-in. Resolves to the user, or to a two-step challenge when
   * the account has two-step on: the caller sends the person to
   * `/login/two-step`, and no user is stored until that step is done.
   */
  login: (input: LoginInput) => Promise<SignInResult>;
  register: (input: RegisterInput) => Promise<UserPublic>;
  logout: () => Promise<void>;
}

async function clearSessionCookie(): Promise<void> {
  try {
    await apiLogout();
  } catch {
    // Best effort: the session is already invalid server-side.
  }
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  hydrated: false,
  loading: false,
  error: null,

  hydrate: async () => {
    set({ loading: true, error: null });
    try {
      const user = await apiMe();
      set({ user, hydrated: true, loading: false });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        await clearSessionCookie();
        set({ user: null, hydrated: true, loading: false });
        return;
      }
      const message =
        err instanceof ApiError ? err.detail : "Couldn't reach the server.";
      set({ user: null, hydrated: true, loading: false, error: message });
    }
  },

  expireSession: async () => {
    await clearSessionCookie();
    set({ user: null, hydrated: true, loading: false, error: null });
  },

  login: async (input) => {
    set({ loading: true });
    try {
      const result = await apiLogin(input);
      if (isTwoStepChallenge(result)) {
        set({ user: null, loading: false });
      } else {
        set({ user: result, hydrated: true, loading: false, error: null });
      }
      return result;
    } catch (err) {
      set({ loading: false });
      throw err;
    }
  },

  register: async (input) => {
    set({ loading: true });
    try {
      const user = await apiRegister(input);
      set({ user, hydrated: true, loading: false, error: null });
      return user;
    } catch (err) {
      set({ loading: false });
      throw err;
    }
  },

  logout: async () => {
    set({ loading: true });
    try {
      await apiLogout();
    } finally {
      set({ user: null, hydrated: true, loading: false, error: null });
    }
  },
}));

// A 401 from any non-auth API call means the session expired mid-use.
setUnauthorizedHandler(() => {
  if (useAuthStore.getState().user) {
    void useAuthStore.getState().expireSession();
  }
});

// An admin-only route refused an admin without two-step: go turn it on.
setTwoStepSetupHandler(() => {
  if (typeof window === "undefined") return;
  if (window.location.pathname === "/account") {
    window.location.hash = "two-step";
    return;
  }
  window.location.assign(TWO_STEP_SETUP_PATH);
});
