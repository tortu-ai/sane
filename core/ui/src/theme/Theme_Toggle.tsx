"use client";

import { useTheme } from "next-themes";
import { useEffect, useState } from "react";

/** The toggle's words; pass translated ones (English by default). */
export interface ThemeToggleLabels {
  light: string;
  dark: string;
  system: string;
  /** The group's name when no `labelledBy` element names it. */
  colorMode: string;
}

const ENGLISH: ThemeToggleLabels = {
  light: "Light",
  dark: "Dark",
  system: "System",
  colorMode: "Color mode",
};

/**
 * Theme selector — lets the user choose light, dark, or system theme.
 * Uses next-themes under the hood (already configured in root layout).
 */
export function ThemeToggle({
  labelledBy,
  labels = ENGLISH,
}: { labelledBy?: string; labels?: ThemeToggleLabels } = {}) {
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
    { value: "light", label: labels.light },
    { value: "dark", label: labels.dark },
    { value: "system", label: labels.system },
  ] as const;

  return (
    <div
      role="group"
      aria-labelledby={labelledBy}
      aria-label={labelledBy ? undefined : labels.colorMode}
      className="flex gap-1 rounded-lg bg-surface-2 p-1"
    >
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          onClick={() => setTheme(opt.value)}
          aria-pressed={theme === opt.value}
          className={`rounded-md px-3 py-1 text-xs font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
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
