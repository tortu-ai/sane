"use client";

import { DetailDrawer as Drawer } from "@tortu-ai/sane-ui/shell";

import { useShellStore } from "@/lib/stores/Shell";

/**
 * Detail drawer — slideout panel from the right edge.
 * Content is injected via the shell store's openDrawer() action; the panel
 * itself is the shared DetailDrawer from @tortu-ai/sane-ui.
 */
export function DetailDrawer() {
  const drawerOpen = useShellStore((s) => s.drawerOpen);
  const drawerContent = useShellStore((s) => s.drawerContent);
  const closeDrawer = useShellStore((s) => s.closeDrawer);

  return (
    <Drawer open={drawerOpen} onClose={closeDrawer}>
      {drawerContent}
    </Drawer>
  );
}
