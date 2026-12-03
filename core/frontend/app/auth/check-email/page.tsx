// SPDX-License-Identifier: Apache-2.0
import Link from "next/link";
import { useTranslations } from "next-intl";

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
// Mirrors MAGIC_LINK_EXPIRE_MINUTES' default on the backend.
const LINK_MINUTES = 15;

export default function CheckEmailPage() {
  const t = useTranslations("sane.checkEmail");
  return (
    <main className="flex min-h-screen items-center justify-center p-6 bg-surface-0">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle role="heading" aria-level={1} className="text-2xl">{t("title")}</CardTitle>
          <CardDescription>{t("description")}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 text-sm text-muted-foreground">
          <p>{t("body", { minutes: LINK_MINUTES })}</p>
          <p>
            <Link
              href="/login"
              className="underline underline-offset-4 hover:text-foreground"
            >
              {t("back")}
            </Link>
          </p>
        </CardContent>
      </Card>
    </main>
  );
}
