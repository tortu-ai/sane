// SPDX-License-Identifier: Apache-2.0
import Link from "next/link";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@tortu-ai/sane-ui/ui/card";

/**
 * Landing page after a magic-link request.
 *
 * The copy is intentionally identical for "address known" vs "address
 * unknown" outcomes — the backend returns a byte-identical 202 in either
 * case, and the UI must not contradict it (FR-009).
 */
export default function CheckEmailPage() {
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle role="heading" aria-level={1} className="text-2xl">Check your email</CardTitle>
          <CardDescription>
            If that address can sign in, a link is on its way.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm text-muted-foreground">
          <p>
            The sign-in link expires in 15 minutes and can only be used once.
            If you do not see the email, check your spam folder, then try
            again.
          </p>
          <p>
            <Link
              href="/login"
              className="underline underline-offset-4 hover:text-foreground"
            >
              Back to sign in
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
