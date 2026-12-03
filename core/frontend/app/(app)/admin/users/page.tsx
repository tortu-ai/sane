// SPDX-License-Identifier: Apache-2.0
"use client";

import { useEffect, useId, useMemo, useState } from "react";
import {
  createColumnHelper,
  useTable,
  type PaginationState,
  type SortingState,
} from "@tanstack/react-table";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@tortu-ai/sane-ui/ui/dialog";

import { AdminPage, AdminSection, StatusMessage } from "@/components/admin/Admin_Page";
import { ConfirmDialog } from "@/components/admin/Confirm_Dialog";
import { DataTable } from "@/components/admin/Data_Table";
import { formatDateTime } from "@/lib/admin/format";
import {
  adminTableFeatures,
  firstPage,
  toLimitOffset,
  toSortParams,
  type AdminTableFeatures,
} from "@/lib/admin/table";
import {
  deleteUser,
  getUser,
  listUsers,
  type AdminUser,
  type AdminUserDetail,
  type Page,
  type UserSort,
  type UserStatus,
} from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";
import { useAuthStore } from "@/lib/stores/auth";

// Plain English for now; these move to the translation catalog with #21.
const TEXT = {
  title: "Users",
  description: "Everyone with an account on this install, deleted accounts included.",
  tableTitle: "All users",
  caption: "Users",
  empty: "No users match.",
  search: "Search by email or name",
  show: "Show",
  statuses: { all: "All users", active: "Active", deleted: "Deleted" } as Record<UserStatus, string>,
  email: "Email",
  name: "Display name",
  admin: "Sane admin",
  created: "Created",
  deleted: "Deleted",
  actions: "Actions",
  view: "View",
  remove: "Delete",
  yes: "Yes",
  no: "No",
  confirmTitle: "Delete this user?",
  confirmBody: (email: string) =>
    `${email} will be signed out everywhere and can't sign in again. Their open invites are revoked. Their groups, connections and history are kept.`,
  confirm: "Delete user",
  deletedMessage: (email: string) => `Deleted ${email}.`,
};

const SORTS: readonly UserSort[] = ["email", "display_name", "created_at", "deleted_at", "is_sane_admin"];
const DEFAULT_SORT = { sort: "created_at" as UserSort, order: "desc" as const };
const EMPTY: AdminUser[] = [];

const helper = createColumnHelper<AdminTableFeatures, AdminUser>();

export default function AdminUsersPage() {
  return (
    <AdminPage page="users" title={TEXT.title} description={TEXT.description} printable>
      {() => <UsersTable />}
    </AdminPage>
  );
}

