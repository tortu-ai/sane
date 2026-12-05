// SPDX-License-Identifier: Apache-2.0
"use client";

import { type FormEvent, useEffect, useId, useState } from "react";
import { useTranslations } from "next-intl";

import { Button } from "@tortu-ai/sane-ui/ui/button";
import { Input } from "@tortu-ai/sane-ui/ui/input";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import {
  PASSWORD_MAX_LENGTH,
  PASSWORD_MIN_LENGTH,
  changePassword,
  getProviders,
} from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

/**
 * Account, Password: change the password with the current one. Shown only
 * when password sign-in is on (`/auth/providers`). The backend checks the
 * rules (length, not a common password) and answers in the user's
 * language; an account that signs in without a password gets its message.
 * Other sign-ins end on success; this one stays.
 */
export function PasswordSection() {
  const t = useTranslations("sane.account.password");
  const currentId = useId();
  const newId = useId();
  const newHelpId = useId();
  const confirmId = useId();
  const errorId = useId();

  const [offered, setOffered] = useState(false);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProviders()
      .then((resp) => {
        if (!cancelled) setOffered(resp.password);
      })
      .catch(() => {
        // Without the providers, leave the section out.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!offered) return null;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatus(null);
    if (next !== confirm) {
      setError(t("mismatch"));
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const result = await changePassword({ current_password: current, new_password: next });
      setCurrent("");
      setNext("");
      setConfirm("");
      setStatus(result.other_sessions_ended > 0 ? t("changedSignedOut") : t("changed"));
    } catch (err) {
      if (err instanceof ApiError && err.status === 429) setError(t("tooMany"));
      else setError(err instanceof ApiError ? err.detail : t("failed"));
    } finally {
      setSaving(false);
    }
  }

  const describedBy = (...ids: string[]) =>
    [...ids, error ? errorId : null].filter(Boolean).join(" ") || undefined;

  return (
    <section
      aria-labelledby="password-heading"
      className="rounded-xl bg-card p-6 ring-1 ring-foreground/10"
    >
      <h2 id="password-heading" className="text-base font-semibold">
        {t("title")}
      </h2>
      <p className="mb-4 text-xs text-muted-foreground">{t("subtitle")}</p>

      <form method="post" onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
        <div className="space-y-1">
          <Label htmlFor={currentId}>{t("current")}</Label>
          <Input
            id={currentId}
            name="current-password"
            type="password"
            autoComplete="current-password"
            required
            maxLength={PASSWORD_MAX_LENGTH}
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy()}
          />
        </div>
        <div className="space-y-1">
          <Label htmlFor={newId}>{t("new")}</Label>
          <Input
            id={newId}
            name="new-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={PASSWORD_MIN_LENGTH}
            maxLength={PASSWORD_MAX_LENGTH}
            value={next}
            onChange={(e) => setNext(e.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy(newHelpId)}
          />
          <p id={newHelpId} className="text-xs text-muted-foreground">
            {t("newHelp", { min: PASSWORD_MIN_LENGTH })}
          </p>
        </div>
        <div className="space-y-1">
          <Label htmlFor={confirmId}>{t("confirm")}</Label>
          <Input
            id={confirmId}
            name="confirm-new-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={PASSWORD_MIN_LENGTH}
            maxLength={PASSWORD_MAX_LENGTH}
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy()}
          />
        </div>
        {error ? (
          <p id={errorId} role="alert" className="text-xs text-destructive">
            {error}
          </p>
        ) : null}
        <p aria-live="polite" className="text-xs text-muted-foreground">
          {status}
        </p>
        <Button type="submit" disabled={saving}>
          {saving ? t("saving") : t("submit")}
        </Button>
      </form>
    </section>
  );
}
