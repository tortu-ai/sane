/**
 * Runtime CSS custom property injection.
 *
 * Applies a token map to document.documentElement so switching themes
 * takes effect without a rebuild. Called by the Themes page + Design
 * Agent preview to drive live previews.
 */

"use client";

export function applyTokensToDocument(tokens: Record<string, string>): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  for (const [key, value] of Object.entries(tokens)) {
    root.style.setProperty(key, value);
  }
}
