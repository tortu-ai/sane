// SPDX-License-Identifier: Apache-2.0
/**
 * Demo-site wording, kept in one place.
 *
 * Plain English for now: this branch has no translations system. When one
 * lands, these strings move to its keys.
 */

import type { DemoInfo } from "@/lib/api/auth";

export const DEMO_SIGN_IN_LABEL = "Try the demo";
export const DEMO_SIGN_IN_PENDING = "Opening the demo…";
export const DEMO_SIGN_IN_NOTE = "Signs you in as a demo user. Anything you change is reset.";

function every(minutes: number): string {
  if (minutes >= 60 && minutes % 60 === 0) {
    const hours = minutes / 60;
    return hours === 1 ? "every hour" : `every ${hours} hours`;
  }
  return minutes === 1 ? "every minute" : `every ${minutes} minutes`;
}

/** The banner line, e.g. "Demo: data resets every 6 hours". */
export function demoBannerText(info: DemoInfo): string {
  return `Demo: data resets ${every(info.reset_every_minutes)}`;
}
