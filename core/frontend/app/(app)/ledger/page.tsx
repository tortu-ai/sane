/**
 * Ledger overview — shown when clicking the Ledger module header.
 */
export default function LedgerOverviewPage() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">This Month</div>
          <div className="text-xl font-bold">$4,247</div>
          <div className="mt-0.5 text-[11px] font-semibold text-mod-neon">+$820 vs last</div>
        </div>
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Transactions</div>
          <div className="text-xl font-bold">23</div>
          <div className="mt-0.5 text-[11px] text-muted-foreground">18 reconciled</div>
        </div>
        <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
          <div className="text-[11px] text-muted-foreground">Unreconciled</div>
          <div className="text-xl font-bold">2</div>
          <div className="mt-0.5 text-[11px] font-semibold text-mod-neon">Needs attention</div>
        </div>
      </div>
      <div>
        <h3 className="mb-2 text-sm font-semibold">Recent Transactions</h3>
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border text-left text-muted-foreground">
              <th className="py-1.5 pr-3 font-medium">Description</th>
              <th className="py-1.5 pr-3 font-medium">Account</th>
              <th className="py-1.5 pr-3 font-medium">Amount</th>
              <th className="py-1.5 pr-3 font-medium">Status</th>
              <th className="py-1.5 font-medium">Date</th>
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-border/50"><td className="py-2 pr-3">AWS Infrastructure</td><td className="py-2 pr-3">Checking</td><td className="py-2 pr-3">-$142.38</td><td className="py-2 pr-3"><span className="rounded bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">Reconciled</span></td><td className="py-2">Apr 1</td></tr>
            <tr className="border-b border-border/50"><td className="py-2 pr-3">Client — Acme</td><td className="py-2 pr-3">Checking</td><td className="py-2 pr-3">+$3,200</td><td className="py-2 pr-3"><span className="rounded bg-success/15 px-1.5 py-0.5 text-[10px] font-medium text-success">Reconciled</span></td><td className="py-2">Apr 5</td></tr>
            <tr className="border-b border-border/50"><td className="py-2 pr-3">DigitalOcean</td><td className="py-2 pr-3">CC</td><td className="py-2 pr-3">-$96.00</td><td className="py-2 pr-3"><span className="rounded bg-warning/15 px-1.5 py-0.5 text-[10px] font-medium text-warning">Pending</span></td><td className="py-2">Apr 18</td></tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}
