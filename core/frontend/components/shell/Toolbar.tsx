"use client";

import { useActiveModule } from "@/lib/hooks/Use_Active_Module";

/**
 * Toolbar — Row 1 of the header area.
 * Renders the module name (colored by the active accent) or the label for
 * non-module shell pages (Settings, Account, Dashboard → "Sane").
 *
 * Background uses `bg-mod-wash-deep` so the top of the work area reads as a
 * distinct header band — medium-charcoal on shell pages, module-tinted on
 * module pages. Keeps the title visibly separate from the work area below.
 */
export function Toolbar() {
  const { module, isDashboard, isShellPage, isAdminPage } = useActiveModule();

  let label = "Sane";
  if (module) {
    label = module.name;
  } else if (isAdminPage) {
    label = "Admin";
  } else if (isShellPage) {
    label = "Settings";
  } else if (!isDashboard) {
    label = "Sane";
  }

  return (
    <header className="flex h-full items-center gap-3 border-b border-border bg-mod-wash-deep px-4">
      <span
        className={`text-base font-semibold tracking-tight ${
          module ? "text-mod-active" : "text-foreground"
        }`}
      >
        {label}
      </span>
      <div className="flex-1" />
    </header>
  );
}
