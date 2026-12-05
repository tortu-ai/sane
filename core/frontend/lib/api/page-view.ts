/**
 * core/page-view API client — mirrors backend PageSchemaPublic
 * (app/plugins/schemas.py) and GET /api/v1/plugins/{id}/page (feature 006).
 *
 * The wire shape is a versioned tree of typed blocks. The substrate renders
 * it with <SchemaRenderer> using only substrate-owned components — plugin
 * code never reaches the browser (ADR_S0016 §5).
 */

import { api } from "./client";
import { isRenderable, type PluginManifestPublic } from "./plugins";

export interface HeadingBlock {
  type: "heading";
  text: string;
  level: number;
}
export interface ProseBlock {
  type: "prose";
  markdown: string;
}
export interface StatusBadgeBlock {
  type: "status_badge";
  maturity: string;
}
export interface ButtonBlock {
  type: "button";
  label: string;
  href: string;
  external: boolean;
}
export interface ButtonRowBlock {
  type: "button_row";
  buttons: ButtonBlock[];
}
export interface ImageBlock {
  type: "image";
  src: string;
  alt: string;
}
export interface ListBlock {
  type: "list";
  items: string[];
  ordered: boolean;
}
export interface DividerBlock {
  type: "divider";
}
export interface EmbedRouteBlock {
  type: "embed_route";
  route: string;
}
export interface CalloutBlock {
  type: "callout";
  tone: "info" | "warn" | "success" | "error";
  blocks: PageBlock[];
}
export interface CardBlock {
  type: "card";
  title: string | null;
  blocks: PageBlock[];
}
export interface GridBlock {
  type: "grid";
  columns: number;
  blocks: PageBlock[];
}
export interface SectionBlock {
  type: "section";
  blocks: PageBlock[];
}

export type PageBlock =
  | SectionBlock
  | HeadingBlock
  | ProseBlock
  | CardBlock
  | CalloutBlock
  | StatusBadgeBlock
  | GridBlock
  | ButtonBlock
  | ButtonRowBlock
  | ImageBlock
  | ListBlock
  | DividerBlock
  | EmbedRouteBlock;

export interface PageSchema {
  schema_version: string;
  title: string;
  blocks: PageBlock[];
}

/** Fetch a plugin-owned page as declarative data (FR-012). */
export function fetchPluginPage(
  pluginId: string,
  path: string,
): Promise<PageSchema> {
  const query = new URLSearchParams({ path });
  return api<PageSchema>(
    `/api/v1/plugins/${encodeURIComponent(pluginId)}/page?${query.toString()}`,
  );
}

/**
 * Resolve which loaded plugin owns `path` via its bound core/page-view
 * route_prefix (longest-match, segment boundaries) — the frontend half of
 * the host route table (FR-013). Returns null when no plugin claims it, so
 * the catch-all can fall through to normal not-found handling.
 */
export function resolvePluginForPath(
  plugins: PluginManifestPublic[],
  path: string,
): PluginManifestPublic | null {
  let best: { plugin: PluginManifestPublic; prefix: string } | null = null;
  for (const plugin of plugins) {
    if (!isRenderable(plugin)) continue;
    for (const binding of plugin.fulfills) {
      if (
        binding.socket !== "core/page-view" ||
        binding.compat !== "bound" ||
        !binding.route_prefix
      ) {
        continue;
      }
      const prefix = binding.route_prefix;
      if (path === prefix || path.startsWith(`${prefix}/`)) {
        if (!best || prefix.length > best.prefix.length) {
          best = { plugin, prefix };
        }
      }
    }
  }
  return best?.plugin ?? null;
}
