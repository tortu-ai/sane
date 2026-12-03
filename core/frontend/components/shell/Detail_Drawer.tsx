"use client";

import { useEffect, useCallback, useId } from "react";
import { useShellStore } from "@/lib/stores/Shell";

/**
 * Detail drawer — slideout panel from the right edge.
 * Content is injected via the shell store's openDrawer() action.
 */
export function DetailDrawer() {
  const drawerOpen = useShellStore((s) => s.drawerOpen);
  const drawerContent = useShellStore((s) => s.drawerContent);
  const closeDrawer = useShellStore((s) => s.closeDrawer);
  const titleId = useId();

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
      {/* Drawer. Closed, it sits off-screen; `inert` keeps it out of the tab
          order and the accessibility tree so focus can't land somewhere the
          user can't see. */}
      <div
        role="dialog"
        aria-modal={drawerOpen ? true : undefined}
        aria-labelledby={titleId}
        inert={!drawerOpen}
        className={`fixed right-0 top-0 z-50 flex h-full w-[500px] flex-col border-l border-border bg-surface-1 transition-transform duration-250 ${
          drawerOpen ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id={titleId} className="text-[15px] font-semibold">
            Detail
          </h2>
          <button
            type="button"
            onClick={closeDrawer}
            aria-label="Close"
            className="text-base text-muted-foreground hover:text-foreground"
          >
            <span aria-hidden="true">&times;</span>
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{drawerContent}</div>
      </div>
    </>
  );
}
