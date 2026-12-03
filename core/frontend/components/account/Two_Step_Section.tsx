// SPDX-License-Identifier: Apache-2.0
"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";

import { TwoStepCodeField } from "@/components/auth/Two_Step_Code_Field";
import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  confirmTwoStep,
  disableTwoStep,
  getTwoStepStatus,
  regenerateRecoveryCodes,
  startTwoStepEnrollment,
  type TwoStepEnrollment,
  type TwoStepStatus,
} from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";

/** The section's anchor: admins without two-step are sent here. */
export const TWO_STEP_SECTION_ID = "two-step";

type View =
  | { kind: "idle" }
  | { kind: "enrolling"; enrollment: TwoStepEnrollment }
  | { kind: "codes"; codes: string[] }
  | { kind: "regenerate" }
  | { kind: "disable" };

function errorText(err: unknown, fallback: string): string {
  if (err instanceof ApiError && err.status === 429) {
    return "Too many tries. Wait a minute, then try again.";
  }
  if (err instanceof ApiError && err.code === "two_step_code_invalid") {
    return fallback;
  }
  return err instanceof ApiError ? err.detail : "Something went wrong. Please try again.";
}

/**
 * Account, Two-step sign-in: turn it on with an authenticator app, see the
 * recovery codes once, make new ones, or turn it off.
 *
 * The secret is shown as text plus an otpauth:// link (which opens the app
 * on a phone). There is no QR code: drawing one needs a library this base
 * doesn't carry. Plain English strings: there are no translations yet.
 */
export function TwoStepSection() {
  const searchParams = useSearchParams();
  const sentHere = searchParams.get("two_step") === "required";
  const headingRef = useRef<HTMLHeadingElement>(null);
  const [status, setStatus] = useState<TwoStepStatus | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [view, setView] = useState<View>({ kind: "idle" });
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setStatus(await getTwoStepStatus());
      setLoadError(null);
    } catch (err) {
      setLoadError(errorText(err, "Couldn't load two-step sign-in."));
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  // Admins sent here (by link or by a refused admin route) land on this
  // section, with focus on its heading so screen readers start here.
  useEffect(() => {
    const focus = () => {
      if (window.location.hash !== `#${TWO_STEP_SECTION_ID}`) return;
      headingRef.current?.scrollIntoView({ block: "start" });
      headingRef.current?.focus();
    };
    focus();
    window.addEventListener("hashchange", focus);
    return () => window.removeEventListener("hashchange", focus);
  }, [status]);

  const start = async () => {
    setBusy(true);
    setActionError(null);
    try {
      setView({ kind: "enrolling", enrollment: await startTwoStepEnrollment() });
    } catch (err) {
      setActionError(errorText(err, "Couldn't start two-step sign-in."));
    } finally {
      setBusy(false);
    }
  };

  const enabled = status?.enabled ?? false;
  const mustTurnOn = !enabled && (sentHere || (status?.required ?? false));

  return (
    <section
      id={TWO_STEP_SECTION_ID}
      aria-labelledby="two-step-heading"
      className="scroll-mt-6 rounded-xl bg-card p-6 ring-1 ring-foreground/10"
    >
      <h2
        id="two-step-heading"
        ref={headingRef}
        tabIndex={-1}
        className="text-base font-semibold outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
      >
        Two-step sign-in
      </h2>
      <p className="mb-4 text-xs text-muted-foreground">
        After your password or sign-in link, enter a code from an authenticator app.
      </p>

      {mustTurnOn ? (
        <p
          role="alert"
          className="mb-4 rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900"
        >
          Admins must turn on two-step sign-in before they can use admin pages. Your
          other pages still work.
        </p>
      ) : null}

      {loadError ? (
        <p role="alert" className="text-sm text-destructive">
          {loadError}
        </p>
      ) : null}

      <div aria-live="polite" className="space-y-4">
        {status === null && !loadError ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : null}

        {status && view.kind === "codes" ? (
          <RecoveryCodesView
            codes={view.codes}
            onDone={() => {
              setView({ kind: "idle" });
              void refresh();
            }}
          />
        ) : null}

        {status && !enabled && view.kind === "idle" ? (
          <div className="space-y-3">
            <p className="text-sm">Two-step sign-in is off.</p>
            <Button type="button" onClick={start} disabled={busy}>
              {busy ? "Starting…" : "Turn on two-step sign-in"}
            </Button>
          </div>
        ) : null}

        {status && view.kind === "enrolling" ? (
          <EnrollView
            enrollment={view.enrollment}
            onConfirmed={(codes) => {
              setView({ kind: "codes", codes });
              void refresh();
            }}
            onCancel={() => setView({ kind: "idle" })}
          />
        ) : null}

        {status && enabled && view.kind === "idle" ? (
          <div className="space-y-3">
            <p className="text-sm">
              Two-step sign-in is on. You have {status.recovery_codes_left} unused
              recovery {status.recovery_codes_left === 1 ? "code" : "codes"}.
            </p>
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setView({ kind: "regenerate" })}
              >
                Make new recovery codes
              </Button>
              <Button
                type="button"
                variant="destructive"
                onClick={() => setView({ kind: "disable" })}
              >
                Turn off two-step sign-in
              </Button>
            </div>
          </div>
        ) : null}

        {status && view.kind === "regenerate" ? (
          <CodeForm
            id="regenerate-code"
            intro="New codes replace all the old ones. Enter a code from your authenticator app to make them."
            submitLabel="Make new codes"
            onCancel={() => setView({ kind: "idle" })}
            onSubmit={async ({ code }) => {
              const resp = await regenerateRecoveryCodes(code ?? "");
              setView({ kind: "codes", codes: resp.recovery_codes });
              void refresh();
            }}
          />
        ) : null}

        {status && view.kind === "disable" ? (
          <CodeForm
            id="disable-code"
            intro="Enter a code from your authenticator app, or a recovery code, to turn two-step sign-in off. Your recovery codes stop working."
            submitLabel="Turn off"
            allowRecovery
            destructive
            onCancel={() => setView({ kind: "idle" })}
            onSubmit={async (input) => {
              await disableTwoStep(
                input.recovery_code
                  ? { recovery_code: input.recovery_code }
                  : { code: input.code ?? "" },
              );
              setView({ kind: "idle" });
              await refresh();
            }}
          />
        ) : null}

        {actionError ? (
          <p role="alert" className="text-sm text-destructive">
            {actionError}
          </p>
        ) : null}
      </div>
    </section>
  );
}

