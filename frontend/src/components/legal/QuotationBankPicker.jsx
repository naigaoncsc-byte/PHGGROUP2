import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Landmark } from "lucide-react";

export const QBANK_LABELS = { account_holder: "Account Holder Name", bank_name: "Bank Name", account_number: "Account Number", ifsc: "IFSC Code", branch_name: "Branch Name", account_type: "Account Type", upi_id: "UPI ID" };

/** Quotation form: pick a saved bank account, toggle bank/QR on the PDF, preview what will print. */
export function QuotationBankPicker({ form, setForm }) {
  const [accounts, setAccounts] = useState([]);
  useEffect(() => { api.get("/legal/quotation-settings/bank-accounts").then((r) => setAccounts((r.data.items || []).filter((a) => a.is_active !== false))).catch(() => setAccounts([])); }, []);
  const selected = accounts.find((a) => a.id === form.bank_account_id) || accounts.find((a) => a.is_default);
  const show = form.show_bank_details !== false;
  return (
    <div className="rounded-lg border border-border bg-white p-3 mt-3" data-testid="q-bank-section">
      <div className="flex flex-wrap items-center gap-3">
        <div className="text-[10px] uppercase tracking-widest text-brand inline-flex items-center gap-1"><Landmark size={12} />Bank account on PDF</div>
        <label className="inline-flex items-center gap-2 text-xs ml-auto">Show bank details<Switch checked={show} onCheckedChange={(v) => setForm({ ...form, show_bank_details: v })} data-testid="q-show-bank" /></label>
        <label className="inline-flex items-center gap-2 text-xs">Show payment QR<Switch checked={form.show_payment_qr !== false} disabled={!show} onCheckedChange={(v) => setForm({ ...form, show_payment_qr: v })} data-testid="q-show-qr" /></label>
      </div>
      {show && <div className="grid gap-2 md:grid-cols-2 mt-2">
        <div><Label className="text-xs">Select bank account</Label>
          <select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={form.bank_account_id || ""} onChange={(e) => setForm({ ...form, bank_account_id: e.target.value })} data-testid="q-bank-select">
            <option value="">Default account{accounts.find((a) => a.is_default) ? ` (${accounts.find((a) => a.is_default).bank_name})` : ""}</option>
            {accounts.map((a) => <option key={a.id} value={a.id}>{a.bank_name} ··{String(a.account_number_masked || a.account_number || "").slice(-4)}{a.is_default ? " · default" : ""}</option>)}
          </select>
          {accounts.length === 0 && <div className="text-[11px] text-amber-700 mt-1">No bank accounts saved yet — add them in Settings → Quotation Settings → Bank Account Details.</div>}</div>
        <div className="rounded-md bg-[#EAF3FC] border border-[#D4A017] p-2 text-xs" data-testid="q-bank-preview">
          <div className="font-semibold text-[#062750] mb-1">Preview — printed below the total</div>
          {selected ? <div className="flex gap-2"><div className="flex-1">{Object.entries(QBANK_LABELS).map(([k, l]) => (selected[k] ? <div key={k}><span className="text-[#062750] font-medium">{l}:</span> {k === "account_number" ? selected.account_number_masked || selected[k] : selected[k]}</div> : null))}</div>{form.show_payment_qr !== false && selected.qr_url && <img src={selected.qr_url} alt="UPI QR" className="h-16 w-16 border border-[#D4A017] bg-white" />}</div> : <div className="text-muted-foreground">Nothing will print — no account selected / saved.</div>}
        </div>
      </div>}
    </div>
  );
}
