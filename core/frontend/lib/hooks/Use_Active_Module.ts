"use client";

import { usePathname } from "next/navigation";
import { MODULE_MAP } from "@/lib/modules/Registry";
import type { SaneModule } from "@/lib/modules/Types";

interface ActiveModuleResult {
  /** The module ID derived from the URL, or null if on a non-module page. */
  moduleId: string | null;
  /** The view segment within the module (e.g., "jobs", "library"), or "overview". */
  viewId: string;
  /** The full module definition, or null. */
  module: SaneModule | null;
  /** True if the current page is the Sane Dashboard (no module active). */
  isDashboard: boolean;
  /** True if on settings, account or admin (pinned entries, not modules). */
  isShellPage: boolean;
  /** True on the admin pages (/admin/...). */
  isAdminPage: boolean;
}

/**
 * Derives the active module and view from the current URL pathname.
 *
 * This is the source of truth for which module is active — the shell store
 * does NOT hold this state. Navigation is done via next/link or router.push,
 * and this hook reactively provides the current module context.
 *
 * Route mapping:
 *   /dashboard         → isDashboard=true, moduleId=null
 *   /quarry            → moduleId="quarry", viewId="overview"
 *   /quarry/jobs       → moduleId="quarry", viewId="jobs"
 *   /quarry/library    → moduleId="quarry", viewId="library"
 *   /settings          → isShellPage=true, moduleId=null
 *   /account           → isShellPage=true, moduleId=null
 *   /admin/users       → isShellPage=true, isAdminPage=true, moduleId=null
 */
export function useActiveModule(): ActiveModuleResult {
  const pathname = usePathname();
  const segments = pathname.split("/").filter(Boolean);

  const firstSegment = segments[0] ?? "dashboard";
  const secondSegment = segments[1] ?? "overview";

  const isDashboard = firstSegment === "dashboard" || segments.length === 0;
  const isAdminPage = firstSegment === "admin";
  const isShellPage =
    firstSegment === "settings" || firstSegment === "account" || isAdminPage;

  // Avoid the local variable name ``module`` — Next.js's lint rule
  // @next/next/no-assign-module-variable forbids it because ``module`` is
  // the CommonJS module reference in a transpiled browser bundle and
  // shadowing it breaks tree-shaking.
  const activeModule = MODULE_MAP[firstSegment] ?? null;
  const moduleId = activeModule?.id ?? null;
  const viewId = activeModule ? secondSegment : "overview";

  return {
    moduleId,
    viewId,
    module: activeModule,
    isDashboard,
    isShellPage,
    isAdminPage,
  };
}
