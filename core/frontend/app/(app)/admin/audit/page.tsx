// SPDX-License-Identifier: Apache-2.0
"use client";

import { useEffect, useId, useMemo, useState } from "react";
import { createColumnHelper, useTable, type PaginationState } from "@tanstack/react-table";

import { Button } from "@tortu-ai/sane-ui/ui/button";

import { AdminPage, AdminSection, StatusMessage } from "@/components/admin/Admin_Page";
import { DataTable } from "@/components/admin/Data_Table";
import { activeGroupLabel, can } from "@/lib/admin/access";
import { dayAfter, dayStart, formatDateTime, formatDetails } from "@/lib/admin/format";
import { adminTableFeatures, firstPage, toLimitOffset, type AdminTableFeatures } from "@/lib/admin/table";
import {
  listAudit,
  listGroupAudit,
  type AdminAccess,
  type AuditEvent,
  type AuditQuery,
  type Page,
} from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";

// Plain English for now; these move to the translation catalog with #21.
const TEXT = {
  title: "Audit log",
  description: "Who changed what, and when. Read-only; rows are never changed or deleted.",
  filters: "Filters",
  action: "Action",
  actionHint: "Exact (user.delete), or a prefix ending in a dot (membership.).",
  actor: "Actor",
  actorHint: "An email address or an id.",
  from: "From",
  to: "To",
  scope: "Rows from",
  everywhere: "Every group, and install-wide",
  apply: "Apply filters",
  clear: "Clear",
  caption: (scope: string) => `Audit log: ${scope}`,
  empty: "No audit rows match.",
  when: "When",
  who: "Actor",
  what: "Action",
  target: "Target",
  group: "Group",
  details: "Details",
  system: "Sane",
};

interface Filters {
  action: string;
  actor: string;
  from: string;
  to: string;
}

const NO_FILTERS: Filters = { action: "", actor: "", from: "", to: "" };
const EMPTY: AuditEvent[] = [];
const NO_SORT: [] = [];
const helper = createColumnHelper<AdminTableFeatures, AuditEvent>();

export default function AdminAuditPage() {
  return (
    <AdminPage page="audit" title={TEXT.title} description={TEXT.description} printable>
      {(access) => <AuditLog key={access.active_group?.id ?? "none"} access={access} />}
    </AdminPage>
  );
}

function actorText(e: AuditEvent): string {
  if (e.actor_kind === "system") return TEXT.system;
  if (e.actor_email) return e.actor_email;
  return `${e.actor_kind}: ${e.actor_id ?? ""}`;
}

