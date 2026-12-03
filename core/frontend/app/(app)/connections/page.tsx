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
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@tortu-ai/sane-ui/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@tortu-ai/sane-ui/ui/table";
import {
  type ConnectionPublic,
  type ConnectionType,
  type HealthStatus,
  createConnection,
  deleteConnection,
  listConnections,
  testConnection,
} from "@/lib/api/connections";
import { ApiError } from "@/lib/api/client";

// Simple form shape — we use optional fields and validate the active
// provider path at submit time rather than relying on discriminated unions,
// which don't play well with react-hook-form's Resolver generic.
const schema = z.object({
  name: z.string().min(1, "Required"),
  scope: z.string().min(1),
  provider_type: z.enum([
    "github-pat",
    "llm-anthropic",
    "llm-openai",
    "custom-api-key",
  ]),
  token: z.string().optional(),
  api_key: z.string().optional(),
});

type FormValues = z.infer<typeof schema>;

const HEALTH_COLORS: Record<HealthStatus, string> = {
  unknown: "bg-muted text-muted-foreground",
  ok: "bg-success text-background",
  degraded: "bg-warning text-background",
  failed: "bg-error text-background",
};

const TYPE_LABELS: Record<ConnectionType, string> = {
  "google-oauth": "Google OAuth",
  "github-pat": "GitHub PAT",
  "wordpress-api": "WordPress API",
  "llm-anthropic": "Anthropic",
  "llm-openai": "OpenAI",
  "llm-ollama": "Ollama",
  "storage-s3": "S3 / S3-compatible",
  "custom-api-key": "Custom API Key",
};

