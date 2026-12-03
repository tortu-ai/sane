// SPDX-License-Identifier: Apache-2.0
/**
 * Groups API — mirrors sane_core/tenancy/router.py (`/api/v1/groups`).
 *
 * Only what the shell's group switcher needs: the caller's groups and the
 * session's active group, and switching it.
 */

import { api } from "./client";

export interface GroupSummary {
  id: string;
  slug: string;
  display_name: string | null;
  /** The caller's role there; null for a Sane admin who isn't a member. */
  role: string | null;
}

export interface MyGroups {
  active_group_id: string | null;
  groups: GroupSummary[];
}

/** The groups the caller is an approved member of, and the active one. */
export function listMyGroups(): Promise<MyGroups> {
  return api<MyGroups>("/api/v1/groups");
}

/** Make `groupId` this sign-in's active group (`null` clears it). */
export function setActiveGroup(groupId: string | null): Promise<MyGroups> {
  return api<MyGroups>("/api/v1/groups/active", {
    method: "PUT",
    body: { group_id: groupId },
  });
}

/** The name to show for a group: its display name, else its handle. */
export function groupLabel(group: GroupSummary): string {
  return group.display_name?.trim() || group.slug;
}
