"use client";

import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { Button } from "@tortu-ai/sane-ui/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@tortu-ai/sane-ui/ui/dialog";
import { Input } from "@tortu-ai/sane-ui/ui/input";
import { Label } from "@tortu-ai/sane-ui/ui/label";
import { deleteMyData, exportFileName, exportMyData } from "@/lib/api/auth";
import { ApiError } from "@/lib/api/client";
import { useAuthStore } from "@/lib/stores/auth";

/** Saves `data` as a JSON file through a temporary download link. */
function saveJson(data: unknown, fileName: string): void {
  const blob = new Blob([JSON.stringify(data, null, 2)], {
    type: "application/json",
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.detail : fallback;
}

/**
 * "Your data" on the account page: download everything Sane and this app
 * keep about you, or delete it along with the account. Deleting asks for the
 * account's email again, in a dialog, before anything changes.
 */
export function YourDataSection({ email }: { email: string }) {
  const t = useTranslations("sane.account.yourData");
  const router = useRouter();
  const expireSession = useAuthStore((s) => s.expireSession);

  const [exporting, setExporting] = useState(false);
  const [exportStatus, setExportStatus] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  const [dialogOpen, setDialogOpen] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const confirmed =
    email !== "" && confirm.trim().toLowerCase() === email.toLowerCase();

  async function handleExport() {
    setExporting(true);
    setExportStatus(null);
    setExportError(null);
    try {
      const data = await exportMyData();
      saveJson(data, exportFileName(data.exported_at));
      setExportStatus(t("export.done"));
    } catch (err) {
      setExportError(errorText(err, t("export.failed")));
    } finally {
      setExporting(false);
    }
  }

  function handleOpenChange(open: boolean) {
    if (deleting) return;
    setDialogOpen(open);
    if (!open) {
      setConfirm("");
      setDeleteError(null);
    }
  }

  async function handleDelete(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!confirmed) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await deleteMyData(confirm.trim());
      await expireSession();
      router.replace("/login");
    } catch (err) {
      setDeleteError(errorText(err, t("delete.failed")));
      setDeleting(false);
    }
  }

  return (
    <section
      aria-labelledby="your-data-heading"
      className="rounded-xl bg-card p-6 ring-1 ring-foreground/10"
    >
      <h2 id="your-data-heading" className="text-base font-semibold">
        {t("title")}
      </h2>
      <p className="mb-4 text-xs text-muted-foreground">
        {t("subtitle")}
      </p>

      <div className="space-y-6">
        <div>
          <Button
            type="button"
            variant="outline"
            onClick={() => void handleExport()}
            disabled={exporting}
          >
            {exporting ? t("export.preparing") : t("export.button")}
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">
            {t("export.help")}
          </p>
          <p aria-live="polite" className="mt-1 text-xs text-muted-foreground">
            {exportStatus}
          </p>
          {exportError && (
            <p role="alert" className="mt-1 text-xs text-destructive">
              {exportError}
            </p>
          )}
        </div>

        <div>
          <Button
            type="button"
            variant="destructive"
            onClick={() => setDialogOpen(true)}
          >
            {t("delete.button")}
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">
            {t("delete.help")}
          </p>
        </div>
      </div>

      <Dialog open={dialogOpen} onOpenChange={handleOpenChange}>
        <DialogContent>
          <form method="post" onSubmit={(e) => void handleDelete(e)} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>{t("delete.dialogTitle")}</DialogTitle>
              <DialogDescription>{t("delete.dialogBody")}</DialogDescription>
            </DialogHeader>
            <div className="space-y-2">
              <Label htmlFor="delete-confirm">
                {t("delete.confirmLabel", { email })}
              </Label>
              <Input
                id="delete-confirm"
                type="email"
                autoComplete="off"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                aria-invalid={deleteError ? true : undefined}
                aria-describedby={deleteError ? "delete-error" : undefined}
                autoFocus
              />
              {deleteError && (
                <p
                  id="delete-error"
                  role="alert"
                  className="text-xs text-destructive"
                >
                  {deleteError}
                </p>
              )}
            </div>
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                onClick={() => handleOpenChange(false)}
                disabled={deleting}
              >
                {t("delete.cancel")}
              </Button>
              <Button
                type="submit"
                variant="destructive"
                disabled={!confirmed || deleting}
              >
                {deleting ? t("delete.deleting") : t("delete.button")}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </section>
  );
}
