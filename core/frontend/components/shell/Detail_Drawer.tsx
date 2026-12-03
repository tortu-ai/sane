"use client";

import { useEffect, useCallback } from "react";
import { useShellStore } from "@/lib/stores/Shell";

/**
 * Detail drawer — slideout panel from the right edge.
 * Content is injected via the shell store's openDrawer() action.
 */
export function DetailDrawer() {
  const drawerOpen = useShellStore((s) => s.drawerOpen);
  const drawerContent = useShellStore((s) => s.drawerContent);
  const closeDrawer = useShellStore((s) => s.closeDrawer);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === "Escape" && drawerOpen) closeDrawer();
    },
    [drawerOpen, closeDrawer]
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  return (
    <>
      {/* Overlay */}
      {drawerOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50"
          onClick={closeDrawer}
        />
      )}
      {/* Drawer */}
      <div
        className={`fixed right-0 top-0 z-50 flex h-full w-[500px] flex-col border-l border-border bg-surface-1 transition-transform duration-250 ${
          drawerOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h3 className="text-[15px] font-semibold">Detail</h3>
          <button
            type="button"
            onClick={closeDrawer}
            className="text-base text-muted-foreground hover:text-foreground"
          >
            &times;
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{drawerContent}</div>
      </div>
    </>
  );
}
