"use client";

import { useId } from "react";

import { useShellStore } from "@/lib/stores/Shell";
import { DOMAINS, DOMAIN_MAP } from "@/lib/modules/Registry";

/**
 * Domain dropdown in the sidebar. Shows "Sane: DomainName" and lets
 * the user switch between work domains they have access to.
 */
export function DomainSelector() {
  const activeDomainId = useShellStore((s) => s.activeDomainId);
  const setDomain = useShellStore((s) => s.setDomain);
  const domain = DOMAIN_MAP[activeDomainId];
  const selectId = useId();

  return (
    <div className="border-b border-border px-3 py-2">
      <div className="mb-1 flex items-center gap-1.5 text-lg font-extrabold tracking-tight">
        <span>Sane</span>
        <span className="font-normal text-muted-foreground">:</span>
        {/* --dom-<id>-text keeps the name at WCAG AA contrast in both themes;
            the raw domain color is the fallback for a domain without one. */}
        <span
          style={{ color: `var(--dom-${activeDomainId}-text, ${domain?.color ?? "inherit"})` }}
          className="font-bold"
        >
          {domain?.label ?? activeDomainId}
        </span>
      </div>
      <label htmlFor={selectId} className="sr-only">
        Domain
      </label>
      <select
        id={selectId}
        value={activeDomainId}
        onChange={(e) => setDomain(e.target.value)}
        className="w-full rounded-md border border-border bg-surface-1 px-2.5 py-1 text-xs font-medium text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
      >
        {DOMAINS.map((d) => (
          <option key={d.id} value={d.id}>
            {d.label}
          </option>
        ))}
      </select>
    </div>
  );
}
