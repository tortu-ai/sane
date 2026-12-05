import { describe, expect, it } from "vitest";

import { resolvePluginForPath } from "@/lib/api/page-view";
import {
  isRenderable,
  loadedPlugins,
  type PluginManifestPublic,
  type PluginSwitchPublic,
} from "@/lib/api/plugins";

function plugin(id: string, switchState?: PluginSwitchPublic): PluginManifestPublic {
  return {
    id,
    name: id,
    version: "0.1.0",
    description: "",
    required_connections: [],
    capabilities: [],
    nav: [],
    fulfills: [
      {
        socket: "core/page-view",
        socket_version: "1",
        compat: "bound",
        target_id: null,
        impl: "x:Y",
        route_prefix: `/${id}`,
      },
    ],
    targets: [],
    status: { state: "loaded", reason: null, error: null },
    switch: switchState,
  };
}

const OFF: PluginSwitchPublic = { on: false, switchable: true, restart_needed: true };
const ON: PluginSwitchPublic = { on: true, switchable: true, restart_needed: false };

describe("plugin switches in the screens", () => {
  it("leaves out a plugin switched off in settings", () => {
    const list = [plugin("mail", OFF), plugin("costs", ON)];
    expect(loadedPlugins(list).map((p) => p.id)).toEqual(["costs"]);
    expect(resolvePluginForPath(list, "/mail/inbox")).toBeNull();
    expect(resolvePluginForPath(list, "/costs")?.id).toBe("costs");
  });

  it("treats a server without switches as on", () => {
    expect(isRenderable(plugin("maps"))).toBe(true);
  });
});
