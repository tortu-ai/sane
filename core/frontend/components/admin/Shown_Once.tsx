// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";
import { CopyIcon } from "lucide-react";

import { Button } from "@tortu-ai/sane-ui/ui/button";

/**
 * A secret the server returns once (a service key, an invite link): shown
 * read-only with a Copy button and a plain warning that it won't be shown
 * again.
 */
export function ShownOnce({ label, value, warning }: { label: string; value: string; warning: string }) {
  const t = useTranslations("sane");
  const inputId = useId();
  const warningId = useId();
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied("yes");
    } catch {
      setCopied("no");
    }
  };

  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-xs font-medium">
        {label}
      </label>
      <div className="flex items-center gap-2">
        <input
          id={inputId}
          readOnly
          value={value}
          aria-describedby={warningId}
          onFocus={(e) => e.currentTarget.select()}
          className="min-w-0 flex-1 rounded-md border border-input bg-surface-2 px-2.5 py-1.5 font-mono text-xs text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        />
        <Button variant="outline" size="sm" onClick={() => void copy()}>
          <CopyIcon aria-hidden="true" />
          {t("common.copy")}
        </Button>
      </div>
      <p id={warningId} className="text-xs font-medium text-foreground">
        {warning}
      </p>
      <p role="status" className="min-h-4 text-xs text-muted-foreground">
        {copied === "yes"
          ? t("admin.shownOnce.copied")
          : copied === "no"
            ? t("admin.shownOnce.copyFailed")
            : ""}
      </p>
    </div>
  );
}
