// SPDX-License-Identifier: Apache-2.0
"use client";

/**
 * Dates shown the local way: in the screen's locale and the viewer's own
 * time zone. Use in client components that render after data arrives.
 */

import { useFormatter } from "next-intl";
import { useCallback } from "react";

export function browserTimeZone(): string | undefined {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone;
  } catch {
    return undefined;
  }
}

/** `(value) => "3 Dec 2026, 14:05"` in the screen's locale and the viewer's zone. */
export function useDateTime(): (value: string | number | Date) => string {
  const format = useFormatter();
  return useCallback(
    (value) =>
      format.dateTime(new Date(value), {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: browserTimeZone(),
      }),
    [format],
  );
}
