"use client";

import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@tortu-ai/sane-ui/ui/dialog";
import { Input } from "@tortu-ai/sane-ui/ui/input";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@tortu-ai/sane-ui/ui/table";
import { ApiError } from "@/lib/api/client";
import {
  type AppStatus,
  type RegisteredAppPublic,
  deleteApp,
  listApps,
  registerApp,
} from "@/lib/api/registry";

const schema = z.object({
  base_url: z
    .string()
    .min(1, "Required")
    .url("Enter a full URL (https://...)"),
});

type FormValues = z.infer<typeof schema>;

const STATUS_COLORS: Record<AppStatus, string> = {
  unknown: "bg-muted text-muted-foreground",
  healthy: "bg-success text-background",
  degraded: "bg-warning text-background",
  offline: "bg-error text-background",
};

export default function RegistryPage() {
  const [apps, setApps] = useState<RegisteredAppPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
    reset,
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { base_url: "" },
  });

  const refresh = async () => {
    setLoading(true);
    try {
      setApps(await listApps());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // Initial mount fetch. React 19's set-state-in-effect rule is overly
    // strict for this common pattern; canonical solution is TanStack Query,
    // which is already a dep — Phase 3 migrates this page to useQuery.
    // (Rule is Next 16 / react-hooks@6 only — not present in the pinned
    // Next 15 / react-hooks@5 toolchain, so no directive needed here.)
    void refresh();
  }, []);

  const onSubmit = async (values: FormValues) => {
    setSubmitError(null);
    try {
      await registerApp({ base_url: values.base_url.trim() });
      setDialogOpen(false);
      reset();
      await refresh();
    } catch (err) {
      if (err instanceof ApiError) {
        setSubmitError(err.detail);
        return;
      }
      setSubmitError("Something went wrong.");
    }
  };

  const onDelete = async (id: string) => {
    await deleteApp(id);
    await refresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Registry</h1>
          <p className="text-muted-foreground mt-1">
            Tier 1 Sane apps and Tier 2 WordPress sites connected to this
            Sane instance. Paste a base URL; Sane fetches the manifest.
          </p>
        </div>
        <Button onClick={() => setDialogOpen(true)}>Add app</Button>
      </div>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
            <DialogHeader>
              <DialogTitle>Register a new app</DialogTitle>
              <DialogDescription>
                Sane will GET{" "}
                <code className="font-mono text-xs">
                  /.well-known/sane-manifest.json
                </code>{" "}
                at this URL.
              </DialogDescription>
            </DialogHeader>
            <form
              method="post"
              onSubmit={handleSubmit(onSubmit)}
              className="space-y-4"
              noValidate
            >
              <div className="space-y-2">
                <Label htmlFor="base_url">Base URL</Label>
                <Input
                  id="base_url"
                  type="url"
                  autoFocus
                  placeholder="https://app.example.com"
                  {...register("base_url")}
                />
                {errors.base_url ? (
                  <p className="text-sm text-destructive">
                    {errors.base_url.message}
                  </p>
                ) : null}
              </div>
              {submitError ? (
                <p role="alert" className="text-sm text-destructive">
                  {submitError}
                </p>
              ) : null}
              <DialogFooter>
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setDialogOpen(false)}
                >
                  Cancel
                </Button>
                <Button type="submit" disabled={isSubmitting}>
                  {isSubmitting ? "Registering…" : "Register"}
                </Button>
              </DialogFooter>
            </form>
          </DialogContent>
        </Dialog>

      <div className="rounded-xl border">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Name</TableHead>
              <TableHead>Type</TableHead>
              <TableHead>Base URL</TableHead>
              <TableHead>Status</TableHead>
              <TableHead>Last check</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="text-center text-muted-foreground"
                >
                  Loading…
                </TableCell>
              </TableRow>
            ) : apps.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="text-center text-muted-foreground"
                >
                  No apps registered yet. Click “Add app”.
                </TableCell>
              </TableRow>
            ) : (
              apps.map((a) => (
                <TableRow key={a.id}>
                  <TableCell className="font-medium">{a.name}</TableCell>
                  <TableCell className="font-mono text-xs">
                    {a.app_type}
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    <a
                      href={a.base_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="underline underline-offset-4 hover:text-foreground"
                    >
                      {a.base_url}
                    </a>
                  </TableCell>
                  <TableCell>
                    <Badge className={STATUS_COLORS[a.status]}>{a.status}</Badge>
                    {a.last_error ? (
                      <p className="text-xs text-muted-foreground mt-1 max-w-xs truncate">
                        {a.last_error}
                      </p>
                    ) : null}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {a.last_health_at
                      ? new Date(a.last_health_at).toLocaleString()
                      : "—"}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void onDelete(a.id)}
                    >
                      Remove
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>
    </div>
  );
}
