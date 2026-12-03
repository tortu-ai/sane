// SPDX-License-Identifier: Apache-2.0
"use client";

import { Suspense, useState, type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { TwoStepCodeField } from "@/components/auth/Two_Step_Code_Field";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";
import { verifyTwoStep } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { safeNext } from "@/lib/auth/two-step";
import { useAuthStore } from "@/lib/stores/auth";

/**
 * The second step of sign-in. Password, magic link and Google/Microsoft
 * all land here when the account has two-step on: the browser holds a
 * pending session that signs nobody in until a code is accepted.
 */
export default function TwoStepPage() {
  return (
    <Suspense fallback={<Shell />}>
      <TwoStepInner />
    </Suspense>
  );
}

function Shell({ children }: { children?: ReactNode }) {
  const t = useTranslations("sane.twoStep.page");
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle role="heading" aria-level={1} className="text-2xl">
            {t("title")}
          </CardTitle>
          <CardDescription>{t("description")}</CardDescription>
        </CardHeader>
        {children ? <CardContent className="space-y-4">{children}</CardContent> : null}
      </Card>
    </main>
  );
}

function TwoStepInner() {
  const t = useTranslations("sane.twoStep");
  const router = useRouter();
  const searchParams = useSearchParams();
  const [recovery, setRecovery] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const entered = value.trim();
    if (!recovery && entered.length !== 6) {
      setError(t("errors.codeLength"));
      return;
    }
    if (recovery && entered.length === 0) {
      setError(t("errors.recoveryEmpty"));
      return;
    }
    setSubmitting(true);
    try {
      const user = await verifyTwoStep(
        recovery ? { recovery_code: entered } : { code: entered },
      );
      useAuthStore.setState({ user, hydrated: true, loading: false, error: null });
      router.replace(safeNext(searchParams.get("next")));
    } catch (err) {
      setSubmitting(false);
      if (err instanceof ApiError && err.code === "two_step_sign_in_expired") {
        setExpired(true);
        return;
      }
      if (err instanceof ApiError && err.status === 429) {
        setError(t("errors.tooMany"));
        return;
      }
      setError(recovery ? t("errors.recoveryWrong") : t("errors.codeWrong"));
      setValue("");
    }
  };

  if (expired) {
    return (
      <Shell>
        <p role="alert" className="text-sm">
          {t("page.expired")}
        </p>
        <Link
          href="/login"
          className="text-sm underline underline-offset-4 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {t("page.back")}
        </Link>
      </Shell>
    );
  }

  return (
    <Shell>
      <form method="post" onSubmit={onSubmit} className="space-y-4" noValidate>
        <TwoStepCodeField
          // Remount on switch so focus and autocomplete follow the box.
          key={recovery ? "recovery" : "code"}
          id={recovery ? "recovery-code" : "totp-code"}
          recovery={recovery}
          value={value}
          onChange={setValue}
          error={error}
          autoFocus
        />
        <Button type="submit" className="w-full" disabled={submitting}>
          {submitting ? t("checking") : t("page.continue")}
        </Button>
      </form>
      <div className="flex flex-col gap-2 text-sm text-muted-foreground">
        <button
          type="button"
          onClick={() => {
            setRecovery((r) => !r);
            setValue("");
            setError(null);
          }}
          className="self-start underline underline-offset-4 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {recovery ? t("useApp") : t("useRecovery")}
        </button>
        <Link
          href="/login"
          className="self-start underline underline-offset-4 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {t("page.startOver")}
        </Link>
      </div>
    </Shell>
  );
}
