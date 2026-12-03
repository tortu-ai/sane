// SPDX-License-Identifier: Apache-2.0
"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { getProviders, type DemoInfo } from "@/lib/api/auth";
import { demoBannerText } from "@/lib/demo";

/** The banner itself: nothing unless this is a demo site. */
export function DemoBannerView({ info }: { info: DemoInfo | null }) {
  const t = useTranslations("sane.demo");
  if (!info) return null;
  return (
    <div
      role="status"
      className="w-full border-b border-amber-300 bg-amber-50 px-4 py-1.5 text-center text-sm text-amber-900"
    >
      {demoBannerText(t, info)}
    </div>
  );
}

/**
 * Shown on every page of a demo site (backend DEMO on). Reads the demo facts
 * from `/auth/providers`, which needs no session; renders nothing anywhere
 * else, or when the backend can't be reached.
 */
export function DemoBanner() {
  const [info, setInfo] = useState<DemoInfo | null>(null);

  useEffect(() => {
    let cancelled = false;
    getProviders()
      .then((resp) => {
        if (!cancelled) setInfo(resp.demo ?? null);
      })
      .catch(() => {
        // No banner when the backend is unreachable.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  return <DemoBannerView info={info} />;
}
