"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { Input } from "@tortu-ai/sane-ui/ui/input";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import { Textarea } from "@tortu-ai/sane-ui/ui/textarea";
import { ApiError } from "@/lib/api/client";
import { listConnections, type ConnectionPublic } from "@/lib/api/connections";
import { createPost, type PostPublic } from "@/lib/api/content";
import { listApps, type RegisteredAppPublic } from "@/lib/api/registry";
import {
  publish,
  type PublicationAttemptPublic,
  type PublicationStatus,
} from "@/lib/api/workspace";

const schema = z.object({
  slug: z
    .string()
    .min(1, "Required")
    .regex(/^[a-z0-9][a-z0-9_-]*$/, "Lowercase letters, digits, dashes, underscores"),
  title: z.string().min(1, "Required"),
  summary: z.string().optional(),
  body_markdown: z.string().min(1, "Write something"),
});

type FormValues = z.infer<typeof schema>;

const STATUS_COLORS: Record<PublicationStatus, string> = {
  succeeded: "bg-success text-background",
  failed: "bg-error text-background",
  skipped: "bg-warning text-background",
};

export default function WorkspacePage() {
  const [connections, setConnections] = useState<ConnectionPublic[]>([]);
  const [apps, setApps] = useState<RegisteredAppPublic[]>([]);
  const [selectedConns, setSelectedConns] = useState<Set<string>>(new Set());
  const [selectedApps, setSelectedApps] = useState<Set<string>>(new Set());
  const [attempts, setAttempts] = useState<PublicationAttemptPublic[] | null>(
    null,
  );
  const [publishing, setPublishing] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { slug: "", title: "", summary: "", body_markdown: "" },
  });

  useEffect(() => {
    (async () => {
      try {
        const [cs, as] = await Promise.all([listConnections(), listApps()]);
        setConnections(cs);
        setApps(as);
      } catch {
        // Fail quietly — form still works without destination options.
      }
    })();
  }, []);

  const toggleConn = (id: string) =>
    setSelectedConns((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });

  const toggleApp = (id: string) =>
    setSelectedApps((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });

  const onSubmit = async (values: FormValues) => {
    setSubmitError(null);
    setAttempts(null);
    if (selectedConns.size === 0 && selectedApps.size === 0) {
      setSubmitError("Select at least one destination.");
      return;
    }

    setPublishing(true);
    let post: PostPublic;
    try {
      post = await createPost({
        ...values,
        status: "published",
      });
    } catch (err) {
      setPublishing(false);
      setSubmitError(err instanceof ApiError ? err.detail : "Failed to save post.");
      return;
    }

    const destinations = [
      ...[...selectedConns].map((connection_id) => ({ connection_id })),
      ...[...selectedApps].map((registered_app_id) => ({ registered_app_id })),
    ];
    try {
      const response = await publish({ post_id: post.id, destinations });
      setAttempts(response.attempts);
      reset();
      setSelectedConns(new Set());
      setSelectedApps(new Set());
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.detail : "Publish failed.");
    } finally {
      setPublishing(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Workspace</h1>
          <p className="text-muted-foreground mt-1">
            Write once, publish to multiple destinations. Each
            destination&apos;s outcome appears below after publish.
          </p>
        </div>
        <Link
          href="/workspace/analytics"
          className="text-sm text-muted-foreground hover:text-foreground underline underline-offset-4"
        >
          View analytics →
        </Link>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-lg">Compose</CardTitle>
          <CardDescription>Markdown body, plain-text title + slug.</CardDescription>
        </CardHeader>
        <CardContent>
          <form method="post" onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="grid md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="slug">Slug</Label>
                <Input id="slug" {...register("slug")} placeholder="hello-world" />
                {errors.slug ? (
                  <p className="text-sm text-destructive">{errors.slug.message}</p>
                ) : null}
              </div>
              <div className="space-y-2">
                <Label htmlFor="title">Title</Label>
                <Input id="title" {...register("title")} />
                {errors.title ? (
                  <p className="text-sm text-destructive">{errors.title.message}</p>
                ) : null}
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="summary">Summary</Label>
              <Input id="summary" {...register("summary")} placeholder="Optional" />
            </div>
            <div className="space-y-2">
              <Label htmlFor="body_markdown">Body (markdown)</Label>
              <Textarea
                id="body_markdown"
                rows={12}
                {...register("body_markdown")}
                placeholder="# Headline&#10;&#10;Write away…"
              />
              {errors.body_markdown ? (
                <p className="text-sm text-destructive">
                  {errors.body_markdown.message}
                </p>
              ) : null}
            </div>

            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <Label className="text-sm font-medium">Tier 3 destinations</Label>
                {connections.length === 0 ? (
                  <p className="text-sm text-muted-foreground mt-2">
                    No publishing connections yet. Add one on the Connections
                    page.
                  </p>
                ) : (
                  <ul className="mt-2 space-y-1">
                    {connections.map((c) => (
                      <li key={c.id}>
                        <label className="flex items-center gap-2 text-sm cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedConns.has(c.id)}
                            onChange={() => toggleConn(c.id)}
                          />
                          <span className="font-medium">{c.name}</span>
                          <span className="text-muted-foreground text-xs font-mono">
                            {c.provider_type}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div>
                <Label className="text-sm font-medium">Tier 1 / 2 destinations</Label>
                {apps.length === 0 ? (
                  <p className="text-sm text-muted-foreground mt-2">
                    No registered apps yet. Register one on the Registry page.
                  </p>
                ) : (
                  <ul className="mt-2 space-y-1">
                    {apps.map((a) => (
                      <li key={a.id}>
                        <label className="flex items-center gap-2 text-sm cursor-pointer">
                          <input
                            type="checkbox"
                            checked={selectedApps.has(a.id)}
                            onChange={() => toggleApp(a.id)}
                          />
                          <span className="font-medium">{a.name}</span>
                          <span className="text-muted-foreground text-xs font-mono">
                            {a.app_type}
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            {submitError ? (
              <p role="alert" className="text-sm text-destructive">
                {submitError}
              </p>
            ) : null}

            <Button type="submit" disabled={isSubmitting || publishing}>
              {publishing ? "Publishing…" : "Publish"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {attempts && attempts.length > 0 ? (
        <Card>
          <CardHeader>
            <CardTitle className="text-lg">Publish results</CardTitle>
            <CardDescription>
              {attempts.filter((a) => a.status === "succeeded").length} of{" "}
              {attempts.length} destinations succeeded.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-2">
              {attempts.map((a) => (
                <li
                  key={a.id}
                  className="flex items-start justify-between gap-4 border-b border-border pb-2 last:border-none"
                >
                  <div className="flex items-start gap-3">
                    <Badge className={STATUS_COLORS[a.status]}>{a.status}</Badge>
                    <div className="text-sm">
                      <div className="font-mono text-xs text-muted-foreground">
                        {a.connection_id ?? a.registered_app_id}
                      </div>
                      {a.external_url ? (
                        <a
                          href={a.external_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="underline underline-offset-4 hover:text-foreground"
                        >
                          {a.external_url}
                        </a>
                      ) : null}
                      {a.detail ? (
                        <p className="text-xs text-muted-foreground mt-1">
                          {a.detail}
                        </p>
                      ) : null}
                    </div>
                  </div>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
