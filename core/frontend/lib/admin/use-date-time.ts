// SPDX-License-Identifier: Apache-2.0
"use client";

import { useLocale } from "next-intl";
import { useCallback } from "react";

import { formatDateTime } from "@/lib/admin/format";

/**
 * `formatDateTime` in the screen's locale (not the browser's), so an admin
 * table's dates read the same way as its words. The viewer's time zone.
 */
export function useAdminDateTime(): (iso: string | null | undefined) => string {
  const locale = useLocale();
  return useCallback((iso) => formatDateTime(iso, locale), [locale]);
}
