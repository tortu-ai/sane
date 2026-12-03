"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { ApiError } from "@/lib/api/client";
import {
  activateTheme,
  deleteTheme,
  listThemes,
  type ThemePublic,
} from "@/lib/api/themes";
import { applyTokensToDocument } from "@tortu-ai/sane-ui/theme";

export default function ThemesPage() {
  const [themes, setThemes] = useState<ThemePublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = async () => {
    setLoading(true);
    try {
      const list = await listThemes();
      setThemes(list);
      const active = list.find((t) => t.is_active);
      if (active) applyTokensToDocument(active.tokens);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Failed to load themes.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // React 19's set-state-in-effect rule is overly strict for this pattern.
    // Phase 5 migrates data fetching to TanStack Query.
    // (Rule is Next 16 / react-hooks@6 only — not present in the pinned
    // Next 15 / react-hooks@5 toolchain, so no directive needed here.)
    void refresh();
  }, []);

  const onActivate = async (id: string) => {
    const result = await activateTheme(id);
    applyTokensToDocument(result.tokens);
    await refresh();
  };

  const onDelete = async (id: string) => {
    await deleteTheme(id);
    await refresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Themes</h1>
          <p className="text-muted-foreground mt-1">
            One active theme at a time. Switching applies instantly across
            the workspace — no rebuild required.
          </p>
        </div>
        <Link
          href="/design-agent"
          className="text-sm text-muted-foreground hover:text-foreground underline underline-offset-4"
        >
          Generate with Design Agent →
        </Link>
      </div>

      {error ? <p className="text-sm text-destructive">{error}</p> : null}

      {loading ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : themes.length === 0 ? (
        <p className="text-sm text-muted-foreground">No themes yet.</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {themes.map((theme) => (
            <Card key={theme.id}>
              <CardHeader className="flex-row items-start justify-between gap-2">
                <div>
                  <CardTitle className="text-base">{theme.name}</CardTitle>
                  {theme.description ? (
                    <CardDescription>{theme.description}</CardDescription>
                  ) : null}
                </div>
                {theme.is_active ? (
                  <Badge className="bg-success text-background">active</Badge>
                ) : null}
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-6 gap-1">
                  {Object.entries(theme.tokens)
                    .filter(([k]) =>
                      [
                        "--background",
                        "--foreground",
                        "--primary",
                        "--secondary",
                        "--accent",
                        "--destructive",
                      ].includes(k),
                    )
                    .map(([key, value]) => (
                      <div
                        key={key}
                        className="h-10 rounded border border-border"
                        style={{ backgroundColor: value }}
                        title={`${key}: ${value}`}
                      />
                    ))}
                </div>
                <div className="flex gap-2">
                  {theme.is_active ? (
                    <Button size="sm" variant="outline" disabled>
                      Active
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      onClick={() => void onActivate(theme.id)}
                    >
                      Activate
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void onDelete(theme.id)}
                  >
                    Delete
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
