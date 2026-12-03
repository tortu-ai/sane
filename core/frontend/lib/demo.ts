// SPDX-License-Identifier: Apache-2.0
/**
 * Demo-site wording. The strings live in the message files under
 * `sane.demo`; this file only picks which one fits.
 */

import type { DemoInfo } from "@/lib/api/auth";

/** A translator scoped to `sane.demo` (from `useTranslations("sane.demo")`). */
export type DemoT = (key: string, values?: Record<string, string | number>) => string;

/** The banner line, e.g. "Demo: data resets every 6 hours". */
export function demoBannerText(t: DemoT, info: DemoInfo): string {
  const minutes = info.reset_every_minutes;
  if (minutes >= 60 && minutes % 60 === 0) {
    return t("banner.hours", { hours: minutes / 60 });
  }
  return t("banner.minutes", { minutes });
}
