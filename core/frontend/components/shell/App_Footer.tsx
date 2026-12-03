"use client";

import Link from "next/link";

/**
 * App footer — Sane-owned, static. Product name, version, settings gear.
 */
export function AppFooter() {
  return (
    <footer className="flex items-center border-t border-border bg-background px-4 text-[10px] text-muted-foreground">
      <span>Sane</span>
      <span className="flex-1" />
      <div className="flex items-center gap-3">
        <span>v0.1.0-alpha</span>
        <Link
          href="/settings"
          className="text-sm text-muted-foreground transition-colors hover:text-foreground"
          title="Settings"
          aria-label="Settings"
        >
          <span aria-hidden="true">⚙</span>
        </Link>
      </div>
    </footer>
  );
}
