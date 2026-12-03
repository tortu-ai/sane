// SPDX-License-Identifier: Apache-2.0
"use client";

import Link from "next/link";
import { useTranslations } from "next-intl";

import { AdminLinkList } from "@/components/admin/Admin_Links";
import { adminLinks } from "@/lib/admin/access";
import { useAdminAccess } from "@/lib/admin/use-admin-access";

/** The admin area's front page: the admin pages this person may open. */
export default function AdminHomePage() {
  const t = useTranslations("sane");
  const { access, error, loading } = useAdminAccess();
  const links = adminLinks(access);

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{t("admin.home.title")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{t("admin.home.description")}</p>
      </div>
      {loading && !access ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : error && !access ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : links.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          {t("admin.home.nothing")}{" "}
          <Link href="/settings" className="text-primary underline underline-offset-2">
            {t("admin.goToSettings")}
          </Link>
        </p>
      ) : (
        <AdminLinkList links={links} />
      )}
    </div>
  );
}

