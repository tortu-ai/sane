// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useMemo, useState } from "react";
import { createColumnHelper, useTable, type PaginationState } from "@tanstack/react-table";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@tortu-ai/sane-ui/ui/dialog";

import { AdminPage, AdminSection, StatusMessage } from "@/components/admin/Admin_Page";
import { ConfirmDialog } from "@/components/admin/Confirm_Dialog";
import { DataTable } from "@/components/admin/Data_Table";
import { ShownOnce } from "@/components/admin/Shown_Once";
import { activeGroupLabel, can } from "@/lib/admin/access";
import { expiryFromDay } from "@/lib/admin/format";
import { adminTableFeatures, firstPage, toLimitOffset, type AdminTableFeatures } from "@/lib/admin/table";
import { useAdminDateTime } from "@/lib/admin/use-date-time";
import {
  issueServiceKey,
  listServiceKeys,
  revokeServiceKey,
  type AdminAccess,
  type IssuedServiceKey,
  type KeyScope,
  type Page,
  type ServiceKey,
} from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";

const helper = createColumnHelper<AdminTableFeatures, ServiceKey>();
const EMPTY: ServiceKey[] = [];
const NO_SORT: [] = [];

export default function AdminKeysPage() {
  const t = useTranslations("sane.admin.keys");
  return (
    <AdminPage page="keys" title={t("title")} description={t("description")}>
      {(access) => <KeysAdmin key={access.active_group?.id ?? "none"} access={access} />}
    </AdminPage>
  );
}

function KeysAdmin({ access }: { access: AdminAccess }) {
  const t = useTranslations("sane.admin.keys");
  const group = access.active_group;
  const groupName = activeGroupLabel(access);
  const groupKeys = group !== null && can(access, "service_keys.manage");
  return (
    <div className="space-y-5">
      {access.is_sane_admin ? (
        <KeysSection
          scope={{ kind: "app" }}
          title={t("appTitle")}
          description={t("appDescription")}
          grantable={access.registered_permissions}
        />
      ) : null}
      {groupKeys && group ? (
        <KeysSection
          scope={{ kind: "group", groupId: group.id }}
          title={t("groupTitle", { group: groupName ?? group.slug })}
          description={t("groupDescription")}
          grantable={access.group_permissions}
        />
      ) : null}
    </div>
  );
}

