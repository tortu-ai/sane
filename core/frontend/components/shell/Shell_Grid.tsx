"use client";

import { ShellFrame } from "@tortu-ai/sane-ui/shell";

import { useActiveModule } from "@/lib/hooks/Use_Active_Module";
import { useShellStore } from "@/lib/stores/Shell";
import { Sidebar } from "./Sidebar";
import { Toolbar } from "./Toolbar";
import { Subbar } from "./Subbar";
import { ContextBar } from "./Context_Bar";
import { AppFooter } from "./App_Footer";
import { DetailDrawer } from "./Detail_Drawer";

/**
 * Top-level shell grid. Fills the shared ShellFrame layout from
 * @tortu-ai/sane-ui (6 rows, 2 columns) with core's own bars and sets the
 * data-active-module attribute that cascades module accent colors.
 */
export function ShellGrid({ children }: { children: React.ReactNode }) {
  const { moduleId, isShellPage } = useActiveModule();
  const activeDomainId = useShellStore((s) => s.activeDomainId);

  const activeModuleAttr = moduleId ?? (isShellPage ? "settings" : "sane");

  return (
    <ShellFrame
      activeModule={activeModuleAttr}
      activeDomain={activeDomainId}
      sidebar={<Sidebar />}
      toolbar={<Toolbar />}
      subbar={<Subbar />}
      contextBar={<ContextBar />}
      footer={<AppFooter />}
      drawer={<DetailDrawer />}
    >
      {children}
    </ShellFrame>
  );
}
