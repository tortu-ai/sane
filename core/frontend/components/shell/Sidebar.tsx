"use client";

import { DomainSelector } from "./Domain_Selector";
import { GroupSwitcher } from "./Group_Switcher";
import { ModuleAccordion } from "./Module_Accordion";
import { SidebarUser } from "./Sidebar_User";

/**
 * Full sidebar: domain selector and group switcher at top, module accordion
 * in middle, user identity pinned at bottom.
 */
export function Sidebar() {
  return (
    <aside aria-label="Sidebar" className="flex flex-col overflow-y-auto border-r border-border bg-background">
      <DomainSelector />
      <GroupSwitcher />
      <ModuleAccordion />
      <SidebarUser />
    </aside>
  );
}
