"use client";

import { useCallback, useEffect, useId, type ReactNode } from "react";

export interface DetailDrawerProps {
  /** Whether the drawer is on screen. */
  open: boolean;
  /** Called on Escape, on the overlay and on the close button. */
  onClose: () => void;
  /** Heading of the drawer (it also names the dialog). */
  title?: ReactNode;
  children?: ReactNode;
}

/**
 * Detail drawer — slideout panel from the right edge.
 * The app owns the open state and the content (core binds it to its shell
 * store; see core/frontend/components/shell/Detail_Drawer.tsx).
 */
export function DetailDrawer({
  open,
  onClose,
  title = "Detail",
  children,
}: DetailDrawerProps) {
  const titleId = useId();

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      if (e.key === "Escape" && open) onClose();
    },
    [open, onClose]
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  return (
    <>
      {/* Overlay */}
      {open && (
        <div
          className="fixed inset-0 z-40 bg-black/50"
          onClick={onClose}
        />
      )}
      {/* Drawer. Closed, it sits off-screen; `inert` keeps it out of the tab
          order and the accessibility tree so focus can't land somewhere the
          user can't see. */}
      <div
        role="dialog"
        aria-modal={open ? true : undefined}
        aria-labelledby={titleId}
        inert={!open}
        className={`fixed right-0 top-0 z-50 flex h-full w-[500px] flex-col border-l border-border bg-surface-1 transition-transform duration-250 ${
          open ? "translate-x-0" : "translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-border px-5 py-3.5">
          <h2 id={titleId} className="text-[15px] font-semibold">
            {title}
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="text-base text-muted-foreground hover:text-foreground"
          >
            <span aria-hidden="true">&times;</span>
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </>
  );
}
