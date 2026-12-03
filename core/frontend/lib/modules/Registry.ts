import type { SaneModule, SaneDomain } from "./Types";

/**
 * Static module registry.
 *
 * This is the single source of truth for what modules exist and how they
 * dock into the shell. Module content (pages, components) lives in the
 * route tree — this registry defines the shell contract metadata only.
 *
 * Modules are listed alphabetically per convention.
 */
export const MODULES: SaneModule[] = [
  {
    id: "content",
    name: "Content",
    icon: "✎",
    accentHue: 250,
    navItems: [
      { label: "Compose", href: "/content/compose", viewId: "compose" },
      { label: "Published", href: "/content/published", viewId: "published" },
      { label: "Analytics", href: "/content/analytics", viewId: "analytics" },
    ],
    subbarConfig: {
      overview: { title: "Overview" },
      compose: { title: "Compose" },
      published: { title: "Published" },
      analytics: { title: "Analytics" },
    },
  },
  {
    id: "ledger",
    name: "Ledger",
    icon: "📗",
    accentHue: 145,
    navItems: [
      { label: "Accounts", href: "/ledger/accounts", viewId: "accounts" },
      { label: "Reconciliation", href: "/ledger/reconciliation", viewId: "reconciliation" },
      { label: "Reports", href: "/ledger/reports", viewId: "reports" },
    ],
    subbarConfig: {
      overview: { title: "Overview" },
      accounts: { title: "Accounts" },
      reconciliation: { title: "Reconciliation" },
      reports: { title: "Reports" },
    },
  },
  {
    id: "quarry",
    name: "Quarry",
    icon: "⛏",
    accentHue: 95,
    navItems: [
      { label: "Job Status", href: "/quarry/jobs", viewId: "jobs" },
      {
        label: "Library",
        href: "/quarry/library",
        viewId: "library",
        actions: [{ label: "Add Report", href: "/quarry/library?action=add" }],
      },
      {
        label: "Sources",
        href: "/quarry/sources",
        viewId: "sources",
        actions: [{ label: "Add Source", href: "/quarry/sources?action=add" }],
      },
    ],
    subbarConfig: {
      overview: { title: "Overview" },
      jobs: { title: "Job Status" },
      library: { title: "Library" },
      sources: { title: "Sources" },
    },
  },
];

/** Module lookup by ID. */
export const MODULE_MAP: Record<string, SaneModule> = Object.fromEntries(
  MODULES.map((m) => [m.id, m])
);

/**
 * Static domain registry.
 *
 * Domains are hardcoded for now — the backend domain CRUD and ACL system
 * is a separate effort. The UI is wired to switch between these.
 */
export const DOMAINS: SaneDomain[] = [
  {
    id: "work",
    label: "Work",
    color: "oklch(0.55 0.16 250)",
    moduleIds: ["content", "ledger", "quarry"],
  },
  {
    id: "personal",
    label: "Personal",
    color: "oklch(0.55 0.16 310)",
    moduleIds: ["ledger", "quarry"],
  },
];

/** Domain lookup by ID. */
export const DOMAIN_MAP: Record<string, SaneDomain> = Object.fromEntries(
  DOMAINS.map((d) => [d.id, d])
);
