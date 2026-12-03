"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";

import { useShellStore } from "@/lib/stores/Shell";
import { useActiveModule } from "@/lib/hooks/Use_Active_Module";
import { MODULES, DOMAIN_MAP } from "@/lib/modules/Registry";

/**
 * Module accordion in the sidebar. Renders each module as a collapsible
 * section. Clicking the module header navigates to the module overview
 * and expands the nav. Active module gets a left border accent.
 */
export function ModuleAccordion() {
  const router = useRouter();
  const { moduleId: activeModuleId, viewId: activeViewId } = useActiveModule();
  const activeDomainId = useShellStore((s) => s.activeDomainId);
  const expandedIds = useShellStore((s) => s.expandedModuleIds);
  const toggleExpansion = useShellStore((s) => s.toggleModuleExpansion);
  const expandModule = useShellStore((s) => s.expandModule);

  const domain = DOMAIN_MAP[activeDomainId];
  const domainModuleIds = domain?.moduleIds ?? [];
  const visibleModules = MODULES.filter((m) => domainModuleIds.includes(m.id));

  const handleNameClick = (moduleId: string) => {
    expandModule(moduleId);
    router.push(`/${moduleId}`);
  };

  return (
    <nav aria-label="Modules" className="flex-1 overflow-y-auto py-1">
      {visibleModules.map((mod) => {
        const isActive = mod.id === activeModuleId;
        const isExpanded = expandedIds.has(mod.id);

        return (
          <div key={mod.id}>
            {/* Module header: name navigates + expands; chevron toggles. */}
            <div
              className={`flex w-full items-stretch text-[13px] font-semibold transition-colors ${
                isActive
                  ? "border-l-[3px] border-l-mod-active text-mod-active bg-mod-wash-deep"
                  : "border-l-[3px] border-l-transparent hover:bg-surface-1"
              }`}
            >
              <button
                type="button"
                onClick={() => handleNameClick(mod.id)}
                className="flex flex-1 items-center px-3 py-2 text-left"
              >
                <span>{mod.name}</span>
              </button>
              <button
                type="button"
                onClick={() => toggleExpansion(mod.id)}
                aria-label={isExpanded ? `Collapse ${mod.name}` : `Expand ${mod.name}`}
                aria-expanded={isExpanded}
                className="flex items-center px-3 text-[10px] text-muted-foreground hover:text-foreground"
              >
                <span
                  aria-hidden="true"
                  className={`transition-transform ${isExpanded ? "rotate-90" : ""}`}
                >
                  ▶
                </span>
              </button>
            </div>

            {/* Nav items (when expanded) */}
            {isExpanded && (
              <div>
                {mod.navItems.map((item) => {
                  const isItemActive =
                    isActive && activeViewId === item.viewId;
                  return (
                    <div key={item.viewId}>
                      <Link
                        href={item.href}
                        aria-current={isItemActive ? "page" : undefined}
                        className={`block py-1 pl-7 pr-3 text-xs transition-colors ${
                          isItemActive
                            ? "bg-mod-wash font-medium text-mod-active"
                            : "text-muted-foreground hover:bg-surface-1 hover:text-foreground"
                        }`}
                      >
                        {item.label}
                      </Link>
                      {item.actions?.map((action) => (
                        <Link
                          key={action.label}
                          href={action.href}
                          className="block py-0.5 pl-10 pr-3 text-[11px] text-muted-foreground hover:bg-surface-1 hover:text-foreground"
                        >
                          {action.label}
                        </Link>
                      ))}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        );
      })}
    </nav>
  );
}
