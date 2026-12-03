"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@tortu-ai/sane-ui/ui/button";
import { ShellGrid } from "@/components/shell/Shell_Grid";
import { useAuthStore } from "@/lib/stores/auth";

/**
 * Authenticated shell frame shared by the (app) and (plugins) route groups.
 *
 * Middleware only checks that a session cookie exists; the backend decides
 * whether it is valid. Hydration calls /me:
 *   - a user comes back: render the shell;
 *   - 401: the store has already asked the backend to clear the stale
 *     cookie, so we replace the route with /login (no redirect loop);
 *   - any other failure (backend down, network): show a retry instead of
 *     signing the user out.
 */
export function AuthedShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const hydrate = useAuthStore((s) => s.hydrate);
  const hydrated = useAuthStore((s) => s.hydrated);
  const loading = useAuthStore((s) => s.loading);
  const user = useAuthStore((s) => s.user);
  const error = useAuthStore((s) => s.error);

  useEffect(() => {
    if (!hydrated) {
      void hydrate();
    }
  }, [hydrated, hydrate]);

  useEffect(() => {
    if (hydrated && !user && !error) {
      router.replace("/login");
    }
  }, [hydrated, user, error, router]);

  if (hydrated && !user && error) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-surface-0">
        <div className="text-sm text-muted-foreground" role="alert">
          {error}
        </div>
        <Button variant="outline" size="sm" disabled={loading} onClick={() => void hydrate()}>
          Try again
        </Button>
      </div>
    );
  }

  if (!hydrated || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-surface-0">
        <div className="text-sm text-muted-foreground">Loading…</div>
      </div>
    );
  }

  return <ShellGrid>{children}</ShellGrid>;
}
