// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { Badge } from "@tortu-ai/sane-ui/ui/badge";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import { Switch } from "@tortu-ai/sane-ui/ui/switch";

import { AdminPage, AdminSection, StatusMessage } from "@/components/admin/Admin_Page";
import { ConfirmDialog } from "@/components/admin/Confirm_Dialog";
import { pluginNotice, waitingForRestart } from "@/lib/admin/plugins";
import {
  listPluginSwitches,
  restartServer,
  setPluginSwitch,
  type AdminPlugin,
  type AdminPlugins,
} from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";

/** How long to wait for the server to come back after a restart, and how often to look. */
const RESTART_WAIT_MS = 90_000;
const RESTART_POLL_MS = 2_000;

export default function AdminPluginsPage() {
  const t = useTranslations("sane.admin.plugins");
  return (
    <AdminPage page="plugins" title={t("title")} description={t("description")}>
      {() => <PluginsAdmin />}
    </AdminPage>
  );
}

function PluginsAdmin() {
  const t = useTranslations("sane.admin");
  const [data, setData] = useState<AdminPlugins | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmRestart, setConfirmRestart] = useState(false);
  const [restarting, setRestarting] = useState(false);

  const load = useCallback(async () => {
    const next = await listPluginSwitches();
    setData(next);
    setError(null);
    return next;
  }, []);

  useEffect(() => {
    let cancelled = false;
    listPluginSwitches()
      .then((next) => {
        if (cancelled) return;
        setData(next);
        setError(null);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof ApiError ? err.detail : t("plugins.loadFailed"));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [t]);

  const toggle = async (plugin: AdminPlugin, on: boolean) => {
    setBusyId(plugin.id);
    setMessage(null);
    setError(null);
    try {
      const row = await setPluginSwitch(plugin.id, on);
      setData((prev) =>
        prev ? { ...prev, items: prev.items.map((p) => (p.id === row.id ? row : p)) } : prev,
      );
      setMessage(t(on ? "plugins.switchedOn" : "plugins.switchedOff", { name: row.name }));
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : t("plugins.switchFailed"));
    } finally {
      setBusyId(null);
    }
  };

  // The confirm dialog shows a refused restart; once accepted, wait for the server.
  const restart = async () => {
    await restartServer();
    void waitForRestart();
  };

  const waitForRestart = async () => {
    setRestarting(true);
    setMessage(t("plugins.restarting"));
    // The server answers first, then stops; wait for it to go and come back.
    const deadline = Date.now() + RESTART_WAIT_MS;
    await new Promise((resolve) => setTimeout(resolve, RESTART_POLL_MS));
    while (Date.now() < deadline) {
      try {
        const next = await load();
        if (waitingForRestart(next.items).length === 0) {
          setRestarting(false);
          setMessage(t("plugins.restarted"));
          return;
        }
      } catch {
        // Still down; look again.
      }
      await new Promise((resolve) => setTimeout(resolve, RESTART_POLL_MS));
    }
    setRestarting(false);
    setMessage(null);
    setError(t("plugins.restartSlow"));
  };

  const items = data?.items ?? [];
  const pending = waitingForRestart(items);

  return (
    <div className="space-y-5">
      <AdminSection title={t("plugins.listTitle")} description={t("plugins.dataKept")}>
        <StatusMessage error={error} message={message} />
        {loading ? (
          <p className="text-sm text-muted-foreground">{t("plugins.loading")}</p>
        ) : items.length === 0 && !error ? (
          <p className="text-sm text-muted-foreground">{t("plugins.empty")}</p>
        ) : (
          <ul className="mt-2 divide-y divide-foreground/10">
            {items.map((plugin) => (
              <PluginRow
                key={plugin.id}
                plugin={plugin}
                busy={busyId === plugin.id || restarting}
                onToggle={(on) => void toggle(plugin, on)}
              />
            ))}
          </ul>
        )}
      </AdminSection>

      {pending.length > 0 ? (
        <AdminSection
          title={t("plugins.restartTitle")}
          description={t("plugins.restartBody", { count: pending.length })}
          actions={
            data?.restart_enabled ? (
              <Button size="sm" disabled={restarting} onClick={() => setConfirmRestart(true)}>
                {restarting ? t("common.working") : t("plugins.restart")}
              </Button>
            ) : null
          }
        >
          {data?.restart_enabled ? null : (
            <p className="text-xs text-muted-foreground">{t("plugins.restartByDeploy")}</p>
          )}
        </AdminSection>
      ) : null}

      <ConfirmDialog
        open={confirmRestart}
        onOpenChange={setConfirmRestart}
        title={t("plugins.confirmRestart")}
        description={t("plugins.confirmRestartBody")}
        confirmLabel={t("plugins.restart")}
        onConfirm={restart}
      />
    </div>
  );
}

function PluginRow({
  plugin,
  busy,
  onToggle,
}: {
  plugin: AdminPlugin;
  busy: boolean;
  onToggle: (on: boolean) => void;
}) {
  const t = useTranslations("sane.admin.plugins");
  const labelId = useId();
  const notice = pluginNotice(plugin);
  return (
    <li className="flex flex-wrap items-start gap-3 py-3">
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
          <span id={labelId}>{plugin.name}</span>
          <span className="text-xs font-normal text-muted-foreground">{plugin.version}</span>
          {plugin.switchable ? null : (
            <Badge variant="outline">{plugin.state === "skipped" ? t("offByDeploy") : t("builtIn")}</Badge>
          )}
          {plugin.state === "failed" || plugin.state === "incompatible" ? (
            <Badge variant="destructive">{t(`states.${plugin.state}`)}</Badge>
          ) : null}
        </p>
        {plugin.description ? (
          <p className="mt-0.5 text-xs text-muted-foreground">{plugin.description}</p>
        ) : null}
        {notice ? <p className="mt-1 text-xs text-foreground">{t(`notices.${notice}`)}</p> : null}
      </div>
      {plugin.switchable ? (
        <Switch
          aria-labelledby={labelId}
          checked={plugin.on}
          disabled={busy}
          onCheckedChange={(checked) => onToggle(checked)}
        />
      ) : null}
    </li>
  );
}
