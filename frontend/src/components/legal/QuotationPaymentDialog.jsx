import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { IndianRupee } from "lucide-react";

export const PAY_STATUS = {
  paid: { label: "Paid", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  partially_paid: { label: "Advance received", cls: "bg-sky-100 text-sky-800 border-sky-200" },
  pending: { label: "Pending", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  overdue: { label: "Overdue", cls: "bg-red-100 text-red-800 border-red-200" },
};
const inr = (n) => `₹ ${Number(n || 0).toLocaleString("en-IN", { minimumFractionDigits: 2 })}`;
const MODES = ["Cash", "UPI", "Bank Transfer / NEFT", "Cheque", "Card", "Other"];
const EMPTY = { amount: "", date: "", mode: "", reference: "" };

export const PaymentBadge = ({ payment }) => {
  const s = PAY_STATUS[payment?.status] || PAY_STATUS.pending;
  return (
    <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] uppercase tracking-widest ${s.cls}`} data-testid={`q-pay-status-${payment?.status || "pending"}`}>
      {s.label}{payment?.status === "overdue" && payment.days_overdue > 0 ? ` · ${payment.days_overdue}d` : ""}
    </span>
  );
};

function PayEntry({ title, value, onChange, testid }) {
  const set = (k, v) => onChange({ ...value, [k]: v });
  return (
    <div className="rounded-lg border border-border p-3 space-y-2">
      <div className="text-[10px] uppercase tracking-[0.2em] text-brand">{title}</div>
      <div className="grid grid-cols-2 gap-2">
        <div><Label className="text-xs">Amount (₹)</Label><Input type="number" min={0} step="0.01" value={value.amount} onChange={(e) => set("amount", e.target.value)} data-testid={`${testid}-amount`} /></div>
        <div><Label className="text-xs">Date</Label><Input type="date" value={value.date || ""} onChange={(e) => set("date", e.target.value)} data-testid={`${testid}-date`} /></div>
        <div><Label className="text-xs">Mode</Label>
          <select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={value.mode || ""} onChange={(e) => set("mode", e.target.value)} data-testid={`${testid}-mode`}>
            <option value="">—</option>{MODES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select></div>
        <div><Label className="text-xs">Reference / UTR</Label><Input value={value.reference || ""} onChange={(e) => set("reference", e.target.value)} data-testid={`${testid}-ref`} /></div>
      </div>
    </div>
  );
}

export function QuotationPaymentDialog({ quotation, onClose, onSaved }) {
  const [due, setDue] = useState("");
  const [adv, setAdv] = useState(EMPTY);
  const [bal, setBal] = useState(EMPTY);
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!quotation) return;
    setDue(quotation.payment_due_date || "");
    setAdv({ ...EMPTY, ...(quotation.advance || {}), amount: quotation.advance?.amount || "" });
    setBal({ ...EMPTY, ...(quotation.balance || {}), amount: quotation.balance?.amount || "" });
    setNotes(quotation.payment_notes || "");
  }, [quotation]);
  if (!quotation) return null;
  const total = Number(quotation.quotation_total || 0);
  const received = Number(adv.amount || 0) + Number(bal.amount || 0);
  const balanceDue = Math.max(total - received, 0);
  const over = received > total + 0.009;
  const save = async () => {
    setSaving(true);
    try {
      const { data } = await api.patch(`/legal/quotations/${quotation.id}/payment`, {
        payment_due_date: due, payment_notes: notes,
        advance: { ...adv, amount: Number(adv.amount || 0) }, balance: { ...bal, amount: Number(bal.amount || 0) },
      });
      toast.success(`Payment updated — ${PAY_STATUS[data.payment.status]?.label || data.payment.status}`);
      onSaved(data);
    } catch (e) {
      const d = e.response?.data?.detail;
      toast.error(typeof d === "string" ? d : "Could not save payment");
    } finally { setSaving(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto" data-testid="q-payment-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl flex items-center gap-2"><IndianRupee size={18} className="text-brand" />Payment · {quotation.quotation_no}</DialogTitle></DialogHeader>
        <div className="text-xs text-muted-foreground">{quotation.party_second_name} · Quotation total <b className="text-foreground">{inr(total)}</b></div>
        <div className="grid sm:grid-cols-2 gap-3">
          <div><Label className="text-xs">Payment due date</Label><Input type="date" value={due} onChange={(e) => setDue(e.target.value)} data-testid="q-pay-due" /><p className="text-[11px] text-muted-foreground mt-1">Balance unpaid after this date is marked Overdue (IST).</p></div>
          <div className="rounded-lg border border-border bg-muted/30 p-3 text-sm space-y-1" data-testid="q-pay-summary">
            <div className="flex justify-between"><span>Received</span><b>{inr(received)}</b></div>
            <div className="flex justify-between"><span>Balance due</span><b className={balanceDue > 0 ? "text-amber-700" : "text-emerald-700"}>{inr(balanceDue)}</b></div>
            {over && <div className="text-xs text-red-700" data-testid="q-pay-over">Received exceeds the quotation total.</div>}
          </div>
          <PayEntry title="Advance payment" value={adv} onChange={setAdv} testid="q-pay-adv" />
          <PayEntry title="Balance payment" value={bal} onChange={setBal} testid="q-pay-bal" />
          <div className="sm:col-span-2"><Label className="text-xs">Notes</Label><Textarea rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} data-testid="q-pay-notes" /></div>
        </div>
        {(quotation.payment_history || []).length > 0 && (
          <div className="text-[11px] text-muted-foreground">Last updated by {quotation.payment_updated_by || "—"} · {quotation.payment_updated_at ? new Date(quotation.payment_updated_at).toLocaleString("en-IN") : ""}</div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button className="bg-brand text-white" disabled={saving || over} onClick={save} data-testid="q-pay-save">Save payment</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
