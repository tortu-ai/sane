"use client";

import type { ReactNode } from "react";

import { DomainRibbon } from "./Domain_Ribbon.js";

export interface ShellFrameProps {
  /**
   * Value of `data-active-module` on the shell root. It picks the module
   * accent cascade in tokens.css (`quarry`, `content`, `ledger`, `settings`,
   * `sane`, or an app's own module id with its own rules).
   */
  activeModule: string;
  /** Value of `data-active-domain` on the shell root. */
  activeDomain?: string;
  /** Left column, spanning the toolbar to the context bar. */
  sidebar: ReactNode;
  /** Header band, row 2. */
  toolbar: ReactNode;
  /** View title band, row 3. Collapses when --subbar-h is 0px. */
  subbar?: ReactNode;
  /** Thin bar above the footer. Collapses when --ctx-h is 0px. */
  contextBar?: ReactNode;
  /** Full-width footer row. */
  footer?: ReactNode;
  /** Fixed-position overlay content (a DetailDrawer), outside the grid. */
  drawer?: ReactNode;
  /** The work area. */
  children: ReactNode;
}

/**
 * Sane's shell layout: a 6-row, 2-column CSS grid (domain ribbon, toolbar,
 * subbar, work area, context bar, footer, with the sidebar beside rows 2-5).
 * Row heights and the sidebar width come from the shell tokens
 * (--ribbon-h, --toolbar-h, --subbar-h, --ctx-h, --footer-h, --sidebar-w).
 *
 * It only lays out what it is given: the app decides what goes in each slot
 * and which module and domain are active.
 */
export function ShellFrame({
  activeModule,
  activeDomain,
  sidebar,
  toolbar,
  subbar,
  contextBar,
  footer,
  drawer,
  children,
}: ShellFrameProps) {
  return (
    <div
      data-active-module={activeModule}
      data-active-domain={activeDomain}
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
      <div style={{ gridArea: "sidebar" }}>{sidebar}</div>

      {/* Row 2: Toolbar */}
      <div style={{ gridArea: "toolbar" }}>{toolbar}</div>

      {/* Row 3: Subbar */}
      <div style={{ gridArea: "subbar" }}>{subbar}</div>

      {/* Row 4: Work area */}
      <main
        style={{ gridArea: "workarea" }}
        className="overflow-y-auto bg-mod-wash p-5"
      >
        {children}
      </main>

      {/* Row 5: Context bar */}
      <div style={{ gridArea: "ctxbar" }}>{contextBar}</div>

      {/* Row 6: Footer (full width) */}
      <div style={{ gridArea: "footer" }}>{footer}</div>

      {/* Drawer (positioned fixed, outside grid) */}
      {drawer}
    </div>
  );
}
