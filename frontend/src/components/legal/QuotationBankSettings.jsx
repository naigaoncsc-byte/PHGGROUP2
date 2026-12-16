import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Landmark, Plus, Pencil, Star, Power, Upload, Lock } from "lucide-react";

const EMPTY = { account_holder: "Shree Samarth Consultancy", bank_name: "", account_number: "", confirm_account_number: "", ifsc: "", branch_name: "", account_type: "", upi_id: "", qr_url: "", is_default: false, is_active: true };
const FIELDS = [["bank_name", "Bank Name"], ["account_number", "Account Number"], ["confirm_account_number", "Confirm Account Number"], ["ifsc", "IFSC Code"], ["branch_name", "Branch Name"], ["upi_id", "UPI ID"]];

/** Settings → Quotation Settings → Bank Account Details (Super Admin / Admin). Printed on Shree Samarth quotation PDFs. */
export default function QuotationBankSettings() {
  const { user } = useAuth();
  const can = ["super_admin", "admin"].includes(user?.role);
  const [items, setItems] = useState([]);
  const [edit, setEdit] = useState(null);
  const [busy, setBusy] = useState(false);
  const fileRef = useRef(null);
  const load = () => api.get("/legal/quotation-settings/bank-accounts").then((r) => setItems(r.data.items || [])).catch(() => {});
  useEffect(() => { load(); }, []);
  const set = (k, v) => setEdit({ ...edit, [k]: v });
  const save = async () => {
    if (edit.account_number !== edit.confirm_account_number) { toast.error("Account number and confirmation do not match"); return; }
    setBusy(true);
    try { if (edit.id) await api.put(`/legal/quotation-settings/bank-accounts/${edit.id}`, edit); else await api.post("/legal/quotation-settings/bank-accounts", edit); toast.success("Bank details saved"); setEdit(null); load(); }
    catch (e) { toast.error(e.response?.data?.detail || "Save failed"); } finally { setBusy(false); }
  };
  const uploadQr = async (f) => { if (!f) return; const fd = new FormData(); fd.append("file", f); fd.append("kind", "qr"); try { const { data } = await api.post("/bills/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); set("qr_url", data.url); toast.success("QR uploaded"); } catch (e) { toast.error(e.response?.data?.detail || "Upload failed"); } };
  const toggle = async (a) => { try { await api.patch(`/legal/quotation-settings/bank-accounts/${a.id}/active`); load(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  const makeDefault = async (a) => { try { await api.put(`/legal/quotation-settings/bank-accounts/${a.id}`, { ...a, confirm_account_number: a.account_number, is_default: true }); load(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  return (
    <section className="rounded-xl border border-border bg-card" data-testid="quotation-bank-settings">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-border">
        <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><Landmark size={11} />Quotation Settings</div><div className="font-display text-xl">Bank Account Details</div><p className="text-xs text-muted-foreground">Printed in the navy & gold “Bank Account Details” box on Shree Samarth Consultancy quotation PDFs.{!can && <span className="inline-flex items-center gap-1 ml-2"><Lock size={11} />View only</span>}</p></div>
        {can && <Button size="sm" onClick={() => setEdit({ ...EMPTY })} data-testid="qbank-add"><Plus size={13} className="mr-1" />Add bank account</Button>}
      </div>
      <div className="divide-y divide-border text-sm">
        {items.length === 0 && <div className="px-4 py-6 text-center text-xs text-muted-foreground">No bank accounts saved. Quotations print without bank details until one is added.</div>}
        {items.map((a) => <div key={a.id} className={`px-4 py-3 flex flex-wrap items-center gap-3 ${a.is_active === false ? "opacity-60" : ""}`} data-testid={`qbank-row-${a.id}`}>
          {a.qr_url && <img src={a.qr_url} alt="QR" className="h-10 w-10 border border-border rounded" />}
          <div className="min-w-0 flex-1"><div className="font-medium">{a.bank_name || "Bank"} · {a.account_number_masked}{a.is_default && <span className="ml-2 text-[10px] uppercase tracking-widest text-gold-dark bg-gold/10 px-1.5 py-0.5 rounded">default</span>}{a.is_active === false && <span className="ml-2 text-[10px] uppercase tracking-widest text-red-700">inactive</span>}</div>
            <div className="text-xs text-muted-foreground truncate">{[a.account_holder, a.ifsc, a.branch_name, a.account_type, a.upi_id].filter(Boolean).join(" · ")}</div></div>
          {can && <div className="flex gap-1">{!a.is_default && a.is_active !== false && <Button variant="ghost" size="sm" title="Set default" onClick={() => makeDefault(a)} data-testid={`qbank-default-${a.id}`}><Star size={14} /></Button>}<Button variant="ghost" size="sm" onClick={() => setEdit({ ...EMPTY, ...a, confirm_account_number: a.account_number })} data-testid={`qbank-edit-${a.id}`}><Pencil size={14} /></Button><Button variant="ghost" size="sm" title={a.is_active === false ? "Activate" : "Deactivate"} onClick={() => toggle(a)} data-testid={`qbank-toggle-${a.id}`}><Power size={14} className={a.is_active === false ? "text-muted-foreground" : "text-emerald-600"} /></Button></div>}
        </div>)}
      </div>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent className="max-w-xl max-h-[90vh] overflow-y-auto" data-testid="qbank-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">{edit?.id ? "Edit" : "Add"} bank account</DialogTitle></DialogHeader>
          {edit && <div className="grid sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2"><Label className="text-xs">Account Holder Name</Label><Input value={edit.account_holder} onChange={(e) => set("account_holder", e.target.value)} data-testid="qbank-f-account_holder" /></div>
            {FIELDS.map(([k, l]) => <div key={k}><Label className="text-xs">{l}</Label><Input value={edit[k] || ""} onChange={(e) => set(k, e.target.value)} data-testid={`qbank-f-${k}`} /></div>)}
            <div><Label className="text-xs">Account Type</Label><select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" value={edit.account_type || ""} onChange={(e) => set("account_type", e.target.value)} data-testid="qbank-f-account_type"><option value="">—</option><option>Current</option><option>Savings</option></select></div>
            <div><Label className="text-xs">UPI Payment QR Code</Label><div className="flex items-center gap-2 mt-1">{edit.qr_url ? <img src={edit.qr_url} alt="QR" className="h-12 w-12 border border-border rounded" /> : <div className="h-12 w-12 rounded border border-dashed border-border" />}<input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => uploadQr(e.target.files?.[0])} data-testid="qbank-f-qr-file" /><Button type="button" size="sm" variant="outline" onClick={() => fileRef.current?.click()} data-testid="qbank-f-qr"><Upload size={12} className="mr-1" />{edit.qr_url ? "Replace" : "Upload"}</Button>{edit.qr_url && <Button type="button" size="sm" variant="ghost" onClick={() => set("qr_url", "")}>Remove</Button>}</div></div>
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={!!edit.is_default} onChange={(e) => set("is_default", e.target.checked)} data-testid="qbank-f-default" />Set as default bank account</label>
            <label className="inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={edit.is_active !== false} onChange={(e) => set("is_active", e.target.checked)} data-testid="qbank-f-active" />Active</label>
          </div>}
          <DialogFooter><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} disabled={busy} className="bg-brand text-white" data-testid="qbank-save">{busy ? "Saving…" : "Save Changes"}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
