"use client";

import { useActiveModule } from "@/lib/hooks/Use_Active_Module";

/**
 * Context bar — thin module-owned bar above the footer.
 * Shows module:view breadcrumb when inside a module. Shares the same
 * medium-charcoal / module-tinted bg as the toolbar + subbar so the three
 * bars visually frame the work area.
 *
 * Collapses to 0 height on the Sane dashboard (see globals.css).
 */
export function ContextBar() {
  const { module, viewId, isDashboard } = useActiveModule();

  let text = "";
  if (module) {
    const viewLabel = module.subbarConfig[viewId]?.title ?? viewId;
    text = `${module.name}: ${viewLabel}`;
  }

  return (
    <div className="flex h-full items-center border-t border-border bg-mod-wash-deep px-4 text-[11px] text-muted-foreground">
      <span>{isDashboard ? "" : text}</span>
    </div>
  );
}
