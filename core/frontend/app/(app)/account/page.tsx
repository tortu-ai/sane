"use client";

import { Suspense, useEffect, useId, useState } from "react";
import { useRouter } from "next/navigation";
import { useFormatter, useLocale, useTranslations } from "next-intl";
import { ThemeToggle } from "@tortu-ai/sane-ui/theme";

import { TwoStepSection } from "@/components/account/Two_Step_Section";
import { YourDataSection } from "@/components/account/Your_Data_Section";
import { LANGUAGES, MACHINE_TRANSLATED_LANGUAGES, languageOf } from "@/i18n/config";
import { updateProfile } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { browserTimeZone } from "@/lib/i18n/format";
import { syncLocaleCookie } from "@/lib/i18n/locale-cookie";
import { useAuthStore } from "@/lib/stores/auth";

/**
 * User account / settings page.
 *
 * Houses personal preferences including profile avatar, language,
 * appearance and two-step sign-in, and the user's own data (export it, or
 * delete it with the account). Platform-level settings (modules, connections,
 * security) live on /settings.
 */
export default function AccountPage() {
  const t = useTranslations("sane");
  const user = useAuthStore((s) => s.user);
  const gravatarUrl = useGravatarUrl(user?.email);
  // Track the gravatarUrl that ``avatarOk`` corresponds to. When the URL
  // changes (because email changed), reset ok-state during render — this
  // is the React-recommended "derived state during render" pattern and
  // avoids the react-hooks/set-state-in-effect lint flag we'd get from
  // doing the reset inside a useEffect.
  const [avatarOk, setAvatarOk] = useState(true);
  const [previousGravatarUrl, setPreviousGravatarUrl] = useState(gravatarUrl);
  if (previousGravatarUrl !== gravatarUrl) {
    setPreviousGravatarUrl(gravatarUrl);
    setAvatarOk(true);
  }
  const initial = (user?.email ?? "?").charAt(0).toUpperCase();
  const emailId = useId();
  const emailHintId = useId();
  const colorModeId = useId();

  return (
    <div className="mx-auto max-w-2xl space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{t("account.title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("account.subtitle")}</p>
      </div>

      {/* Profile */}
      <section className="rounded-xl bg-card p-6 ring-1 ring-foreground/10">
        <h2 className="text-base font-semibold">{t("account.profile.title")}</h2>
        <p className="mb-4 text-xs text-muted-foreground">{t("account.profile.subtitle")}</p>

        <div className="mb-6 flex items-center gap-4">
          <div className="flex h-20 w-20 flex-shrink-0 items-center justify-center overflow-hidden rounded-full bg-primary text-2xl font-semibold text-primary-foreground ring-1 ring-foreground/10">
            {gravatarUrl && avatarOk ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={gravatarUrl}
                alt={t("account.profile.avatarAlt")}
                className="h-full w-full object-cover"
                onError={() => setAvatarOk(false)}
              />
            ) : (
              <span>{initial}</span>
            )}
          </div>
          <div className="flex-1">
            <button
              type="button"
              disabled
              title={t("account.profile.changeAvatarSoon")}
              className="rounded-md border border-input bg-surface-2 px-3 py-1.5 text-xs font-medium text-muted-foreground opacity-60"
            >
              {t("account.profile.changeAvatar")}
            </button>
            <p className="mt-2 text-xs text-muted-foreground">
              {t("account.profile.gravatarNote")}
            </p>
          </div>
        </div>

        <div className="space-y-4">
          <div>
            <label htmlFor={emailId} className="mb-1 block text-xs font-medium">
              {t("common.email")}
            </label>
            <input
              id={emailId}
              aria-describedby={emailHintId}
              type="email"
              readOnly
              value={user?.email ?? ""}
              className="w-full rounded-md border border-input bg-surface-2 px-3 py-2 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            />
            <p id={emailHintId} className="mt-1 text-xs text-muted-foreground">
              {t("account.profile.emailHelp")}
            </p>
          </div>
        </div>
      </section>

      <LanguageSection />

      {/* Two-step sign-in (useSearchParams needs a Suspense boundary) */}
      <Suspense fallback={null}>
        <TwoStepSection />
      </Suspense>

      {/* Appearance */}
      <section className="rounded-xl bg-card p-6 ring-1 ring-foreground/10">
        <h2 className="text-base font-semibold">{t("account.appearance.title")}</h2>
        <p className="mb-4 text-xs text-muted-foreground">{t("account.appearance.subtitle")}</p>
        <div className="space-y-4">
          <div>
            {/* Names the toggle's button group (not a form control). */}
            <div id={colorModeId} className="mb-2 block text-xs font-medium">
              {t("account.appearance.colorMode")}
            </div>
            <ThemeToggle
              labelledBy={colorModeId}
              labels={{
                light: t("theme.light"),
                dark: t("theme.dark"),
                system: t("theme.system"),
                colorMode: t("account.appearance.colorMode"),
              }}
            />
            <p className="mt-2 text-xs text-muted-foreground">
              {t("account.appearance.colorModeHelp")}
            </p>
          </div>
        </div>
      </section>

      <YourDataSection email={user?.email ?? ""} />
    </div>
  );
}