function UsersTable() {
  const me = useAuthStore((s) => s.user);
  const searchId = useId();
  const statusId = useId();
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState<UserStatus>("all");
  const [sorting, setSorting] = useState<SortingState>([{ id: "created_at", desc: true }]);
  const [pagination, setPagination] = useState<PaginationState>(firstPage());
  const [data, setData] = useState<Page<AdminUser> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [viewing, setViewing] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<AdminUser | null>(null);

  // Search as you type, a moment after the last key.
  useEffect(() => {
    const timer = setTimeout(() => {
      setQ(search);
      setPagination((p) => ({ ...p, pageIndex: 0 }));
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    listUsers({ q, status, ...toSortParams(sorting, SORTS, DEFAULT_SORT), ...toLimitOffset(pagination) })
      .then((page) => {
        if (cancelled) return;
        setData(page);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.detail : "Couldn't load users.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [q, status, sorting, pagination, version]);

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("email", { header: TEXT.email }),
        helper.accessor("display_name", {
          header: TEXT.name,
          cell: (info) => info.getValue() ?? "",
        }),
        helper.accessor("is_sane_admin", {
          header: TEXT.admin,
          sortDescFirst: true,
          cell: (info) => (info.getValue() ? <Badge variant="secondary">{TEXT.yes}</Badge> : TEXT.no),
        }),
        helper.accessor("created_at", {
          header: TEXT.created,
          cell: (info) => formatDateTime(info.getValue()),
        }),
        helper.accessor("deleted_at", {
          header: TEXT.deleted,
          cell: (info) => formatDateTime(info.getValue()),
        }),
        helper.display({
          id: "actions",
          header: TEXT.actions,
          cell: ({ row }) => {
            const user = row.original;
            return (
              <div className="flex gap-1 print:hidden">
                <Button
                  variant="outline"
                  size="xs"
                  onClick={() => setViewing(user.id)}
                  aria-label={`${TEXT.view} ${user.email}`}
                >
                  {TEXT.view}
                </Button>
                {user.deleted_at || user.id === me?.id ? null : (
                  <Button
                    variant="outline"
                    size="xs"
                    onClick={() => setDeleting(user)}
                    aria-label={`${TEXT.remove} ${user.email}`}
                  >
                    {TEXT.remove}
                  </Button>
                )}
              </div>
            );
          },
        }),
      ]),
    [me?.id],
  );

  const table = useTable({
    features: adminTableFeatures,
    // A first click sorts ascending, also before the rows have loaded (see lib/admin/table).
    sortDescFirst: false,
    columns,
    data: data?.items ?? EMPTY,
    rowCount: data?.total ?? 0,
    getRowId: (row) => row.id,
    state: { sorting, pagination },
    onSortingChange: (updater) => {
      setSorting(updater);
      setPagination((p) => ({ ...p, pageIndex: 0 }));
    },
    onPaginationChange: setPagination,
    manualSorting: true,
    manualPagination: true,
    enableSortingRemoval: false,
  });

  return (
    <AdminSection title={TEXT.tableTitle}>
      <div className="mb-3 flex flex-wrap items-end gap-3 print:hidden">
        <div className="min-w-56 flex-1">
          <label htmlFor={searchId} className="mb-1 block text-xs font-medium">
            {TEXT.search}
          </label>
          <input
            id={searchId}
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          />
        </div>
        <div>
          <label htmlFor={statusId} className="mb-1 block text-xs font-medium">
            {TEXT.show}
          </label>
          <select
            id={statusId}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as UserStatus);
              setPagination((p) => ({ ...p, pageIndex: 0 }));
            }}
            className="rounded-md border border-input bg-background px-2 py-1.5 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            {(Object.keys(TEXT.statuses) as UserStatus[]).map((s) => (
              <option key={s} value={s}>
                {TEXT.statuses[s]}
              </option>
            ))}
          </select>
        </div>
      </div>
      <StatusMessage error={error} message={message} />
      <DataTable table={table} caption={TEXT.caption} empty={TEXT.empty} loading={loading} />

      <UserDetailDialog userId={viewing} onClose={() => setViewing(null)} />
      <ConfirmDialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
        title={TEXT.confirmTitle}
        description={deleting ? TEXT.confirmBody(deleting.email) : ""}
        confirmLabel={TEXT.confirm}
        onConfirm={async () => {
          if (!deleting) return;
          await deleteUser(deleting.id);
          setMessage(TEXT.deletedMessage(deleting.email));
          setVersion((v) => v + 1);
        }}
      />
    </AdminSection>
  );
}

function UserDetailDialog({ userId, onClose }: { userId: string | null; onClose: () => void }) {
  const [detail, setDetail] = useState<AdminUserDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!userId) return;
    let cancelled = false;
    getUser(userId)
      .then((next) => {
        if (!cancelled) {
          setDetail(next);
          setError(null);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.detail : "Couldn't load this user.");
      });
    return () => {
      cancelled = true;
      setDetail(null);
    };
  }, [userId]);

  return (
    <Dialog
      open={userId !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{detail?.display_name || detail?.email || "User"}</DialogTitle>
          <DialogDescription>{detail ? detail.email : "Loading…"}</DialogDescription>
        </DialogHeader>
        {error ? (
          <p role="alert" className="text-xs text-destructive">
            {error}
          </p>
        ) : null}
        {detail ? (
          <div className="space-y-3 text-xs">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
              <dt className="text-muted-foreground">{TEXT.admin}</dt>
              <dd>{detail.is_sane_admin ? TEXT.yes : TEXT.no}</dd>
              <dt className="text-muted-foreground">{TEXT.created}</dt>
              <dd>{formatDateTime(detail.created_at)}</dd>
              <dt className="text-muted-foreground">{TEXT.deleted}</dt>
              <dd>{detail.deleted_at ? formatDateTime(detail.deleted_at) : TEXT.no}</dd>
            </dl>
            <div>
              <h3 className="mb-1 text-sm font-medium">Groups</h3>
              {detail.groups.length === 0 ? (
                <p className="text-muted-foreground">Not in any group.</p>
              ) : (
                <ul className="space-y-1">
                  {detail.groups.map((g) => (
                    <li key={g.id} className="flex flex-wrap gap-2 rounded-md bg-surface-2 px-2.5 py-1.5">
                      <span className="font-medium">{g.display_name || g.slug}</span>
                      <span className="text-muted-foreground">{g.role}</span>
                      <span className="text-muted-foreground">{g.status}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}
      </DialogContent>
    </Dialog>
  );
}
