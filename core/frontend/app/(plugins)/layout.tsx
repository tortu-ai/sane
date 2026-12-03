"use client";

import { AuthedShell } from "@/components/shell/Authed_Shell";

/**
 * Authenticated shell for out-of-tree plugin pages (feature 006).
 *
 * A sibling of the (app) group, sharing the same shell frame + auth hydration
 * so a plugin-delivered page looks and behaves exactly like a built-in one
 * (same theme tokens, same sidebar). The catch-all [...slug] route below only
 * renders for paths a plugin's route_prefix claims; everything else falls
 * through to normal not-found handling.
 */
export default function PluginsLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AuthedShell>{children}</AuthedShell>;
}
