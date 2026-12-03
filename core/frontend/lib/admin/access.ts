// SPDX-License-Identifier: Apache-2.0
/**
 * Which admin pages a person may open, from `GET /api/v1/admin/access`.
 *
 * Only for showing and hiding links and pages: the backend checks every call
 * again, so a hidden link is a convenience, not the lock.
 */
import type { AdminAccess } from "@/lib/api/admin";

export type AdminPageId = "users" | "members" | "audit" | "keys";

export interface AdminLink {
  id: AdminPageId;
  href: string;
  label: string;
  description: string;
}

/** The active group's permission check (a super admin holds them all). */
export function can(access: AdminAccess | null, permission: string): boolean {
  if (!access) return false;
  return access.group_permissions.includes(permission);
}

export function canOpen(access: AdminAccess | null, page: AdminPageId): boolean {
  if (!access) return false;
  switch (page) {
    case "users":
      return access.is_sane_admin;
    case "members":
      return (
        access.active_group !== null &&
        (can(access, "members.manage") || can(access, "members.invite"))
      );
    case "audit":
      return access.is_sane_admin || can(access, "audit.view");
    case "keys":
      return access.is_sane_admin || can(access, "service_keys.manage");
  }
}

const ALL_LINKS: AdminLink[] = [
  {
    id: "users",
    href: "/admin/users",
    label: "Users",
    description: "Everyone with an account here. Sane admins only.",
  },
  {
    id: "members",
    href: "/admin/members",
    label: "Members",
    description: "The active group's members, invites and requests to join.",
  },
  {
    id: "audit",
    href: "/admin/audit",
    label: "Audit log",
    description: "Who changed what, and when.",
  },
  {
    id: "keys",
    href: "/admin/keys",
    label: "Service keys",
    description: "API keys for apps, devices and Helm.",
  },
];

/** The admin pages this person may open, in menu order. */
export function adminLinks(access: AdminAccess | null): AdminLink[] {
  return ALL_LINKS.filter((link) => canOpen(access, link.id));
}

/** The active group's name: its display name, else its handle. */
export function activeGroupLabel(access: AdminAccess | null): string | null {
  const group = access?.active_group;
  if (!group) return null;
  return group.display_name?.trim() || group.slug;
}
