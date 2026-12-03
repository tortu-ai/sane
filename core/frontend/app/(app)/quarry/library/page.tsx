/**
 * Quarry Library — placeholder.
 */
export default function QuarryLibraryPage() {
  return (
    <div>
      <p className="mb-4 text-xs text-muted-foreground">Browse collected items by job.</p>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-border text-left text-muted-foreground">
            <th className="py-1.5 pr-3 font-medium">Title</th>
            <th className="py-1.5 pr-3 font-medium">Job</th>
            <th className="py-1.5 pr-3 font-medium">Source</th>
            <th className="py-1.5 pr-3 font-medium">Type</th>
            <th className="py-1.5 font-medium">Stored</th>
          </tr>
        </thead>
        <tbody>
          <Row title="AWS invoice — Mar 2026" job="Business Receipts" source="Gmail" type="Receipt" date="Apr 1" />
          <Row title="Attention Is All You Need" job="AI Research" source="Research Chat" type="URL" date="Mar 28" />
          <Row title="FastAPI DI pattern" job="Code Patterns" source="sane-core" type="Code" date="Mar 25" />
        </tbody>
      </table>
    </div>
  );
}

function Row({ title, job, source, type, date }: {
  title: string; job: string; source: string; type: string; date: string;
}) {
  return (
    <tr className="border-b border-border/50 hover:bg-mod-card cursor-pointer">
      <td className="py-2 pr-3">{title}</td>
      <td className="py-2 pr-3 text-muted-foreground">{job}</td>
      <td className="py-2 pr-3 text-muted-foreground">{source}</td>
      <td className="py-2 pr-3"><span className="rounded bg-surface-2 px-1.5 py-0.5 text-[10px]">{type}</span></td>
      <td className="py-2 text-muted-foreground">{date}</td>
    </tr>
  );
}
