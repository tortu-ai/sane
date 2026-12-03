"use client";

/**
 * 3px domain-colored ribbon spanning the full width at the top of the viewport.
 * Provides ambient visual orientation — "I'm in the blue/purple zone."
 */
export function DomainRibbon() {
  return <div className="h-[var(--ribbon-h)] bg-dom-active" />;
}