/** The language the user picks for Sane; "" means "same as my browser". */
function LanguageSection() {
  const t = useTranslations("sane.account.language");
  const format = useFormatter();
  const locale = useLocale();
  const router = useRouter();
  const selectId = useId();
  const user = useAuthStore((s) => s.user);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const current = user?.preferred_language ?? "";
  // Each language named in itself ("Español"), which needs no strings.
  const autonym = (code: string) => {
    try {
      return new Intl.DisplayNames([code], { type: "language" }).of(code) ?? code;
    } catch {
      return code;
    }
  };
  const options = [
    ...LANGUAGES.map((code) => ({ value: code, label: autonym(code) })),
    // Keep a regional choice made elsewhere (es-MX) selectable as it is.
    ...(current && !(LANGUAGES as readonly string[]).includes(current)
      ? [{ value: current, label: autonym(current) }]
      : []),
  ];

  const onChange = async (value: string) => {
    setSaving(true);
    setError(null);
    try {
      const updated = await updateProfile({ preferred_language: value || null });
      useAuthStore.setState({ user: updated });
      syncLocaleCookie(updated.preferred_language);
      router.refresh();
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("saveFailed"));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="rounded-xl bg-card p-6 ring-1 ring-foreground/10">
      <h2 className="text-base font-semibold">{t("title")}</h2>
      <p className="mb-4 text-xs text-muted-foreground">{t("subtitle")}</p>
      <label htmlFor={selectId} className="mb-1 block text-xs font-medium">
        {t("label")}
      </label>
      <select
        id={selectId}
        value={current}
        disabled={saving || !user}
        aria-describedby={`${selectId}-help`}
        onChange={(event) => void onChange(event.target.value)}
        className="w-full rounded-md border border-input bg-surface-2 px-3 py-2 text-sm text-foreground"
      >
        <option value="">{t("browserDefault")}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value} lang={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <p id={`${selectId}-help`} className="mt-2 text-xs text-muted-foreground">
        {saving
          ? t("saving")
          : t("example", {
              date: format.dateTime(new Date(), {
                dateStyle: "long",
                timeZone: browserTimeZone(),
              }),
              number: format.number(1234567.89),
            })}
      </p>
      {MACHINE_TRANSLATED_LANGUAGES.includes(languageOf(locale)) ? (
        <p className="mt-1 text-xs text-muted-foreground">{t("machineTranslated")}</p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-2 text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </section>
  );
}

/**
 * Compute a Gravatar URL from the user's email (SHA-256 of trimmed/lowercased
 * address). `d=404` makes Gravatar return HTTP 404 when no avatar is registered,
 * which lets the caller fall back to the initial-based placeholder.
 */
function useGravatarUrl(email: string | undefined): string | null {
  const [url, setUrl] = useState<string | null>(null);

  // The setState calls below ARE legitimate inside this effect:
  //   1. setUrl(null) is the early-return path for "no email"
  //   2. setUrl(`https://...`) inside the async IIFE is the canonical
  //      "I did async work, here is the result" pattern that
  //      useSyncExternalStore can't replace (the work happens in the effect,
  //      not in an external store with a snapshot getter).
  // Suppressing the lint rule for the whole effect body is intentional.
  // (react-hooks/set-state-in-effect is a Next 16 / react-hooks@6 rule not
  // present in the pinned Next 15 / react-hooks@5 toolchain — no directive
  // needed here.)
  useEffect(() => {
    if (!email) {
      setUrl(null);
      return;
    }
    let cancelled = false;
    const normalized = email.trim().toLowerCase();
    (async () => {
      const bytes = new TextEncoder().encode(normalized);
      const digest = await crypto.subtle.digest("SHA-256", bytes);
      const hex = Array.from(new Uint8Array(digest))
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
      if (!cancelled) {
        setUrl(`https://www.gravatar.com/avatar/${hex}?d=404&s=200`);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [email]);

  return url;
}
