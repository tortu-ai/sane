/**
 * Quarry Job Status — placeholder.
 */
export default function QuarryJobsPage() {
  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      <JobCard name="AI Research" desc="AI/ML papers, articles, discussions." sources={["Work Email", "Research Chat", "Twitter/X"]} items={423} pending={8} last="3m ago" />
      <JobCard name="Business Receipts" desc="Receipts and invoices for tax prep." sources={["Work Email"]} items={289} pending={4} last="3m ago" />
      <JobCard name="Code Patterns" desc="Reusable patterns from repos." sources={["sane-core", "example-app"]} items={98} pending={0} last="6h ago" />
    </div>
  );
}

function JobCard({ name, desc, sources, items, pending, last }: {
  name: string; desc: string; sources: string[]; items: number; pending: number; last: string;
}) {
  return (
    <div className="cursor-pointer rounded-xl bg-mod-card p-4 ring-1 ring-foreground/10 transition-colors hover:ring-mod-active">
      <div className="mb-1.5 flex items-center justify-between">
        <span className="text-sm font-semibold">{name}</span>
        <span className="rounded px-2 py-0.5 text-[10px] font-medium bg-success/15 text-success">Active</span>
      </div>
      <p className="mb-2 text-xs text-muted-foreground">{desc}</p>
      <div className="mb-2 flex flex-wrap gap-1">
        {sources.map((s) => (
          <span key={s} className="rounded bg-surface-2 px-1.5 py-0.5 text-[10px] text-muted-foreground">{s}</span>
        ))}
      </div>
      <div className="flex gap-3 border-t border-border/50 pt-2 text-[11px] text-muted-foreground">
        <span><strong className="text-foreground">{items}</strong> items</span>
        <span><strong className="text-foreground">{pending}</strong> pending</span>
        <span>Last: {last}</span>
      </div>
    </div>
  );
}
