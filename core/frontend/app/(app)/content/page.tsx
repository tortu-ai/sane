/**
 * Content overview — shown when clicking the Content module header.
 */
export default function ContentOverviewPage() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Published</div>
          <div className="text-xl font-bold">8</div>
          <div className="mt-0.5 text-[11px] font-semibold text-mod-neon">+3 this month</div>
        </div>
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Drafts</div>
          <div className="text-xl font-bold">2</div>
          <div className="mt-0.5 text-[11px] text-muted-foreground">1 ready</div>
        </div>
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Total Views</div>
          <div className="text-xl font-bold">3.2K</div>
          <div className="mt-0.5 text-[11px] font-semibold text-mod-neon">+18% this month</div>
        </div>
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Subscribers</div>
          <div className="text-xl font-bold">142</div>
          <div className="mt-0.5 text-[11px] font-semibold text-mod-neon">+12 this month</div>
        </div>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold">Recent Posts</h3>
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border text-left text-muted-foreground">
              <th className="py-1.5 pr-3 font-medium">Title</th>
              <th className="py-1.5 pr-3 font-medium">Status</th>
              <th className="py-1.5 pr-3 font-medium">Views</th>
              <th className="py-1.5 font-medium">Date</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-border/50"><td className="py-2 pr-3">Building a Design Token System with OKLCH</td><td className="py-2 pr-3"><span className="rounded bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">Published</span></td><td className="py-2 pr-3">1,247</td><td className="py-2">Apr 15</td></tr>
            <tr className="border-b border-border/50"><td className="py-2 pr-3">PydanticAI: Structured LLM Outputs</td><td className="py-2 pr-3"><span className="rounded bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">Published</span></td><td className="py-2 pr-3">892</td><td className="py-2">Apr 10</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
