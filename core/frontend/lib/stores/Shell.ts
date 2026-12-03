/**
 * Shell state store.
 *
 * Holds client-only UI state for the shell frame. Route-derived state
 * (active module, active view) is NOT stored here — it's derived from
 * usePathname() via the Use_Active_Module hook.
 *
 * This store only manages state with no URL representation:
 * sidebar accordion expansion, drawer visibility, and domain selection.
 */

import { create } from "zustand";
import type { ReactNode } from "react";

import { DOMAINS } from "@/lib/modules/Registry";

interface ShellState {
  /** Currently selected work domain. */
  activeDomainId: string;
  /** Set of module IDs whose sidebar sections are expanded. */
  expandedModuleIds: Set<string>;
  /** Whether the detail drawer is open. */
  drawerOpen: boolean;
  /** Content rendered inside the detail drawer. */
  drawerContent: ReactNode | null;

  setDomain: (domainId: string) => void;
  toggleModuleExpansion: (moduleId: string) => void;
  expandModule: (moduleId: string) => void;
  collapseModule: (moduleId: string) => void;
  openDrawer: (content: ReactNode) => void;
  closeDrawer: () => void;
}

export const useShellStore = create<ShellState>((set) => ({
  activeDomainId: DOMAINS[0]?.id ?? "work",
  expandedModuleIds: new Set<string>(),
  drawerOpen: false,
  drawerContent: null,

  setDomain: (domainId) =>
    set({ activeDomainId: domainId, expandedModuleIds: new Set() }),

  toggleModuleExpansion: (moduleId) =>
    set((state) => {
      const next = new Set(state.expandedModuleIds);
      if (next.has(moduleId)) {
        next.delete(moduleId);
      } else {
        next.add(moduleId);
      }
      return { expandedModuleIds: next };
    }),

  expandModule: (moduleId) =>
    set((state) => {
      if (state.expandedModuleIds.has(moduleId)) return state;
      const next = new Set(state.expandedModuleIds);
      next.add(moduleId);
      return { expandedModuleIds: next };
    }),

  collapseModule: (moduleId) =>
    set((state) => {
      if (!state.expandedModuleIds.has(moduleId)) return state;
      const next = new Set(state.expandedModuleIds);
      next.delete(moduleId);
      return { expandedModuleIds: next };
    }),

  openDrawer: (content) => set({ drawerOpen: true, drawerContent: content }),

  closeDrawer: () => set({ drawerOpen: false, drawerContent: null }),
}));
