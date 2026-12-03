"use client";

import { useTranslations } from "next-intl";
import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

/**
 * Theme selector — lets the user choose light, dark, or system theme.
 * Uses next-themes under the hood (already configured in root layout).
 */
export function ThemeToggle() {
  const t = useTranslations("sane.theme");
  const { theme, setTheme } = useTheme();
  const [mounted, setMounted] = useState(false);

  // Avoid hydration mismatch — next-themes reads from localStorage on mount.
  // The single setState in an effect is the canonical "have I mounted yet?"
  // signal; refactoring to useSyncExternalStore is overkill for one boolean.
  // (react-hooks/set-state-in-effect is Next 16 / react-hooks@6 only — not
  // present in the pinned Next 15 / react-hooks@5 toolchain.)
  useEffect(() => { setMounted(true); }, []);

  if (!mounted) {
    return (
      <div className="flex gap-1 rounded-lg bg-surface-2 p-1">
        <div className="h-7 w-16 rounded-md" />
        <div className="h-7 w-16 rounded-md" />
        <div className="h-7 w-16 rounded-md" />
      </div>
    );
  }

  const options = [
    { value: "light", label: t("light") },
    { value: "dark", label: t("dark") },
    { value: "system", label: t("system") },
  ] as const;

  return (
    <div className="flex gap-1 rounded-lg bg-surface-2 p-1">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          aria-pressed={theme === opt.value}
          onClick={() => setTheme(opt.value)}
          className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
            theme === opt.value
              ? "bg-surface-0 text-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}
