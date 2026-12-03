// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";

import { Button } from "@tortu-ai/sane-ui/ui/button";

export interface DemoSignInViewProps {
  /** True only on a demo site (`/auth/providers` carried `demo`). */
  available: boolean;
  pending: boolean;
  error: string | null;
  onTry: () => void;
}

/** The one-click "try the demo" button: nothing unless this is a demo site. */
export function DemoSignInView({ available, pending, error, onTry }: DemoSignInViewProps) {
  const t = useTranslations("sane.demo.signIn");
  if (!available) return null;
  return (
    <div className="space-y-2">
      <Button type="button" className="w-full" onClick={onTry} disabled={pending}>
        {pending ? t("pending") : t("label")}
      </Button>
      <p className="text-xs text-muted-foreground text-center">{t("note")}</p>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
