import { useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { registerDeleteConfirm, canDelete } from "@/lib/confirmDelete";
import { toast } from "sonner";
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog";
import { Trash2, ShieldAlert } from "lucide-react";

/** Single confirmation dialog for every delete in the CRM. Non-admins are refused here too (server enforces anyway). */
export function DeleteConfirmHost() {
  const { user } = useAuth();
  const [req, setReq] = useState(null);
  useEffect(() => registerDeleteConfirm(({ module, message }) => new Promise((resolve) => {
    if (!canDelete(user)) { toast.error("Delete permission is restricted to Admin and Super Admin."); return resolve(false); }
    setReq({ module, message, resolve });
  })), [user]);
  const close = (ok) => { req?.resolve(ok); setReq(null); };
  return (
    <AlertDialog open={!!req} onOpenChange={(o) => !o && close(false)}>
      <AlertDialogContent data-testid="delete-confirm-dialog">
        <AlertDialogHeader>
          <div className="text-[10px] uppercase tracking-[0.24em] text-red-600 inline-flex items-center gap-1"><ShieldAlert size={11} />{req?.module} · delete</div>
          <AlertDialogTitle className="font-display text-2xl">Confirm deletion</AlertDialogTitle>
          <AlertDialogDescription data-testid="delete-confirm-message">{req?.message?.replace(/\?$/, "")}. This action is recorded in the audit log with your name, date and time.</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel onClick={() => close(false)} data-testid="delete-confirm-cancel">Cancel</AlertDialogCancel>
          <AlertDialogAction className="bg-red-600 hover:bg-red-700" onClick={() => close(true)} data-testid="delete-confirm-ok"><Trash2 size={14} className="mr-1" />Delete</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}
