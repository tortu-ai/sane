// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { getAdminAccess, type AdminAccess } from "@/lib/api/admin";
import { ApiError } from "@/lib/api/client";

/** Fired on `window` when the sidebar's group switcher changes the active group. */
export const GROUP_CHANGED_EVENT = "sane:active-group-changed";

export interface AdminAccessState {
  access: AdminAccess | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
}

/**
 * The caller's admin access, refetched when the active group changes so
 * group-scoped pages follow the switcher.
 */
export function useAdminAccess(): AdminAccessState {
  const t = useTranslations("sane.admin");
  const [access, setAccess] = useState<AdminAccess | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);

  const reload = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    window.addEventListener(GROUP_CHANGED_EVENT, reload);
    return () => window.removeEventListener(GROUP_CHANGED_EVENT, reload);
  }, [reload]);

  useEffect(() => {
    let cancelled = false;
    getAdminAccess()
      .then((next) => {
        if (cancelled) return;
        setAccess(next);
        setError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.detail : t("loadAccessFailed"));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [version, t]);

  return { access, error, loading, reload };
}
