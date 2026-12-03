"use client";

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

  return (
    <div className="border-b border-border px-3 py-2">
      <div className="mb-1 flex items-center gap-1.5 text-lg font-extrabold tracking-tight">
        <span>Sane</span>
        <span className="font-normal text-muted-foreground">:</span>
        <span style={{ color: domain?.color }} className="font-bold">
          {domain?.label ?? activeDomainId}
        </span>
      </div>
      <select
        value={activeDomainId}
        onChange={(e) => setDomain(e.target.value)}
        className="w-full rounded-md border border-border bg-surface-1 px-2.5 py-1 text-xs font-medium text-foreground outline-none focus:border-[var(--dom-active)]"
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