export default function ConnectionsPage() {
  const [connections, setConnections] = useState<ConnectionPublic[]>([]);
  const [loading, setLoading] = useState(true);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [testResultById, setTestResultById] = useState<Record<string, string>>(
    {},
  );

  const {
    register,
    handleSubmit,
    reset,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: "",
      scope: "*",
      provider_type: "github-pat",
      token: "",
      api_key: "",
    },
  });

  // react-hook-form's `watch()` returns a function that can't be safely
  // memoized — flagged by react-hooks/incompatible-library. The component
  // is already opted out of React Compiler optimization for this file via
  // the rule. Either suppress or refactor to `useWatch()` from RHF.
  // Suppressing is acceptable here — the component re-renders on every
  // form change anyway (a freshly rendered React Hook Form is not a perf
  // hotspot in any reasonable usage).
  // (react-hooks/incompatible-library is a Next 16 / react-hooks@6 rule not
  // present in the pinned Next 15 / react-hooks@5 toolchain — no directive
  // needed here.)
  const providerType = watch("provider_type");

  const refresh = async () => {
    setLoading(true);
    try {
      setConnections(await listConnections());
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const onSubmit = async (values: FormValues) => {
    setSubmitError(null);
    // Build the provider-specific credential payload.
    let credentials;
    if (values.provider_type === "github-pat") {
      if (!values.token || values.token.length < 10) {
        setSubmitError("GitHub tokens must be at least 10 characters.");
        return;
      }
      credentials = { type: "github-pat", token: values.token } as const;
    } else if (values.provider_type === "llm-anthropic") {
      credentials = {
        type: "llm-anthropic",
        api_key: values.api_key ?? "",
      } as const;
    } else if (values.provider_type === "llm-openai") {
      credentials = {
        type: "llm-openai",
        api_key: values.api_key ?? "",
      } as const;
    } else {
      credentials = {
        type: "custom-api-key",
        api_key: values.api_key ?? "",
      } as const;
    }

    try {
      await createConnection({
        name: values.name,
        scope: values.scope || "*",
        credentials,
      });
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
    await deleteConnection(id);
    await refresh();
  };

  const onTest = async (id: string) => {
    setTestResultById((prev) => ({ ...prev, [id]: "Testing…" }));
    try {
      const result = await testConnection(id);
      setTestResultById((prev) => ({
        ...prev,
        [id]: result.ok ? `OK — ${result.detail}` : `Failed — ${result.detail}`,
      }));
      await refresh();
    } catch (err) {
      const detail = err instanceof ApiError ? err.detail : "Test failed.";
      setTestResultById((prev) => ({ ...prev, [id]: `Error — ${detail}` }));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">Connections</h1>
          <p className="text-muted-foreground mt-1">
            Encrypted credentials for external services. Plugins and
            satellite apps request delegated tokens scoped to these.
          </p>
        </div>
        <Button onClick={() => setDialogOpen(true)}>Add connection</Button>
      </div>

      <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>New connection</DialogTitle>
            <DialogDescription>
              Credentials are encrypted with Fernet before storage.
            </DialogDescription>
          </DialogHeader>
          <form method="post" onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div className="space-y-2">
              <Label htmlFor="name">Name</Label>
              <Input id="name" {...register("name")} autoFocus />
              {errors.name ? (
                <p className="text-sm text-destructive">{errors.name.message}</p>
              ) : null}
            </div>
            <div className="space-y-2">
              <Label htmlFor="provider_type">Provider type</Label>
              <Select
                value={providerType}
                onValueChange={(value) =>
                  setValue("provider_type", value as FormValues["provider_type"])
                }
              >
                <SelectTrigger id="provider_type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="github-pat">GitHub PAT</SelectItem>
                  <SelectItem value="llm-anthropic">Anthropic</SelectItem>
                  <SelectItem value="llm-openai">OpenAI</SelectItem>
                  <SelectItem value="custom-api-key">Custom API Key</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {providerType === "github-pat" ? (
              <div className="space-y-2">
                <Label htmlFor="token">Personal access token</Label>
                <Input id="token" type="password" {...register("token")} />
              </div>
            ) : (
              <div className="space-y-2">
                <Label htmlFor="api_key">API key</Label>
                <Input id="api_key" type="password" {...register("api_key")} />
              </div>
            )}
            <div className="space-y-2">
              <Label htmlFor="scope">Scope</Label>
              <Input
                id="scope"
                {...register("scope")}
                placeholder="* (allow all apps) or app-1,app-2"
              />
              <p className="text-xs text-muted-foreground">
                Comma-separated list of app ids. * allows any app.
              </p>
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
                {isSubmitting ? "Saving…" : "Save"}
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
              <TableHead>Provider</TableHead>
              <TableHead>Scope</TableHead>
              <TableHead>Health</TableHead>
              <TableHead>Last used</TableHead>
              <TableHead className="text-right">Actions</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={6} className="text-center text-muted-foreground">
                  Loading…
                </TableCell>
              </TableRow>
            ) : connections.length === 0 ? (
              <TableRow>
                <TableCell colSpan={6} className="text-center text-muted-foreground">
                  No connections yet. Click “Add connection”.
                </TableCell>
              </TableRow>
            ) : (
              connections.map((c) => (
                <TableRow key={c.id}>
                  <TableCell className="font-medium">{c.name}</TableCell>
                  <TableCell>{TYPE_LABELS[c.provider_type]}</TableCell>
                  <TableCell className="font-mono text-xs">{c.scope}</TableCell>
                  <TableCell>
                    <Badge className={HEALTH_COLORS[c.health_status]}>
                      {c.health_status}
                    </Badge>
                    {testResultById[c.id] ? (
                      <p className="text-xs text-muted-foreground mt-1 max-w-xs truncate">
                        {testResultById[c.id]}
                      </p>
                    ) : null}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">
                    {c.last_used_at
                      ? new Date(c.last_used_at).toLocaleString()
                      : "—"}
                  </TableCell>
                  <TableCell className="text-right space-x-2">
                    <Button size="sm" variant="outline" onClick={() => void onTest(c.id)}>
                      Test
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={() => void onDelete(c.id)}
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
