"use client";

import { DomainSelector } from "./Domain_Selector";
import { ModuleAccordion } from "./Module_Accordion";
import { SidebarUser } from "./Sidebar_User";

/**
 * Full sidebar: domain selector at top, module accordion in middle,
 * user identity pinned at bottom.
 */
export function Sidebar() {
  return (
    <aside className="flex flex-col overflow-y-auto border-r border-border bg-background">
      <DomainSelector />
      <ModuleAccordion />
      <SidebarUser />
    </aside>
  );
}
