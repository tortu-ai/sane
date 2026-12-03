"use client";

import { AuthedShell } from "@/components/shell/Authed_Shell";

/**
 * Authenticated shell.
 *
 * Middleware has already bounced cookie-less traffic to /login. AuthedShell
 * hydrates the user store, sends a rejected (stale) session to /login with
 * the cookie cleared, and renders the shell grid frame.
 */
export default function AppLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return <AuthedShell>{children}</AuthedShell>;
}
