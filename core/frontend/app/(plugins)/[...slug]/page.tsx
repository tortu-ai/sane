"use client";

import { useEffect, useState } from "react";
import { notFound, useParams } from "next/navigation";

import { SchemaRenderer } from "@/components/plugin-page/SchemaRenderer";
import { ApiError } from "@/lib/api/client";
import {
  fetchPluginPage,
  resolvePluginForPath,
  type PageSchema,
} from "@/lib/api/page-view";
import { listPlugins } from "@/lib/api/plugins";

interface PageResult {
  path: string;
  schema: PageSchema | null;
  error: string | null;
  unmatched: boolean;
}

/**
 * Catch-all route for out-of-tree plugin pages (feature 006, FR-013).
 *
 * For any path a loaded plugin's core/page-view route_prefix claims, this
 * fetches the schema and renders it through <SchemaRenderer> — the substrate's
 * own component vocabulary, never plugin-authored code. A path no plugin
 * claims falls through to the substrate's normal not-found handling. Loading
 * is derived from whether the settled result matches the current path, so no
 * synchronous setState is needed in the effect.
 */
export default function PluginCatchAllPage() {
  const params = useParams<{ slug: string[] }>();
  const slug = params?.slug;
  const path = `/${Array.isArray(slug) ? slug.join("/") : (slug ?? "")}`;

  const [result, setResult] = useState<PageResult | null>(null);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        const plugins = await listPlugins();
        const owner = resolvePluginForPath(plugins, path);
        if (!owner) {
          if (!cancelled) {
            setResult({ path, schema: null, error: null, unmatched: true });
          }
          return;
        }
        const page = await fetchPluginPage(owner.id, path);
        if (!cancelled) {
          setResult({ path, schema: page, error: null, unmatched: false });
        }
      } catch (err) {
        if (!cancelled) {
          setResult({
            path,
            schema: null,
            error:
              err instanceof ApiError ? err.detail : "Failed to load this page.",
            unmatched: false,
          });
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [path]);

  const settled = result?.path === path ? result : null;

  if (settled?.unmatched) {
    notFound();
  }

  if (!settled) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-muted-foreground">
        Loading…
      </div>
    );
  }

  if (settled.error) {
    return (
      <div className="space-y-2">
        <h1 className="text-xl font-semibold tracking-tight">
          This page could not be loaded
        </h1>
        <p role="alert" className="text-sm text-destructive">
          {settled.error}
        </p>
      </div>
    );
  }

  if (!settled.schema) {
    return null;
  }

  return <SchemaRenderer schema={settled.schema} />;
}