function KeysSection({
  scope,
  title,
  description,
  grantable,
}: {
  scope: KeyScope;
  title: string;
  description: string;
  grantable: string[];
}) {
  const t = useTranslations("sane.admin");
  const formatDateTime = useAdminDateTime();
  const [pagination, setPagination] = useState<PaginationState>(firstPage());
  const [data, setData] = useState<Page<ServiceKey> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const [revoking, setRevoking] = useState<ServiceKey | null>(null);
  const [issuing, setIssuing] = useState(false);
  const [issued, setIssued] = useState<IssuedServiceKey | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    listServiceKeys(scope, toLimitOffset(pagination))
      .then((page) => {
        if (cancelled) return;
        setData(page);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.detail : t("keys.loadFailed"));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // scope is a fresh object each render; its identity is kind + group id.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scope.kind, scope.kind === "group" ? scope.groupId : null, pagination, version, t]);

  const columns = useMemo(
    () =>
      helper.columns([
        helper.accessor("name", { header: t("keys.name"), enableSorting: false }),
        ...(scope.kind === "app"
          ? [helper.accessor("owner_id", { header: t("keys.app"), enableSorting: false })]
          : []),
        helper.accessor("prefix", {
          header: t("keys.prefix"),
          enableSorting: false,
          cell: (info) => <code className="font-mono">sane_{info.getValue()}…</code>,
        }),
        helper.accessor("permissions", {
          header: t("keys.permissions"),
          enableSorting: false,
          cell: (info) => (
            <span className="block max-w-64 whitespace-normal">{info.getValue().join(", ")}</span>
          ),
        }),
        helper.accessor("expires_at", {
          header: t("keys.expires"),
          enableSorting: false,
          cell: (info) => (info.getValue() ? formatDateTime(info.getValue()) : t("keys.never")),
        }),
        helper.accessor("last_used_at", {
          header: t("keys.lastUsed"),
          enableSorting: false,
          cell: (info) => (info.getValue() ? formatDateTime(info.getValue()) : t("keys.notUsed")),
        }),
        helper.accessor("status", {
          header: t("keys.status"),
          enableSorting: false,
          cell: ({ row }) => {
            const key = row.original;
            const label = t(`keys.statuses.${key.status}`);
            return (
              <span className="flex flex-wrap items-center gap-1">
                <Badge variant={key.status === "active" ? "secondary" : "outline"}>{label}</Badge>
                {key.revoked_at ? (
                  <span className="text-muted-foreground">{formatDateTime(key.revoked_at)}</span>
                ) : null}
              </span>
            );
          },
        }),
        helper.display({
          id: "actions",
          header: t("common.actions"),
          cell: ({ row }) =>
            row.original.status === "revoked" ? null : (
              <Button
                variant="outline"
                size="xs"
                onClick={() => setRevoking(row.original)}
                aria-label={t("keys.revokeKey", { name: row.original.name })}
              >
                {t("keys.revoke")}
              </Button>
            ),
        }),
      ]),
    [formatDateTime, scope.kind, t],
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

  return (
    <AdminSection
      title={title}
      description={description}
      actions={
        <Button size="sm" onClick={() => setIssuing(true)}>
          {t("keys.issue")}
        </Button>
      }
    >
      <StatusMessage error={error} message={message} />
      <DataTable table={table} caption={title} empty={t("keys.empty")} loading={loading} />

      <ConfirmDialog
        open={revoking !== null}
        onOpenChange={(open) => {
          if (!open) setRevoking(null);
        }}
        title={t("keys.confirmRevoke")}
        description={
          revoking ? t("keys.confirmRevokeBody", { name: revoking.name, prefix: revoking.prefix }) : ""
        }
        confirmLabel={t("keys.revoke")}
        onConfirm={async () => {
          if (!revoking) return;
          await revokeServiceKey(scope, revoking.id);
          setMessage(t("keys.revoked", { name: revoking.name }));
          setVersion((v) => v + 1);
        }}
      />

      <IssueKeyDialog
        open={issuing}
        scope={scope}
        grantable={grantable}
        onClose={() => setIssuing(false)}
        onIssued={(key) => {
          setIssuing(false);
          setIssued(key);
          setVersion((v) => v + 1);
        }}
      />

      <Dialog
        open={issued !== null}
        onOpenChange={(open) => {
          if (!open) setIssued(null);
        }}
      >
        <DialogContent className="sm:max-w-lg">
          <DialogHeader>
            <DialogTitle>{t("keys.issuedTitle")}</DialogTitle>
            <DialogDescription>{issued ? t("keys.issuedBody", { name: issued.name }) : ""}</DialogDescription>
          </DialogHeader>
          {issued ? (
            <ShownOnce label={t("keys.keyLabel")} value={issued.key} warning={t("keys.warning")} />
          ) : null}
          <DialogFooter>
            <Button onClick={() => setIssued(null)}>{t("common.done")}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </AdminSection>
  );
}

function IssueKeyDialog({
  open,
  scope,
  grantable,
  onClose,
  onIssued,
}: {
  open: boolean;
  scope: KeyScope;
  grantable: string[];
  onClose: () => void;
  onIssued: (key: IssuedServiceKey) => void;
}) {
  const t = useTranslations("sane.admin");
  const [name, setName] = useState("");
  const [appId, setAppId] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [expiry, setExpiry] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const nameId = useId();
  const appId_ = useId();
  const appHintId = useId();
  const expiryId = useId();
  const errorId = useId();

  const reset = () => {
    setName("");
    setAppId("");
    setPicked([]);
    setExpiry("");
    setError(null);
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (picked.length === 0) {
      setError(t("keys.pickPermission"));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const key = await issueServiceKey(scope, {
        name: name.trim(),
        permissions: picked,
        expires_at: expiryFromDay(expiry),
        ...(scope.kind === "app" ? { app_id: appId.trim() } : {}),
      });
      reset();
      onIssued(key);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("keys.issueFailed"));
    } finally {
      setBusy(false);
    }
  };

  const inputClass =
    "w-full rounded-md border border-input bg-background px-2.5 py-1.5 text-sm text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring";

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) {
          reset();
          onClose();
        }
      }}
    >
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t("keys.issueTitle")}</DialogTitle>
          <DialogDescription>{t("keys.issueBody")}</DialogDescription>
        </DialogHeader>
        <form method="post" onSubmit={(e) => void submit(e)} className="space-y-3" noValidate>
          <div>
            <label htmlFor={nameId} className="mb-1 block text-xs font-medium">
              {t("keys.name")}
            </label>
            <input
              id={nameId}
              required
              maxLength={200}
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={inputClass}
            />
          </div>
          {scope.kind === "app" ? (
            <div>
              <label htmlFor={appId_} className="mb-1 block text-xs font-medium">
                {t("keys.appId")}
              </label>
              <input
                id={appId_}
                required
                maxLength={100}
                value={appId}
                onChange={(e) => setAppId(e.target.value)}
                aria-describedby={appHintId}
                className={inputClass}
              />
              <p id={appHintId} className="mt-1 text-[11px] text-muted-foreground">
                {t("keys.appIdHint")}
              </p>
            </div>
          ) : null}
          <fieldset>
            <legend className="mb-1 text-xs font-medium">{t("keys.permissions")}</legend>
            <div className="grid max-h-48 gap-1 overflow-y-auto sm:grid-cols-2">
              {grantable.map((permission) => (
                <label key={permission} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={picked.includes(permission)}
                    onChange={(e) =>
                      setPicked((current) =>
                        e.target.checked
                          ? [...current, permission]
                          : current.filter((p) => p !== permission),
                      )
                    }
                    className="size-4 accent-primary"
                  />
                  <code className="font-mono">{permission}</code>
                </label>
              ))}
            </div>
          </fieldset>
          <div>
            <label htmlFor={expiryId} className="mb-1 block text-xs font-medium">
              {t("keys.expiry")}
            </label>
            <input
              id={expiryId}
              type="date"
              value={expiry}
              onChange={(e) => setExpiry(e.target.value)}
              className={inputClass}
            />
          </div>
          {error ? (
            <p id={errorId} role="alert" className="text-xs text-destructive">
              {error}
            </p>
          ) : null}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                reset();
                onClose();
              }}
            >
              {t("common.cancel")}
            </Button>
            <Button type="submit" disabled={busy || name.trim() === ""}>
              {t("keys.submit")}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
