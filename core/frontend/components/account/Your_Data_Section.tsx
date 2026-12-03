"use client";

import { type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
      setExportStatus("Your data was downloaded.");
    } catch (err) {
      setExportError(errorText(err, "Couldn't export your data. Try again."));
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
      setDeleteError(errorText(err, "Couldn't delete your data. Try again."));
      setDeleting(false);
    }
  }

  return (
    <section
      aria-labelledby="your-data-heading"
      className="rounded-xl bg-card p-6 ring-1 ring-foreground/10"
    >
      <h2 id="your-data-heading" className="text-base font-semibold">
        Your data
      </h2>
      <p className="mb-4 text-xs text-muted-foreground">
        Download what Sane and this app keep about you, or delete it.
      </p>

      <div className="space-y-6">
        <div>
          <Button
            type="button"
            variant="outline"
            onClick={() => void handleExport()}
            disabled={exporting}
          >
            {exporting ? "Preparing…" : "Export my data"}
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">
            A JSON file. Passwords, sign-in tokens and stored credentials are
            never in it.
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
            Delete my data
          </Button>
          <p className="mt-2 text-xs text-muted-foreground">
            Deletes your account and your data, and signs you out everywhere.
          </p>
        </div>
      </div>

      <Dialog open={dialogOpen} onOpenChange={handleOpenChange}>
        <DialogContent>
          <form onSubmit={(e) => void handleDelete(e)} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>Delete your data?</DialogTitle>
              <DialogDescription>
                Your account is deleted, your data in Sane and this app is
                removed, and you are signed out everywhere. You can&apos;t
                undo this. Export your data first if you want a copy.
              </DialogDescription>
            </DialogHeader>
            <div className="space-y-2">
              <Label htmlFor="delete-confirm">
                Type your email ({email}) to confirm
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
                Cancel
              </Button>
              <Button
                type="submit"
                variant="destructive"
                disabled={!confirmed || deleting}
              >
                {deleting ? "Deleting…" : "Delete my data"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </section>
  );
}
