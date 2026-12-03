// SPDX-License-Identifier: Apache-2.0
"use client";

import Link from "next/link";

import { AdminLinkList } from "@/components/admin/Admin_Links";
import { adminLinks } from "@/lib/admin/access";
import { useAdminAccess } from "@/lib/admin/use-admin-access";

/** The admin area's front page: the admin pages this person may open. */
export default function AdminHomePage() {
  const { access, error, loading } = useAdminAccess();
  const links = adminLinks(access);

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Admin</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Users, members, the audit log and service keys. You see the pages you may use.
        </p>
      </div>
      {loading && !access ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : error && !access ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : links.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          There’s nothing to administer here for you.{" "}
          <Link href="/settings" className="text-primary underline underline-offset-2">
            Go to settings
          </Link>
        </p>
      ) : (
        <AdminLinkList links={links} />
      )}
    </div>
  );
}