function EnrollView({
  enrollment,
  onConfirmed,
  onCancel,
}: {
  enrollment: TwoStepEnrollment;
  onConfirmed: (codes: string[]) => void;
  onCancel: () => void;
}) {
  return (
    <div className="space-y-4">
      <ol className="list-decimal space-y-3 pl-5 text-sm">
        <li>
          Open your authenticator app and add an account. On this phone you can{" "}
          <a
            href={enrollment.otpauth_uri}
            className="underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
          >
            open it in your authenticator app
          </a>
          . Otherwise type this setup key:
          <code
            aria-label="Setup key"
            className="mt-2 block break-all rounded-md bg-surface-2 p-2 font-mono text-sm tracking-wider select-all"
          >
            {enrollment.secret.replace(/(.{4})/g, "$1 ").trim()}
          </code>
          <span className="mt-1 block text-xs text-muted-foreground">
            No QR code here: this page shows the key as text instead.
          </span>
        </li>
        <li>Enter the six-digit code the app shows.</li>
      </ol>
      <CodeForm
        id="confirm-code"
        submitLabel="Turn on"
        onCancel={onCancel}
        onSubmit={async ({ code }) => {
          const resp = await confirmTwoStep(code ?? "");
          onConfirmed(resp.recovery_codes);
        }}
      />
    </div>
  );
}

function RecoveryCodesView({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  return (
    <div className="space-y-3">
      <p role="status" className="text-sm font-medium">
        Save these recovery codes now. They are shown only once.
      </p>
      <p className="text-xs text-muted-foreground">
        If you lose your phone, each code signs you in once. Keep them somewhere safe,
        like a password manager.
      </p>
      <ul
        aria-label="Recovery codes"
        className="grid grid-cols-1 gap-1 rounded-md bg-surface-2 p-3 font-mono text-sm sm:grid-cols-2"
      >
        {codes.map((c) => (
          <li key={c} className="select-all">
            {c}
          </li>
        ))}
      </ul>
      <Button type="button" onClick={onDone}>
        I saved them
      </Button>
    </div>
  );
}

function CodeForm({
  id,
  intro,
  submitLabel,
  allowRecovery = false,
  destructive = false,
  onSubmit,
  onCancel,
}: {
  id: string;
  intro?: string;
  submitLabel: string;
  allowRecovery?: boolean;
  destructive?: boolean;
  onSubmit: (input: { code?: string; recovery_code?: string }) => Promise<void>;
  onCancel: () => void;
}) {
  const [recovery, setRecovery] = useState(false);
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    const entered = value.trim();
    if (!recovery && entered.length !== 6) {
      setError("Enter the six digits from your authenticator app.");
      return;
    }
    if (recovery && !entered) {
      setError("Enter one of your recovery codes.");
      return;
    }
    setBusy(true);
    try {
      await onSubmit(recovery ? { recovery_code: entered } : { code: entered });
    } catch (err) {
      setBusy(false);
      setValue("");
      setError(
        errorText(
          err,
          recovery
            ? "That recovery code didn't work."
            : "That code didn't work. Wait for the next one in your app and try again.",
        ),
      );
    }
  };

  return (
    <form onSubmit={submit} className="space-y-3" noValidate>
      {intro ? <p className="text-sm">{intro}</p> : null}
      <TwoStepCodeField
        key={recovery ? "recovery" : "code"}
        id={recovery ? `${id}-recovery` : id}
        recovery={recovery}
        value={value}
        onChange={setValue}
        error={error}
        autoFocus
      />
      {allowRecovery ? (
        <button
          type="button"
          onClick={() => {
            setRecovery((r) => !r);
            setValue("");
            setError(null);
          }}
          className="text-sm text-muted-foreground underline underline-offset-4 hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
        >
          {recovery ? "Use a code from your authenticator app" : "Use a recovery code"}
        </button>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          variant={destructive ? "destructive" : "default"}
          disabled={busy}
        >
          {busy ? "Checking…" : submitLabel}
        </Button>
        <Button type="button" variant="ghost" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
