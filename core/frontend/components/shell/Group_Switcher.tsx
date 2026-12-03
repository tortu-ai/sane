"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { useRouter } from "next/navigation";

import { GROUP_CHANGED_EVENT } from "@/lib/admin/use-admin-access";
import { ApiError } from "@/lib/api/client";
import {
  groupLabel,
  listMyGroups,
  setActiveGroup,
  type GroupSummary,
  type MyGroups,
} from "@/lib/api/groups";

/** The select's value for "no active group". */
export const NO_GROUP = "";

/** Maps the select's value to the API's `group_id` (empty means none). */
export function toGroupId(value: string): string | null {
  return value === NO_GROUP ? null : value;
}

export interface GroupSwitcherViewProps {
  groups: GroupSummary[];
  activeGroupId: string | null;
  /** True while a switch is being saved. */
  busy?: boolean;
  /** Why the last switch failed, if it did. */
  error?: string | null;
  onSelect: (groupId: string | null) => void;
}

/**
 * The switcher itself: a labelled native select, so it works with the
 * keyboard and screen readers without extra wiring. Renders nothing when the
 * user belongs to no group.
 */
export function GroupSwitcherView({
  groups,
  activeGroupId,
  busy = false,
  error = null,
  onSelect,
}: GroupSwitcherViewProps) {
  const selectId = useId();
  const errorId = useId();
  if (groups.length === 0) return null;

  return (
    <div className="border-b border-border px-3 py-2">
      <label
        htmlFor={selectId}
        className="mb-1 block text-xs font-medium text-muted-foreground"
      >
        Group
      </label>
      <select
        id={selectId}
        value={activeGroupId ?? NO_GROUP}
        onChange={(e) => onSelect(toGroupId(e.target.value))}
        disabled={busy}
        aria-busy={busy}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        className="w-full rounded-md border border-border bg-surface-1 px-2.5 py-1 text-xs font-medium text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:opacity-50"
      >
        <option value={NO_GROUP}>No group selected</option>
        {groups.map((g) => (
          <option key={g.id} value={g.id}>
            {groupLabel(g)}
          </option>
        ))}
      </select>
      {error ? (
        <p id={errorId} role="alert" className="mt-1 text-xs text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/**
 * Lists the signed-in user's groups (GET /api/v1/groups) and switches the
 * session's active group (PUT /api/v1/groups/active), then refreshes the
 * route and fires GROUP_CHANGED_EVENT so pages read the new group.
 */
export function GroupSwitcher() {
  const router = useRouter();
  const [data, setData] = useState<MyGroups | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listMyGroups()
      .then((mine) => {
        if (!cancelled) setData(mine);
      })
      .catch(() => {
        // No switcher is better than a broken one; pages still work.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const onSelect = useCallback(
    (groupId: string | null) => {
      setBusy(true);
      setError(null);
      setActiveGroup(groupId)
        .then((mine) => {
          setData(mine);
          router.refresh();
          // Client pages that read the active group (the admin pages) reload.
          window.dispatchEvent(new Event(GROUP_CHANGED_EVENT));
        })
        .catch((err) => {
          setError(err instanceof ApiError ? err.detail : "Couldn't switch groups.");
        })
        .finally(() => setBusy(false));
    },
    [router],
  );

  if (!data) return null;
  return (
    <GroupSwitcherView
      groups={data.groups}
      activeGroupId={data.active_group_id}
      busy={busy}
      error={error}
      onSelect={onSelect}
    />
  );
}
