/**
 * Quarry overview — shown when clicking the Quarry module header.
 * Stat cards + recent activity table.
 */
export default function QuarryOverviewPage() {
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Total Items" value="1,247" change="+34 this week" />
        <StatCard label="Active Jobs" value="3" change="All running" muted />
        <StatCard label="Pending Review" value="12" change="4 receipts, 8 URLs" />
        <StatCard label="Sources" value="5" change="All healthy" />
      </div>

      <div>
        <h3 className="mb-2 text-sm font-semibold">Recent Activity</h3>
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border text-left text-muted-foreground">
              <th className="py-1.5 pr-3 font-medium">Item</th>
              <th className="py-1.5 pr-3 font-medium">Job</th>
              <th className="py-1.5 pr-3 font-medium">Status</th>
              <th className="py-1.5 font-medium">When</th>
            </tr>
          </thead>
          <tbody className="text-foreground">
            <tr className="border-b border-border/50">
              <td className="py-2 pr-3">Office supplies order #1001</td>
              <td className="py-2 pr-3">Business Receipts</td>
              <td className="py-2 pr-3"><Badge>Pending</Badge></td>
              <td className="py-2">3 min ago</td>
            </tr>
            <tr className="border-b border-border/50">
              <td className="py-2 pr-3">Hosting invoice #2042</td>
              <td className="py-2 pr-3">Business Receipts</td>
              <td className="py-2 pr-3"><Badge>Pending</Badge></td>
              <td className="py-2">3 min ago</td>
            </tr>
            <tr className="border-b border-border/50">
              <td className="py-2 pr-3">https://arxiv.org/abs/2406.08414</td>
              <td className="py-2 pr-3">AI Research</td>
              <td className="py-2 pr-3"><Badge variant="info">Enriching</Badge></td>
              <td className="py-2">1 hr ago</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  change,
  muted = false,
}: {
  label: string;
  value: string;
  change: string;
  muted?: boolean;
}) {
  return (
    <div className="rounded-xl bg-mod-card p-3.5 ring-1 ring-foreground/10">
      <div className="text-[11px] text-muted-foreground">{label}</div>
      <div className="text-xl font-bold">{value}</div>
      <div
        className={`mt-0.5 text-[11px] font-semibold ${
          muted ? "text-muted-foreground" : "text-mod-neon"
        }`}
      >
        {change}
      </div>
    </div>
  );
}

function Badge({
  children,
  variant = "warning",
}: {
  children: React.ReactNode;
  variant?: "warning" | "info" | "success";
}) {
  const colors = {
    warning: "bg-warning/15 text-warning",
    info: "bg-info/15 text-info",
    success: "bg-success/15 text-success",
  };
  return (
    <span className={`inline-flex rounded px-1.5 py-0.5 text-[10px] font-medium ${colors[variant]}`}>
      {children}
    </span>
  );
}