function AuditLog({ access }: { access: AdminAccess }) {
  const groupOnly = !access.is_sane_admin;
  const group = access.active_group;
  const groupName = activeGroupLabel(access);
  // A super admin reads everything, or narrows to the active group; a group
  // admin reads only the active group's rows.
  const [scope, setScope] = useState<"all" | "group">(groupOnly ? "group" : "all");
  const [draft, setDraft] = useState<Filters>(NO_FILTERS);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [pagination, setPagination] = useState<PaginationState>(firstPage());
  const [data, setData] = useState<Page<AuditEvent> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const ids = {
    action: useId(),
    actionHint: useId(),
    actor: useId(),
    actorHint: useId(),
    from: useId(),
    to: useId(),
    scope: useId(),
  };

  const readsGroup = scope === "group" && group !== null && (access.is_sane_admin || can(access, "audit.view"));

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const query: AuditQuery = {
      action: filters.action,
      actor: filters.actor,
      since: dayStart(filters.from),
      until: dayAfter(filters.to),
      ...toLimitOffset(pagination),
    };
    const request = readsGroup ? listGroupAudit(group!.id, query) : listAudit(query);
    request
      .then((page) => {
        if (cancelled) return;
        setData(page);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.detail : "Couldn't load the audit log.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [filters, pagination, readsGroup, group]);

  const showGroupColumn = !readsGroup;
  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("occurred_at", {
          header: TEXT.when,
          enableSorting: false,
          cell: (info) => formatDateTime(info.getValue()),
        }),
        helper.accessor("action", { header: TEXT.what, enableSorting: false }),
        helper.display({ id: "actor", header: TEXT.who, cell: ({ row }) => actorText(row.original) }),
        helper.display({
          id: "target",
          header: TEXT.target,
          cell: ({ row }) =>
            row.original.target_kind ? `${row.original.target_kind}: ${row.original.target_id ?? ""}` : "",
        }),
        ...(showGroupColumn
          ? [
              helper.accessor("tenant_id", {
                header: TEXT.group,
                enableSorting: false,
                cell: (info) => info.getValue() ?? "",
              }),
            ]
          : []),
        helper.accessor("details", {
          header: TEXT.details,
          enableSorting: false,
          cell: (info) => (
            <span className="block max-w-72 whitespace-normal break-words">{formatDetails(info.getValue())}</span>
          ),
        }),
      ]),
    [showGroupColumn],
  );

  const table = useTable({
    features: adminTableFeatures,
    // A first click sorts ascending, also before the rows have loaded (see lib/admin/table).
    sortDescFirst: false,
    columns,
    data: data?.items ?? EMPTY,
    rowCount: data?.total ?? 0,
    getRowId: (row) => row.id,
    state: { sorting: NO_SORT, pagination },
    onPaginationChange: setPagination,
    manualSorting: true,
    manualPagination: true,
  });

  const apply = (e: React.FormEvent) => {
    e.preventDefault();
    setFilters(draft);
    setPagination((p) => ({ ...p, pageIndex: 0 }));
  };

  const clear = () => {
    setDraft(NO_FILTERS);
    setFilters(NO_FILTERS);
    setPagination((p) => ({ ...p, pageIndex: 0 }));
  };

  const inputClass =
    "w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";
  const scopeLabel = readsGroup ? (groupName ?? "") : TEXT.everywhere;

  return (
    <AdminSection title={readsGroup && groupName ? `${TEXT.title}: ${groupName}` : TEXT.title}>
      <form onSubmit={apply} aria-label={TEXT.filters} className="mb-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4 print:hidden">
        {!groupOnly && group ? (
          <div className="sm:col-span-2 lg:col-span-4">
            <label htmlFor={ids.scope} className="mb-1 block text-xs font-medium">
              {TEXT.scope}
            </label>
            <select
              id={ids.scope}
              value={scope}
              onChange={(e) => {
                setScope(e.target.value as "all" | "group");
                setPagination((p) => ({ ...p, pageIndex: 0 }));
              }}
              className="rounded-md border border-input bg-background px-2 py-1.5 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              <option value="all">{TEXT.everywhere}</option>
              <option value="group">{groupName}</option>
            </select>
          </div>
        ) : null}
        <div>
          <label htmlFor={ids.action} className="mb-1 block text-xs font-medium">
            {TEXT.action}
          </label>
          <input
            id={ids.action}
            value={draft.action}
            onChange={(e) => setDraft({ ...draft, action: e.target.value })}
            aria-describedby={ids.actionHint}
            className={inputClass}
          />
          <p id={ids.actionHint} className="mt-1 text-[11px] text-muted-foreground">
            {TEXT.actionHint}
          </p>
        </div>
        <div>
          <label htmlFor={ids.actor} className="mb-1 block text-xs font-medium">
            {TEXT.actor}
          </label>
          <input
            id={ids.actor}
            value={draft.actor}
            onChange={(e) => setDraft({ ...draft, actor: e.target.value })}
            aria-describedby={ids.actorHint}
            className={inputClass}
          />
          <p id={ids.actorHint} className="mt-1 text-[11px] text-muted-foreground">
            {TEXT.actorHint}
          </p>
        </div>
        <div>
          <label htmlFor={ids.from} className="mb-1 block text-xs font-medium">
            {TEXT.from}
          </label>
          <input
            id={ids.from}
            type="date"
            value={draft.from}
            onChange={(e) => setDraft({ ...draft, from: e.target.value })}
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor={ids.to} className="mb-1 block text-xs font-medium">
            {TEXT.to}
          </label>
          <input
            id={ids.to}
            type="date"
            value={draft.to}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
            className={inputClass}
          />
        </div>
        <div className="flex gap-2 sm:col-span-2 lg:col-span-4">
          <Button type="submit">{TEXT.apply}</Button>
          <Button type="button" variant="outline" onClick={clear}>
            {TEXT.clear}
          </Button>
        </div>
      </form>
      <StatusMessage error={error} />
      <DataTable table={table} caption={TEXT.caption(scopeLabel)} empty={TEXT.empty} loading={loading} />
    </AdminSection>
  );
}
