// SPDX-License-Identifier: Apache-2.0
"use client";

import { Input } from "@tortu-ai/sane-ui/ui/input";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import { cleanTotpInput } from "@/lib/auth/two-step";

/**
 * One labelled box for a two-step code: the six digits from the
 * authenticator app, or (with `recovery`) one of the saved recovery codes.
 *
 * The digits box uses `inputMode="numeric"` and
 * `autoComplete="one-time-code"` so phones offer the number pad and the
 * code. The error under it is tied to the box with `aria-describedby` and
 * announced (`role="alert"`) when it appears.
 */
export function TwoStepCodeField({
  id,
  value,
  onChange,
  recovery = false,
  error,
  autoFocus = false,
  label,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  recovery?: boolean;
  error?: string | null;
  autoFocus?: boolean;
  label?: string;
}) {
  const errorId = `${id}-error`;
  const hintId = `${id}-hint`;
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>
        {label ?? (recovery ? "Recovery code" : "Code from your authenticator app")}
      </Label>
      <Input
        id={id}
        name={recovery ? "recovery_code" : "code"}
        type="text"
        value={value}
        autoFocus={autoFocus}
        spellCheck={false}
        autoCapitalize="off"
        {...(recovery
          ? { autoComplete: "off" }
          : {
              autoComplete: "one-time-code",
              inputMode: "numeric" as const,
              pattern: "[0-9]*",
              maxLength: 6,
            })}
        aria-invalid={error ? "true" : "false"}
        aria-describedby={error ? `${hintId} ${errorId}` : hintId}
        onChange={(e) =>
          onChange(recovery ? e.target.value : cleanTotpInput(e.target.value))
        }
        className="font-mono tracking-widest"
      />
      <p id={hintId} className="text-xs text-muted-foreground">
        {recovery
          ? "One of the codes you saved when you turned two-step on. Each works once."
          : "Six digits. The app shows a new one every 30 seconds."}
      </p>
      {error ? (
        <p id={errorId} role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
