// SPDX-License-Identifier: Apache-2.0
"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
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
    <Suspense fallback={<VerifyShell titleKey="signingIn" />}>
      <VerifyInner />
    </Suspense>
  );
}

function VerifyShell({ titleKey }: { titleKey: "signingIn" | "signedIn" }) {
  const t = useTranslations("sane.verify");
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-2xl">{t(titleKey)}</CardTitle>
          <CardDescription>{t("oneMoment")}</CardDescription>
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
      .then(() => {
        if (cancelled) return;
        setState({ kind: "success" });
        router.replace("/dashboard");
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
    return <VerifyShell titleKey="signingIn" />;
  }
  if (state.kind === "success") {
    return <VerifyShell titleKey="signedIn" />;
  }
  return <RefusedView state={state} setState={setState} />;
}

// Mirrors MAGIC_LINK_EXPIRE_MINUTES' default on the backend.
const LINK_MINUTES = 15;

type ReRequestValues = { email: string };

function RefusedView({
  state,
  setState,
}: {
  state: State;
  setState: (s: State) => void;
}) {
  const t = useTranslations("sane");
  const [submitting, setSubmitting] = useState(false);
  const reRequestSchema = z.object({ email: z.string().email(t("validation.email")) });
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
              ? t("verify.missing.title")
              : state.kind === "closed"
                ? t("verify.closed.title")
                : state.kind === "resent"
                  ? t("verify.resent.title")
                  : t("verify.refused.title")}
          </CardTitle>
          <CardDescription>
            {state.kind === "missing-token"
              ? t("verify.missing.description")
              : state.kind === "closed"
                ? t("verify.closed.description")
                : state.kind === "resent"
                  ? t("verify.resent.description")
                  : t("verify.refused.description", { minutes: LINK_MINUTES })}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {state.kind !== "resent" && state.kind !== "closed" ? (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-3" noValidate>
              <div className="space-y-2">
                <Label htmlFor="re-request-email">{t("common.email")}</Label>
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
                {submitting ? t("verify.sending") : t("verify.send")}
              </Button>
            </form>
          ) : (
            <p className="text-sm text-muted-foreground">
              {t("verify.resent.body", { minutes: LINK_MINUTES })}
            </p>
          )}
        </CardContent>
      </Card>
    </main>
  );
}
