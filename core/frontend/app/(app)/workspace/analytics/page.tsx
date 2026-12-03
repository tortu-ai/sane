"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { ApiError } from "@/lib/api/client";
import {
  analytics,
  type PlatformStatsPublic,
} from "@/lib/api/workspace";

export default function AnalyticsPage() {
  const [rows, setRows] = useState<PlatformStatsPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const response = await analytics();
        setRows(response.rows);
      } catch (err) {
        setError(err instanceof ApiError ? err.detail : "Failed to load analytics.");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  if (loading) {
    return <div className="text-sm text-muted-foreground">Loading…</div>;
  }

  if (error) {
    return <div className="text-sm text-destructive">{error}</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Analytics</h1>
          <p className="text-muted-foreground mt-1">
            Aggregated stats from every connected platform + registered app.
          </p>
        </div>
        <Link
          href="/workspace"
          className="text-sm text-muted-foreground hover:text-foreground underline underline-offset-4"
        >
          ← Back to compose
        </Link>
      </div>

      {rows.length === 0 ? (
        <Card>
          <CardContent className="py-8 text-center text-muted-foreground">
            Nothing connected yet. Add a publishing platform or register a
            satellite app.
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {rows.map((row) => (
            <Card key={`${row.source}:${row.label}`}>
              <CardHeader>
                <CardTitle className="text-base">{row.label}</CardTitle>
                <CardDescription className="font-mono text-xs">
                  {row.source}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <div className="grid grid-cols-3 gap-2 text-center">
                  <Stat label="Views" value={row.views} />
                  <Stat label="Subscribers" value={row.subscribers} />
                  <Stat
                    label="Engagement"
                    value={
                      row.engagement === null
                        ? null
                        : `${(row.engagement * 100).toFixed(1)}%`
                    }
                  />
                </div>
                {row.detail ? (
                  <p className="text-xs text-muted-foreground pt-2 border-t border-border">
                    {row.detail}
                  </p>
                ) : null}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value }: { label: string; value: number | string | null }) {
  return (
    <div>
      <div className="text-2xl font-semibold tabular-nums">
        {value === null || value === undefined ? "—" : value.toLocaleString?.() ?? value}
      </div>
      <div className="text-xs text-muted-foreground mt-1">{label}</div>
    </div>
  );
}
