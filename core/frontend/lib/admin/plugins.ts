// SPDX-License-Identifier: Apache-2.0
/**
 * What the admin plugins page says about a plugin's switch.
 *
 * A switch works at once, but Python can't unload code: a plugin switched
 * off keeps its code loaded, and one switched on that wasn't loaded when the
 * server started waits for a restart. The notice key is
 * `sane.admin.plugins.notices.<key>`.
 */
import type { AdminPlugin } from "@/lib/api/admin";

export type PluginNotice = "offLoaded" | "onNotLoaded";

export function pluginNotice(plugin: Pick<AdminPlugin, "on" | "restart_required">): PluginNotice | null {
  if (!plugin.restart_required) return null;
  return plugin.on ? "onNotLoaded" : "offLoaded";
}

/** The plugins that change when the server restarts. */
export function waitingForRestart<T extends Pick<AdminPlugin, "restart_required">>(items: T[]): T[] {
  return items.filter((p) => p.restart_required);
}
