"use client";

import { useActiveModule } from "@/lib/hooks/Use_Active_Module";
import { useShellStore } from "@/lib/stores/Shell";
import { DomainRibbon } from "./Domain_Ribbon";
import { Sidebar } from "./Sidebar";
import { Toolbar } from "./Toolbar";
import { Subbar } from "./Subbar";
import { ContextBar } from "./Context_Bar";
import { AppFooter } from "./App_Footer";
import { DetailDrawer } from "./Detail_Drawer";

/**
 * Top-level shell grid. Establishes the 6-row, 2-column CSS Grid layout
 * and sets the data-active-module attribute that cascades module accent colors.
 */
export function ShellGrid({ children }: { children: React.ReactNode }) {
  const { moduleId, isShellPage } = useActiveModule();
  const activeDomainId = useShellStore((s) => s.activeDomainId);

  const activeModuleAttr = moduleId ?? (isShellPage ? "settings" : "sane");

  return (
    <div
      data-active-module={activeModuleAttr}
      data-active-domain={activeDomainId}
      className="grid h-screen"
      style={{
        gridTemplateColumns: "var(--sidebar-w) 1fr",
        gridTemplateRows:
          "var(--ribbon-h) var(--toolbar-h) var(--subbar-h) 1fr var(--ctx-h) var(--footer-h)",
        gridTemplateAreas: `
          "ribbon  ribbon"
          "sidebar toolbar"
          "sidebar subbar"
          "sidebar workarea"
          "sidebar ctxbar"
          "footer  footer"
        `,
      }}
    >
      {/* Row 1: Domain ribbon (full width) */}
      <div style={{ gridArea: "ribbon" }}>
        <DomainRibbon />
      </div>

      {/* Sidebar (spans rows 2-5) */}
      <div style={{ gridArea: "sidebar" }}>
        <Sidebar />
      </div>

      {/* Row 2: Toolbar */}
      <div style={{ gridArea: "toolbar" }}>
        <Toolbar />
      </div>

      {/* Row 3: Subbar */}
      <div style={{ gridArea: "subbar" }}>
        <Subbar />
      </div>

      {/* Row 4: Work area */}
      <main
        style={{ gridArea: "workarea" }}
        className="overflow-y-auto bg-mod-wash p-5"
      >
        {children}
      </main>

      {/* Row 5: Context bar */}
      <div style={{ gridArea: "ctxbar" }}>
        <ContextBar />
      </div>

      {/* Row 6: Footer (full width) */}
      <div style={{ gridArea: "footer" }}>
        <AppFooter />
      </div>

      {/* Drawer (positioned fixed, outside grid) */}
      <DetailDrawer />
    </div>
  );
}
