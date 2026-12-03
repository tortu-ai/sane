// SPDX-License-Identifier: Apache-2.0
"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { PrinterIcon } from "lucide-react";
import { useTranslations } from "next-intl";

import { Button } from "@tortu-ai/sane-ui/ui/button";

import { adminLinks, canOpen, type AdminPageId } from "@/lib/admin/access";
import { useAdminAccess } from "@/lib/admin/use-admin-access";
import type { AdminAccess } from "@/lib/api/admin";

export interface AdminPageProps {
  page: AdminPageId;
  title: string;
  description: string;
  /** Adds a Print button; the page's tables print without the shell. */
  printable?: boolean;
  children: (access: AdminAccess) => ReactNode;
}

/**
 * The frame every admin page shares: the heading, the admin pages menu (only
 * the pages this person may open), a Print button, and the "not allowed"
 * state. The page's content renders only once access is known and allowed;
 * the backend refuses the calls anyway.
 */
export function AdminPage({ page, title, description, printable = false, children }: AdminPageProps) {
  const t = useTranslations("sane");
  const { access, error, loading } = useAdminAccess();
  const links = adminLinks(access);
  const allowed = canOpen(access, page);

  return (
    <div className="admin-print mx-auto max-w-5xl space-y-5">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">{description}</p>
        </div>
        {printable && allowed ? (
          <Button variant="outline" size="sm" onClick={() => window.print()} className="print:hidden">
            <PrinterIcon aria-hidden="true" />
            {t("admin.frame.print")}
          </Button>
        ) : null}
      </div>

      {links.length > 0 ? (
        <nav aria-label={t("admin.frame.nav")} className="print:hidden">
          <ul className="flex flex-wrap gap-1">
            {links.map((link) => (
              <li key={link.id}>
                <Link
                  href={link.href}
                  aria-current={link.id === page ? "page" : undefined}
                  className={`inline-block rounded-md px-2.5 py-1.5 text-xs transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring ${
                    link.id === page
                      ? "bg-surface-1 font-medium text-foreground ring-1 ring-foreground/10"
                      : "text-muted-foreground hover:bg-surface-1 hover:text-foreground"
                  }`}
                >
                  {t(`admin.pages.${link.id}.label`)}
                </Link>
              </li>
            ))}
            <li>
              <Link
                href="/settings"
                className="inline-block rounded-md px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-surface-1 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
              >
                {t("admin.frame.backToSettings")}
              </Link>
            </li>
          </ul>
        </nav>
      ) : null}

      {loading && !access ? (
        <p className="text-sm text-muted-foreground">{t("common.loading")}</p>
      ) : error && !access ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : access && allowed ? (
        children(access)
      ) : (
        <section className="rounded-xl bg-card p-5 ring-1 ring-foreground/10">
          <h2 className="text-base font-semibold">{t("admin.frame.notAvailable")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {page === "members" && access && !access.active_group
              ? t("admin.frame.chooseGroup")
              : t("admin.frame.noAccess")}{" "}
            <Link href="/settings" className="text-primary underline underline-offset-2">
              {t("admin.goToSettings")}
            </Link>
          </p>
        </section>
      )}
    </div>
  );
}

/** A titled card for one part of an admin page. */
export function AdminSection({
  title,
  description,
  actions,
  className = "",
  children,
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={`rounded-xl bg-card p-5 ring-1 ring-foreground/10 print:p-0 print:ring-0 ${className}`}>
      <div className="mb-3 flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-base font-semibold">{title}</h2>
          {description ? <p className="mt-0.5 text-xs text-muted-foreground">{description}</p> : null}
        </div>
        {actions ? <div className="print:hidden">{actions}</div> : null}
      </div>
      {children}
    </section>
  );
}

/** A status line read out when it changes; errors use role="alert". */
export function StatusMessage({ error, message }: { error?: string | null; message?: string | null }) {
  if (error) {
    return (
      <p role="alert" className="text-xs text-destructive print:hidden">
        {error}
      </p>
    );
  }
  return (
    <p role="status" className="min-h-4 text-xs text-muted-foreground print:hidden">
      {message ?? ""}
    </p>
  );
}
