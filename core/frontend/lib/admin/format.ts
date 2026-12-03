// SPDX-License-Identifier: Apache-2.0
/** Small formatting and date helpers for the admin pages. */

/**
 * A server time for a table cell, in `locale` (the screen's; the browser's
 * when left out) and the viewer's own time zone; "" for none.
 */
export function formatDateTime(iso: string | null | undefined, locale?: string): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString(locale, { dateStyle: "medium", timeStyle: "short" });
}

/** A date input's `YYYY-MM-DD` as the ISO time its day starts, in the viewer's zone. */
export function dayStart(day: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return undefined;
  const date = new Date(`${day}T00:00:00`);
  return Number.isNaN(date.getTime()) ? undefined : date.toISOString();
}

/** The ISO time the day after `day` starts: an exclusive "to" bound. */
export function dayAfter(day: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return undefined;
  const date = new Date(`${day}T00:00:00`);
  if (Number.isNaN(date.getTime())) return undefined;
  date.setDate(date.getDate() + 1);
  return date.toISOString();
}

/** Audit details as one short line: `role: member, fields: display_name`. */
export function formatDetails(details: Record<string, unknown> | null): string {
  if (!details) return "";
  return Object.entries(details)
    .map(([key, value]) => {
      const text = Array.isArray(value)
        ? value.join(", ")
        : value !== null && typeof value === "object"
          ? JSON.stringify(value)
          : String(value);
      return `${key}: ${text}`;
    })
    .join("; ");
}

/** A local `datetime-local`/date input value as an ISO time, or null when empty. */
export function expiryFromDay(day: string): string | null {
  if (!day) return null;
  return dayAfter(day) ?? null;
}
