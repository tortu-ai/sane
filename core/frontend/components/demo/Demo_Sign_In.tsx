// SPDX-License-Identifier: Apache-2.0
"use client";

import { Button } from "@/components/ui/button";
import { DEMO_SIGN_IN_LABEL, DEMO_SIGN_IN_NOTE, DEMO_SIGN_IN_PENDING } from "@/lib/demo";

export interface DemoSignInViewProps {
  /** True only on a demo site (`/auth/providers` carried `demo`). */
  available: boolean;
  pending: boolean;
  error: string | null;
  onTry: () => void;
}

/** The one-click "try the demo" button: nothing unless this is a demo site. */
export function DemoSignInView({ available, pending, error, onTry }: DemoSignInViewProps) {
  if (!available) return null;
  return (
    <div className="space-y-2">
      <Button type="button" className="w-full" onClick={onTry} disabled={pending}>
        {pending ? DEMO_SIGN_IN_PENDING : DEMO_SIGN_IN_LABEL}
      </Button>
      <p className="text-xs text-muted-foreground text-center">{DEMO_SIGN_IN_NOTE}</p>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
