// SPDX-License-Identifier: Apache-2.0
"use client";

import { Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";

import { DemoSignInView } from "@/components/demo/Demo_Sign_In";
import { Button, buttonVariants } from "@/components/ui/button";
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
import {
  demoSignIn,
  getProviders,
  me,
  requestMagicLink,
  type ProvidersResponse,
} from "@/lib/api/auth";
import { useAuthStore } from "@/lib/stores/auth";

type Mode = "login" | "register";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(1, "Password is required"),
});

const registerSchema = z.object({
  email: z.string().email("Enter a valid email"),
  password: z.string().min(8, "Password must be at least 8 characters"),
});

type FormValues = z.infer<typeof loginSchema>;

// Notice messages surfaced from ?notice=... query parameters.
// The backend redirects to /login?notice=<key> after refused OAuth flows
// per contracts/auth-api.md. Magic-link flows add their own keys later
// (Phase 4). Unrecognized keys fall back to a generic refusal message so
// the UI never shows a raw "notice=foo" string.
const NOTICE_MESSAGES: Record<string, string> = {
  oauth_cancelled: "You cancelled the sign-in. Please try again when ready.",
  oauth_invalid: "That sign-in attempt couldn't be verified. Please try again.",
  oauth_rejected:
    "That account isn't accepted by this app. Try a different sign-in method.",
  signup_closed:
    "Sign-ups are closed here. Ask someone who runs this app for an invite.",
  account_deleted: "This account was deleted, so it can't sign in.",
};

function noticeMessage(key: string | null): string | null {
  if (key === null) return null;
  return NOTICE_MESSAGES[key] ?? "Sign-in couldn't be completed. Please try again.";
}

const OAUTH_LABELS: Record<string, string> = {
  google: "Continue with Google",
  microsoft: "Continue with Microsoft",
};

const BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function oauthHref(provider: string): string {
  // Direct full-page navigation to the backend authorize endpoint.
  // Backend handles the redirect to the IdP; the callback ultimately
  // redirects back to the app shell (`/` by default).
  return `${BASE_URL}/api/v1/auth/oauth/${provider}/authorize`;
}

export default function LoginPage() {
  // useSearchParams() forces client-side rendering and demands a Suspense
  // boundary on Next.js 15+ — wrap the actual form so the page itself can
  // still be statically prepared.
  return (
    <Suspense fallback={<LoginPageShell />}>
      <LoginPageInner />
    </Suspense>
  );
}

function LoginPageShell() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-2xl">Welcome back</CardTitle>
          <CardDescription>Loading sign-in options...</CardDescription>
        </CardHeader>
      </Card>
    </main>
  );
}

function LoginPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [mode, setMode] = useState<Mode>("login");
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [providers, setProviders] = useState<ProvidersResponse | null>(null);
  const [providersError, setProvidersError] = useState<string | null>(null);

  const schema = mode === "login" ? loginSchema : registerSchema;
  const login = useAuthStore((s) => s.login);
  const register = useAuthStore((s) => s.register);

  const {
    register: registerField,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { email: "", password: "" },
  });

  // Middleware can't tell a valid session cookie from a stale one, so it
  // no longer bounces /login. Ask the backend: an already-signed-in user
  // goes straight to the dashboard; anything else just shows the form.
  useEffect(() => {
    let cancelled = false;
    me()
      .then((user) => {
        if (cancelled) return;
        useAuthStore.setState({ user, hydrated: true, error: null });
        router.replace("/dashboard");
      })
      .catch(() => {
        // Not signed in (or backend unreachable): stay on the form.
      });
    return () => {
      cancelled = true;
    };
  }, [router]);

  useEffect(() => {
    let cancelled = false;
    getProviders()
      .then((resp) => {
        if (!cancelled) setProviders(resp);
      })
      .catch((err) => {
        if (cancelled) return;
        const detail = err instanceof ApiError ? err.detail : "Couldn't reach the backend.";
        setProvidersError(detail);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const onSubmit = async (values: FormValues) => {
    setSubmitError(null);
    try {
      if (mode === "login") {
        await login(values);
      } else {
        await register(values);
      }
      router.push("/dashboard");
    } catch (err) {
      if (err instanceof ApiError) {
        setSubmitError(err.detail);
        return;
      }
      setSubmitError("Something went wrong. Please try again.");
    }
  };

  const [demoPending, setDemoPending] = useState(false);
  const [demoError, setDemoError] = useState<string | null>(null);

  // Demo sites only: sign in as the demo user in one click.
  const onTryDemo = async () => {
    setDemoError(null);
    setDemoPending(true);
    try {
      const user = await demoSignIn();
      useAuthStore.setState({ user, hydrated: true, error: null });
      router.push("/dashboard");
    } catch (err) {
      setDemoError(err instanceof ApiError ? err.detail : "Couldn't open the demo. Please try again.");
      setDemoPending(false);
    }
  };

  const notice = noticeMessage(searchParams.get("notice"));

  // Pre-providers state: assume the safe default — show nothing OAuth/magic-
  // link, password visible. Once the backend responds we render the real set.
  const passwordEnabled = providers?.password ?? true;
  const magicLinkEnabled = providers?.magic_link ?? false;
  const oauthProviders = providers?.oauth ?? [];

  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-2xl">
            {mode === "login" ? "Welcome back" : "Create your account"}
          </CardTitle>
          <CardDescription>
            {mode === "login"
              ? "Sign in to reach your workspace."
              : "Register to stand up your instance."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {notice ? (
            <p
              role="alert"
              className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
            >
              {notice}
            </p>
          ) : null}

          {providersError ? (
            <p role="alert" className="text-sm text-destructive">
              {providersError}
            </p>
          ) : null}

          <DemoSignInView
            available={Boolean(providers?.demo)}
            pending={demoPending}
            error={demoError}
            onTry={onTryDemo}
          />

          {oauthProviders.length > 0 ? (
            <div className="space-y-2">
              {oauthProviders.map((provider) => (
                <a
                  key={provider}
                  href={oauthHref(provider)}
                  className={buttonVariants({ variant: "outline" }) + " w-full"}
                >
                  {OAUTH_LABELS[provider] ?? `Continue with ${provider}`}
                </a>
              ))}
            </div>
          ) : null}

          {oauthProviders.length > 0 && (passwordEnabled || magicLinkEnabled) ? (
            <div className="flex items-center gap-2 text-xs text-muted-foreground">
              <div className="h-px flex-1 bg-border" />
              or
              <div className="h-px flex-1 bg-border" />
            </div>
          ) : null}

          {magicLinkEnabled ? <MagicLinkForm router={router} /> : null}

          {passwordEnabled ? (
            <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <div className="space-y-2">
                <Label htmlFor="email">Email</Label>
                <Input
                  id="email"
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

              <div className="space-y-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  autoComplete={mode === "login" ? "current-password" : "new-password"}
                  aria-invalid={errors.password ? "true" : "false"}
                  {...registerField("password")}
                />
                {errors.password ? (
                  <p className="text-sm text-destructive">{errors.password.message}</p>
                ) : null}
              </div>

              {submitError ? (
                <p role="alert" className="text-sm text-destructive">
                  {submitError}
                </p>
              ) : null}

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting
                  ? "Working…"
                  : mode === "login"
                    ? "Sign in"
                    : "Create account"}
              </Button>

              <p className="text-sm text-muted-foreground text-center">
                {mode === "login" ? (
                  <>
                    New here?{" "}
                    <button
                      type="button"
                      onClick={() => setMode("register")}
                      className="underline underline-offset-4 hover:text-foreground"
                    >
                      Create an account
                    </button>
                  </>
                ) : (
                  <>
                    Already have an account?{" "}
                    <button
                      type="button"
                      onClick={() => setMode("login")}
                      className="underline underline-offset-4 hover:text-foreground"
                    >
                      Sign in
                    </button>
                  </>
                )}
              </p>
            </form>
          ) : null}

          {!passwordEnabled && !magicLinkEnabled && oauthProviders.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No sign-in methods are configured. Contact your administrator.
            </p>
          ) : null}
        </CardContent>
      </Card>
    </main>
  );
}

// Magic-link inline form. On submit, fires off the always-202 request and
// navigates to /auth/check-email regardless of the result — the visitor
// never learns whether the address has an account (FR-009 / FR-013).
const magicLinkSchema = z.object({
  email: z.string().email("Enter a valid email"),
});
type MagicLinkValues = z.infer<typeof magicLinkSchema>;

function MagicLinkForm({
  router,
}: {
  router: ReturnType<typeof useRouter>;
}) {
  const [submitting, setSubmitting] = useState(false);
  const {
    register: registerField,
    handleSubmit,
    formState: { errors },
  } = useForm<MagicLinkValues>({
    resolver: zodResolver(magicLinkSchema),
    defaultValues: { email: "" },
  });

  const onSubmit = async (values: MagicLinkValues) => {
    setSubmitting(true);
    try {
      // Fire-and-forget shape: the response is intentionally neutral and
      // is the same whether or not the address can sign in. We always
      // route to the check-email page so the visitor never learns
      // anything about the address state from the UI either.
      await requestMagicLink({ email: values.email });
    } catch {
      // Even an error path here is silenced — the backend can't legally
      // distinguish failure from success without breaking FR-009.
    } finally {
      router.push("/auth/check-email");
    }
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-3" noValidate>
      <div className="space-y-2">
        <Label htmlFor="magic-link-email">Email me a sign-in link</Label>
        <Input
          id="magic-link-email"
          type="email"
          autoComplete="email"
          aria-invalid={errors.email ? "true" : "false"}
          {...registerField("email")}
        />
        {errors.email ? (
          <p className="text-sm text-destructive">{errors.email.message}</p>
        ) : null}
      </div>
      <Button
        type="submit"
        variant="secondary"
        className="w-full"
        disabled={submitting}
      >
        {submitting ? "Sending…" : "Send sign-in link"}
      </Button>
    </form>
  );
}
