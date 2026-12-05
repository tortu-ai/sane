/**
 * Plugins API client — mirrors backend/app/plugins/router.py.
 *
 * GET /api/v1/plugins lists EVERY discovered plugin — loaded, failed,
 * skipped, and incompatible (feature 002). Anything rendering nav/sidebar
 * entries MUST filter on `status.state === "loaded"`; use
 * `listLoadedPlugins()` (or `loadedPlugins()` on an already-fetched list)
 * rather than iterating the raw response. A plugin switched off in settings
 * (`switch.on === false`) is left out too: its routes already answer 404
 * `plugin_off`, even while its code stays loaded until a restart.
 */

import { api } from "./client";

export interface PluginNavItemPublic {
  label: string;
  path: string;
  icon: string | null;
}

export type SocketBindingCompat = "bound" | "incompatible" | "invalid";

export interface SocketBindingPublic {
  socket: string;
  socket_version: string;
  compat: SocketBindingCompat;
  target_id: string | null;
  /** `module:Class` reference string — pure data, never a live object. */
  impl: string;
  /**
   * Path prefix a ROUTED (core/page-view) binding owns; null for
   * FANOUT/SINGLETON bindings (feature 006). Used by the catch-all route to
   * resolve which plugin owns a path.
   */
  route_prefix: string | null;
}

export interface TargetDescriptorPublic {
  id: string;
  label: string;
  modality: string;
  maturity: string;
  value_prop: string;
  connection_types: string[];
}

export type PluginState = "loaded" | "failed" | "skipped" | "incompatible";

export interface PluginStatusPublic {
  state: PluginState;
  reason: string | null;
  error: string | null;
}

/**
 * A plugin's on/off switch (admin settings). `restart_needed`: the switch
 * changed but the code loads or unloads only at the next restart.
 */
export interface PluginSwitchPublic {
  on: boolean;
  /** False for plugins built into sane-core. */
  switchable: boolean;
  restart_needed: boolean;
}

export interface PluginManifestPublic {
  id: string;
  name: string;
  version: string;
  description: string;
  required_connections: string[];
  /** Deprecated (removal at 1.0): prefer `fulfills` / `targets`. */
  capabilities: string[];
  nav: PluginNavItemPublic[];
  fulfills: SocketBindingPublic[];
  targets: TargetDescriptorPublic[];
  status: PluginStatusPublic;
  /** Absent from servers before the switch existed: treat as on. */
  switch?: PluginSwitchPublic;
}

/** Whether a plugin is loaded and not switched off in settings. */
export function isRenderable(plugin: PluginManifestPublic): boolean {
  return plugin.status.state === "loaded" && plugin.switch?.on !== false;
}

/** Every discovered plugin, including failed/skipped/incompatible rows. */
export function listPlugins(): Promise<PluginManifestPublic[]> {
  return api<PluginManifestPublic[]>("/api/v1/plugins");
}

/** Filter an already-fetched listing to renderable (loaded) plugins. */
export function loadedPlugins(
  plugins: PluginManifestPublic[],
): PluginManifestPublic[] {
  return plugins.filter(isRenderable);
}

/** Only plugins safe to render in nav/sidebar: `status.state === "loaded"`. */
export async function listLoadedPlugins(): Promise<PluginManifestPublic[]> {
  return loadedPlugins(await listPlugins());
}
