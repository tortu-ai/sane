"use client";

import { usePathname } from "next/navigation";
import { useActiveModule } from "@/lib/hooks/Use_Active_Module";

/**
 * Subbar — Row 2 of the header area.
 * Shows the current view title within the active module, or the sub-label
 * for shell pages ("Account" on /account, "System" on /settings).
 *
 * Collapses to 0 height on the Sane dashboard via the --subbar-h CSS var so
 * the landing page reads straight from toolbar to work area (see globals.css).
 */
export function Subbar() {
  const { module, viewId, isDashboard, isShellPage } = useActiveModule();
  const pathname = usePathname();

  let title = "";
  if (isDashboard) {
    title = "";
  } else if (module) {
    title = module.subbarConfig[viewId]?.title ?? viewId;
  } else if (isShellPage) {
    if (pathname.startsWith("/account")) title = "Account";
    else if (pathname.startsWith("/settings")) title = "System";
    else if (pathname.startsWith("/admin/users")) title = "Users";
    else if (pathname.startsWith("/admin/members")) title = "Members";
    else if (pathname.startsWith("/admin/audit")) title = "Audit log";
    else if (pathname.startsWith("/admin/keys")) title = "Service keys";
    else if (pathname.startsWith("/admin")) title = "Admin";
  }

  return (
    <div className="flex h-full items-center border-b border-border bg-mod-wash-deep px-4">
      {title && (
        <span className="mr-auto text-sm font-medium">{title}</span>
      )}
    </div>
  );
}
