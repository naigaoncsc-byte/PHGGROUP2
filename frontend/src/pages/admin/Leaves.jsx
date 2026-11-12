import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Plus, Check, X, Trash2, Calendar as CalendarIcon } from "lucide-react";
import { toast } from "sonner";
import DatePicker from "@/components/DatePicker";
import { ExportImportBar } from "@/components/ExportImportBar";

const HR_ROLES = ["super_admin", "admin", "senior_manager", "manager", "hr"];
const STATUS_STYLE = {
  pending: "bg-amber-100 text-amber-800 border-amber-200",
  approved: "bg-emerald-100 text-emerald-800 border-emerald-200",
  rejected: "bg-red-100 text-red-700 border-red-200",
};
const TYPE_STYLE = {
  sick: "bg-rose-50 text-rose-700",
  casual: "bg-brand-50 text-brand",
  personal: "bg-purple-50 text-purple-800",
  emergency: "bg-red-50 text-red-700",
  unpaid: "bg-slate-100 text-slate-700",
};

export default function AdminLeaves() {
  const { user } = useAuth();
  const isHR = HR_ROLES.includes(user?.role);
  const [items, setItems] = useState([]);
  const [status, setStatus] = useState("all");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ start_date: "", end_date: "", type: "casual", reason: "" });
  const [reviewDialog, setReviewDialog] = useState(null); // { id, kind: "approve"|"reject" }
  const [reviewNote, setReviewNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const { data } = await api.get("/leaves", { params: status !== "all" ? { status } : {} });
    setItems(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [status]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.start_date || !form.end_date || !form.reason.trim()) {
      toast.error("All fields required");
      return;
    }
    setBusy(true);
    try {
      await api.post("/leaves", form);
      toast.success("Leave request submitted — awaiting HR review");
      setOpen(false); setForm({ start_date: "", end_date: "", type: "casual", reason: "" });
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };

  const submitReview = async () => {
    if (reviewDialog.kind === "reject" && !reviewNote.trim()) {
      toast.error("Rejection reason required");
      return;
    }
    setBusy(true);
    try {
      await api.patch(`/leaves/${reviewDialog.id}/${reviewDialog.kind}`, { review_note: reviewNote });
      toast.success(reviewDialog.kind === "approve" ? "Approved — attendance marked absent for those days" : "Rejected");
      setReviewDialog(null); setReviewNote("");
      load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };

  const del = async (l) => {
    if (!(await confirmDelete("Leave Requests", "Delete this leave request?"))) return;
    await api.delete(`/leaves/${l.id}`);
    toast.success("Deleted"); load();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalendarIcon size={12} />HR</div>
          <h1 className="font-display text-4xl leading-tight">Leave Requests</h1>
          <p className="text-sm text-muted-foreground mt-1">{isHR ? "Review requests from your team. Approvals auto-mark absent days on the attendance sheet." : "Request time off. HR will review and mark attendance for you."}</p>
        </div>
        <Button onClick={() => setOpen(true)} className="bg-brand text-white hover:bg-brand-600" data-testid="new-leave-btn"><Plus size={14} className="mr-1" />Request leave</Button>
      </div>
      <ExportImportBar module="leaves" label="Leaves" />

      <Tabs value={status} onValueChange={setStatus}>
        <TabsList data-testid="leave-status-tabs">
          {["all", "pending", "approved", "rejected"].map(s => <TabsTrigger key={s} value={s} data-testid={`tab-${s}`}>{s[0].toUpperCase() + s.slice(1)}</TabsTrigger>)}
        </TabsList>
      </Tabs>

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[880px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              {isHR && <th className="text-left px-4 py-3">Requester</th>}
              <th className="text-left px-4 py-3">Type</th>
              <th className="text-left px-4 py-3">From</th>
              <th className="text-left px-4 py-3">To</th>
              <th className="text-left px-4 py-3">Reason</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Reviewer</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={isHR ? 8 : 7} className="text-center py-16 text-muted-foreground">No leave requests.</td></tr>}
            {items.map((l) => (
              <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`leave-row-${l.id}`}>
                {isHR && <td className="px-4 py-3 font-medium">{l.user_name}<div className="text-[10px] text-muted-foreground">{l.user_role}</div></td>}
                <td className="px-4 py-3"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${TYPE_STYLE[l.type] || ""}`}>{l.type}</span></td>
                <td className="px-4 py-3">{l.start_date}</td>
                <td className="px-4 py-3">{l.end_date}</td>
                <td className="px-4 py-3 max-w-[240px] truncate text-xs">{l.reason}</td>
                <td className="px-4 py-3">
                  <span className={`text-[10px] uppercase tracking-widest border px-2 py-0.5 rounded ${STATUS_STYLE[l.status] || ""}`} data-testid={`leave-status-${l.id}`}>{l.status}</span>
                  {l.review_note && l.status === "rejected" && <div className="text-[10px] text-muted-foreground mt-1 max-w-[180px] truncate">{l.review_note}</div>}
                </td>
                <td className="px-4 py-3 text-xs">{l.reviewed_by_name || "—"}</td>
                <td className="px-4 py-3 text-right">
                  {isHR && l.status === "pending" && (
                    <>
                      <Button size="sm" variant="outline" onClick={() => setReviewDialog({ id: l.id, kind: "approve" })} className="h-7" data-testid={`approve-${l.id}`}><Check size={12} className="mr-0.5 text-emerald-600" />Approve</Button>
                      <Button size="sm" variant="outline" onClick={() => setReviewDialog({ id: l.id, kind: "reject" })} className="h-7 ml-1" data-testid={`reject-${l.id}`}><X size={12} className="mr-0.5 text-red-600" />Reject</Button>
                    </>
                  )}
                  {(l.user_id === user?.id || isHR) && l.status !== "approved" && (
                    <Button data-perm="delete" size="sm" variant="ghost" onClick={() => del(l)} className="h-7 ml-1"><Trash2 size={12} className="text-destructive" /></Button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Request leave</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>From</Label><DatePicker value={form.start_date} onChange={(v) => setForm({ ...form, start_date: v })} testid="l-start" disablePast /></div>
              <div><Label>To</Label><DatePicker value={form.end_date} onChange={(v) => setForm({ ...form, end_date: v })} testid="l-end" disablePast /></div>
            </div>
            <div>
              <Label>Type</Label>
              <Select value={form.type} onValueChange={(v) => setForm({ ...form, type: v })}>
                <SelectTrigger data-testid="l-type"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {["sick","casual","personal","emergency","unpaid"].map(t => <SelectItem key={t} value={t}>{t[0].toUpperCase() + t.slice(1)}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div><Label>Reason</Label><Textarea rows={4} required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} placeholder="Family function, medical, etc." data-testid="l-reason" /></div>
            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="l-submit">{busy ? "Submitting…" : "Submit request"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={!!reviewDialog} onOpenChange={(o) => !o && setReviewDialog(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{reviewDialog?.kind === "approve" ? "Approve leave" : "Reject leave"}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <p className="text-sm">{reviewDialog?.kind === "approve" ? "Approving will auto-mark absent on the attendance sheet for the leave dates." : "Please state the reason for rejection — the staff member will see this."}</p>
            <div>
              <Label>Note {reviewDialog?.kind === "reject" && <span className="text-red-600">*</span>}</Label>
              <Textarea rows={4} value={reviewNote} onChange={(e) => setReviewNote(e.target.value)} placeholder={reviewDialog?.kind === "approve" ? "Optional: any note to the requester" : "e.g. Peak season — please reschedule"} data-testid="review-note" />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setReviewDialog(null)}>Cancel</Button>
            <Button
              onClick={submitReview}
              disabled={busy || (reviewDialog?.kind === "reject" && !reviewNote.trim())}
              className={reviewDialog?.kind === "approve" ? "bg-emerald-600 hover:bg-emerald-700 text-white" : "bg-red-600 hover:bg-red-700 text-white"}
              data-testid="review-submit"
            >{reviewDialog?.kind === "approve" ? "Approve" : "Reject"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
