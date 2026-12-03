/**
 * Quarry Sources — placeholder.
 */
export default function QuarrySourcesPage() {
  return (
    <div>
      <p className="mb-4 text-xs text-muted-foreground">Configure where Quarry pulls from. Jobs reference these sources.</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <SourceCard name="Work Email" type="Email" items={832} lastSync="3m ago" schedule="Every 15m" healthy />
        <SourceCard name="Research Chat" type="Chat" items={289} lastSync="1h ago" schedule="Daily" healthy />
        <SourceCard name="sane-core" type="Codebase" items={98} lastSync="6h ago" schedule="On push" healthy />
        <SourceCard name="Twitter/X" type="Social" items={47} lastSync="2h ago" schedule="Every 4h" healthy={false} />
        <SourceCard name="Research Uploads" type="File" items={28} lastSync="2d ago" schedule="Manual" healthy />
      </div>
    </div>
  );
}

function SourceCard({ name, type, items, lastSync, schedule, healthy }: {
  name: string; type: string; items: number; lastSync: string; schedule: string; healthy: boolean;
}) {
  return (
    <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
      <div className="mb-1 flex items-center justify-between">
        <span className="text-[13px] font-semibold">{name}</span>
        <span className="rounded bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted-foreground">{type}</span>
      </div>
      <div className="mb-2.5 text-[11px] text-muted-foreground">
        {items} items &middot; {lastSync} &middot; {schedule}
      </div>
      <div className="flex items-center justify-between border-t border-border/50 pt-2">
        <div className="flex items-center gap-1.5 text-[11px]">
          <span className={`h-1.5 w-1.5 rounded-full ${healthy ? "bg-success" : "bg-warning"}`} />
          {healthy ? "Healthy" : "Rate limited"}
        </div>
        <button className="rounded border border-border bg-surface-2 px-2 py-0.5 text-[10px] hover:bg-surface-3">
          Sync
        </button>
      </div>
    </div>
  );
}
