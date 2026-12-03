"use client";

import { useEffect, useId, useState } from "react";
import { useAuthStore } from "@/lib/stores/auth";
import { ThemeToggle } from "@/components/Theme_Toggle";

/**
 * User account / settings page.
 *
 * Houses personal preferences including profile avatar and appearance.
 * Platform-level settings (modules, connections, security) live on /settings.
 */
export default function AccountPage() {
  const user = useAuthStore((s) => s.user);
  const gravatarUrl = useGravatarUrl(user?.email);
  // Track the gravatarUrl that ``avatarOk`` corresponds to. When the URL
  // changes (because email changed), reset ok-state during render — this
  // is the React-recommended "derived state during render" pattern and
  // avoids the react-hooks/set-state-in-effect lint flag we'd get from
  // doing the reset inside a useEffect.
  const [avatarOk, setAvatarOk] = useState(true);
  const [previousGravatarUrl, setPreviousGravatarUrl] = useState(gravatarUrl);
  if (previousGravatarUrl !== gravatarUrl) {
    setPreviousGravatarUrl(gravatarUrl);
    setAvatarOk(true);
  }
  const initial = (user?.email ?? "?").charAt(0).toUpperCase();
  const emailId = useId();
  const emailHintId = useId();
  const colorModeId = useId();

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Account</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Personal settings and preferences.
        </p>
      </div>

      {/* Profile */}
      <section className="rounded-xl bg-card p-6 ring-1 ring-foreground/10">
        <h2 className="text-base font-semibold">Profile</h2>
        <p className="mb-4 text-xs text-muted-foreground">
          Your identity within Sane.
        </p>

        <div className="mb-6 flex items-center gap-4">
          <div className="flex h-20 w-20 flex-shrink-0 items-center justify-center overflow-hidden rounded-full bg-primary text-2xl font-semibold text-primary-foreground ring-1 ring-foreground/10">
            {gravatarUrl && avatarOk ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={gravatarUrl}
                alt="Profile avatar"
                className="h-full w-full object-cover"
                onError={() => setAvatarOk(false)}
              />
            ) : (
              <span>{initial}</span>
            )}
          </div>
          <div className="flex-1">
            <button
              type="button"
              disabled
              title="Avatar upload is coming with the profile backend."
              className="rounded-md border border-input bg-surface-2 px-3 py-1.5 text-xs font-medium text-muted-foreground opacity-60"
            >
              Change avatar
            </button>
            <p className="mt-2 text-xs text-muted-foreground">
              Showing your Gravatar by default. Upload comes next.
            </p>
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <label htmlFor={emailId} className="mb-1 block text-xs font-medium">
              Email
            </label>
            <input
              id={emailId}
              aria-describedby={emailHintId}
              type="email"
              readOnly
              value={user?.email ?? ""}
              className="w-full rounded-md border border-input bg-surface-2 px-3 py-2 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />
            <p id={emailHintId} className="mt-1 text-xs text-muted-foreground">
              Used for login and notifications.
            </p>
          </div>
        </div>
      </section>

      {/* Appearance */}
      <section className="rounded-xl bg-card p-6 ring-1 ring-foreground/10">
        <h2 className="text-base font-semibold">Appearance</h2>
        <p className="mb-4 text-xs text-muted-foreground">
          Choose how Sane looks for you.
        </p>
        <div className="space-y-4">
          <div>
            {/* Names the toggle's button group (not a form control). */}
            <div id={colorModeId} className="mb-2 block text-xs font-medium">
              Color Mode
            </div>
            <ThemeToggle labelledBy={colorModeId} />
            <p className="mt-2 text-xs text-muted-foreground">
              System follows your OS preference.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}

/**
 * Compute a Gravatar URL from the user's email (SHA-256 of trimmed/lowercased
 * address). `d=404` makes Gravatar return HTTP 404 when no avatar is registered,
 * which lets the caller fall back to the initial-based placeholder.
 */
function useGravatarUrl(email: string | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);

  // The setState calls below ARE legitimate inside this effect:
  //   1. setUrl(null) is the early-return path for "no email"
  //   2. setUrl(`https://...`) inside the async IIFE is the canonical
  //      "I did async work, here is the result" pattern that
  //      useSyncExternalStore can't replace (the work happens in the effect,
  //      not in an external store with a snapshot getter).
  // Suppressing the lint rule for the whole effect body is intentional.
  // (react-hooks/set-state-in-effect is a Next 16 / react-hooks@6 rule not
  // present in the pinned Next 15 / react-hooks@5 toolchain — no directive
  // needed here.)
  useEffect(() => {
    if (!email) {
      setUrl(null);
      return;
    }
    let cancelled = false;
    const normalized = email.trim().toLowerCase();
    (async () => {
      const bytes = new TextEncoder().encode(normalized);
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const hex = Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
      if (!cancelled) {
        setUrl(`https://www.gravatar.com/avatar/${hex}?d=404&s=200`);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [email]);

  return url;
}
