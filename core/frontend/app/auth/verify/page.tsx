// SPDX-License-Identifier: Apache-2.0
"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { requestMagicLink, verifyMagicLink } from "@/lib/api/auth";
import { isTwoStepChallenge, TWO_STEP_PATH } from "@/lib/auth/two-step";

type State =
  | { kind: "loading" }
  | { kind: "success" }
  | { kind: "missing-token" }
  | { kind: "refused" }
  | { kind: "closed" }
  | { kind: "resent" };

/**
 * Verify landing — receives ?token=... from the emailed link, POSTs it,
 * and either continues to the app shell or shows a friendly refused
 * state with a re-request form.
 */
export default function VerifyPage() {
  return (
    <Suspense fallback={<VerifyShell title="Signing you in…" />}>
      <VerifyInner />
    </Suspense>
  );
}

function VerifyShell({ title }: { title: string }) {
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-2xl">{title}</CardTitle>
          <CardDescription>One moment.</CardDescription>
        </CardHeader>
      </Card>
    </main>
  );
}

function VerifyInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  // Derive initial state from the URL so we don't call setState synchronously
  // inside the effect for the no-token branch (react-hooks/set-state-in-effect).
  const [state, setState] = useState<State>(() =>
    searchParams.get("token") ? { kind: "loading" } : { kind: "missing-token" },
  );

  useEffect(() => {
    const token = searchParams.get("token");
    if (!token) return;
    let cancelled = false;
    verifyMagicLink({ token })
      .then((result) => {
        if (cancelled) return;
        setState({ kind: "success" });
        // The link is the first step; two-step users enter their code next.
        router.replace(isTwoStepChallenge(result) ? TWO_STEP_PATH : "/dashboard");
      })
      .catch((err) => {
        if (cancelled) return;
        // 401 (expired / used / unknown) and 404 (method disabled) both
        // surface as the same friendly refusal — no enumeration through
        // the verify surface either (FR-009).
        // The link proved the email, so saying sign-ups are closed tells
        // only its owner something about their own address.
        if (err instanceof ApiError && err.code === "signup_not_allowed") {
          setState({ kind: "closed" });
          return;
        }
        if (err instanceof ApiError) {
          setState({ kind: "refused" });
          return;
        }
        setState({ kind: "refused" });
      });
    return () => {
      cancelled = true;
    };
  }, [router, searchParams]);

  if (state.kind === "loading") {
    return <VerifyShell title="Signing you in…" />;
  }
  if (state.kind === "success") {
    return <VerifyShell title="Signed in." />;
  }
  return <RefusedView state={state} setState={setState} />;
}

const reRequestSchema = z.object({
  email: z.string().email("Enter a valid email"),
});
type ReRequestValues = z.infer<typeof reRequestSchema>;

function RefusedView({
  state,
  setState,
}: {
  state: State;
  setState: (s: State) => void;
}) {
  const [submitting, setSubmitting] = useState(false);
  const {
    register: registerField,
    handleSubmit,
    formState: { errors },
  } = useForm<ReRequestValues>({
    resolver: zodResolver(reRequestSchema),
    defaultValues: { email: "" },
  });

  const onSubmit = async (values: ReRequestValues) => {
    setSubmitting(true);
    try {
      await requestMagicLink({ email: values.email });
    } catch {
      // Even an error path here is silenced — the backend can't legally
      // distinguish failure from success without breaking FR-009.
    } finally {
      setSubmitting(false);
      setState({ kind: "resent" });
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-2xl">
            {state.kind === "missing-token"
              ? "No sign-in link found"
              : state.kind === "closed"
                ? "Sign-ups are closed here"
                : state.kind === "resent"
                  ? "Check your email"
                  : "That link can no longer be used"}
          </CardTitle>
          <CardDescription>
            {state.kind === "missing-token"
              ? "Open the link from your email, or request a new one below."
              : state.kind === "closed"
                ? "This app only creates accounts for people it has been told about. Ask someone who runs it for an invite."
                : state.kind === "resent"
                  ? "If that address can sign in, a link is on its way."
                  : "Sign-in links expire 15 minutes after they are sent, and each link can only be used once. Request a new one below."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {state.kind !== "resent" && state.kind !== "closed" ? (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-3" noValidate>
              <div className="space-y-2">
                <Label htmlFor="re-request-email">Email</Label>
                <Input
                  id="re-request-email"
                  type="email"
                  autoComplete="email"
                  autoFocus
                  aria-invalid={errors.email ? "true" : "false"}
                  {...registerField("email")}
                />
                {errors.email ? (
                  <p className="text-sm text-destructive">{errors.email.message}</p>
                ) : null}
              </div>
              <Button type="submit" className="w-full" disabled={submitting}>
                {submitting ? "Sending…" : "Send a new link"}
              </Button>
            </form>
          ) : (
            <p className="text-sm text-muted-foreground">
              The sign-in link expires in 15 minutes and can only be used once.
            </p>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
