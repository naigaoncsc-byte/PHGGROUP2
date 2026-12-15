import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Building2, Landmark, Plus, Pencil, Trash2, Star, Lock } from "lucide-react";
import { COMPANY_FIELDS, BANK_FIELDS, ImageUpload } from "@/components/bills/CompanyBankSection";
import { maskAccount } from "@/lib/billDownload";
import { confirmDelete } from "@/lib/confirmDelete";

const EMPTY_PROFILE = { label: "", company_name: "", branch: "", office_address: "", mobile: "", email: "", website: "", gstin: "", pan: "", rera_number: "", signatory_name: "", logo_url: "", signature_url: "", stamp_url: "", bill_terms: "", is_default: false };
const EMPTY_BANK = { label: "", account_holder: "", bank_name: "", branch: "", account_number: "", ifsc: "", account_type: "", upi_id: "", is_default: false };

/** Defaults used for FUTURE invoices only — existing invoices keep their own saved snapshot. */
export default function CompanyBank() {
  const [data, setData] = useState(null);
  const [edit, setEdit] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/settings/company-profiles").then((r) => setData(r.data)).catch((e) => toast.error(e.response?.data?.detail || "Could not load"));
  useEffect(() => { load(); }, []);
  if (!data) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const can = data.can_manage;
  const save = async () => {
    const { type, item } = edit; const isBank = type === "bank";
    if (!(isBank ? item.account_holder : item.company_name)) { toast.error(isBank ? "Account holder is required" : "Business name is required"); return; }
    setBusy(true);
    try {
      const base = isBank ? "/settings/bank-accounts" : "/settings/company-profiles";
      if (item.id) await api.put(`${base}/${item.id}`, item); else await api.post(base, item);
      toast.success("Saved — applies to new invoices only"); setEdit(null); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); } finally { setBusy(false); }
  };
  const remove = async (type, item) => {
    if (!(await confirmDelete("Company & Bank Details", `Delete ${type === "bank" ? "bank account" : "company profile"} "${item.label || item.company_name || item.bank_name}"? Existing invoices keep their saved copy.`))) return;
    try { await api.delete(`${type === "bank" ? "/settings/bank-accounts" : "/settings/company-profiles"}/${item.id}`); toast.success("Deleted"); load(); } catch (e) { toast.error(e.response?.data?.detail || "Delete failed"); }
  };
  const makeDefault = async (type, item) => { try { await api.put(`${type === "bank" ? "/settings/bank-accounts" : "/settings/company-profiles"}/${item.id}`, { ...item, is_default: true }); load(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  const item = edit?.item || {};
  const set = (k, v) => setEdit({ ...edit, item: { ...item, [k]: v } });
  return (
    <div className="space-y-5 max-w-5xl mx-auto" data-testid="company-bank-page">
      <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand">Settings</div><h1 className="font-display text-3xl leading-tight">Company & Bank Details</h1>
        <p className="text-sm text-muted-foreground">Defaults pre-filled on <b>new</b> Sale Bills / Invoices. Changing them never alters invoices that were already saved — each invoice keeps its own copy.</p>
        {!can && <div className="mt-2 inline-flex items-center gap-1 text-xs text-muted-foreground" data-testid="company-bank-readonly"><Lock size={12} />You can view these defaults but need the “Manage Company & Bank Defaults” permission to change them.</div>}</div>
      {[["profile", "Company profiles / branches", Building2, data.profiles, EMPTY_PROFILE], ["bank", "Bank accounts", Landmark, data.bank_accounts, EMPTY_BANK]].map(([type, title, Icon, list, empty]) => (
        <section key={type} className="rounded-xl border border-border bg-card" data-testid={`cb-section-${type}`}>
          <div className="flex items-center justify-between px-4 py-3 border-b border-border"><div className="inline-flex items-center gap-2 text-[10px] uppercase tracking-[0.22em] text-brand"><Icon size={14} />{title}</div>{can && <Button size="sm" onClick={() => setEdit({ type, item: { ...empty } })} data-testid={`cb-add-${type}`}><Plus size={13} className="mr-1" />Add</Button>}</div>
          <div className="divide-y divide-border text-sm">
            {list.length === 0 && <div className="px-4 py-6 text-center text-muted-foreground text-xs">{type === "profile" ? `No profiles yet. New invoices fall back to the legacy Company Settings (${data.legacy_company?.company_name || "PROPERTY HUB"}).` : "No bank accounts yet — new invoices are created without bank details."}</div>}
            {list.map((x) => <div key={x.id} className="px-4 py-3 flex flex-wrap items-center gap-3" data-testid={`cb-row-${x.id}`}>
              {type === "profile" && x.logo_url && <img src={x.logo_url} alt="" className="h-8 w-12 object-contain" />}
              <div className="min-w-0 flex-1"><div className="font-medium">{x.label || x.company_name || x.bank_name}{x.is_default && <span className="ml-2 text-[10px] uppercase tracking-widest text-gold-dark bg-gold/10 px-1.5 py-0.5 rounded">default</span>}</div>
                <div className="text-xs text-muted-foreground truncate">{type === "profile" ? [x.company_name, x.branch, x.gstin && `GSTIN ${x.gstin}`, x.rera_number && `RERA ${x.rera_number}`].filter(Boolean).join(" · ") : [x.account_holder, x.bank_name, maskAccount(x.account_number), x.ifsc, x.upi_id].filter(Boolean).join(" · ")}</div></div>
              {can && <div className="flex gap-1">{!x.is_default && <Button variant="ghost" size="sm" onClick={() => makeDefault(type, x)} title="Make default" data-testid={`cb-default-${x.id}`}><Star size={14} /></Button>}<Button variant="ghost" size="sm" onClick={() => setEdit({ type, item: x })} data-testid={`cb-edit-${x.id}`}><Pencil size={14} /></Button><Button variant="ghost" size="sm" onClick={() => remove(type, x)} data-testid={`cb-delete-${x.id}`}><Trash2 size={14} className="text-destructive" /></Button></div>}
            </div>)}
          </div>
        </section>))}
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="cb-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">{item.id ? "Edit" : "Add"} {edit?.type === "bank" ? "bank account" : "company profile"}</DialogTitle></DialogHeader>
          <div className="grid sm:grid-cols-2 gap-3">
            <div><Label className="text-xs">Label (internal)</Label><Input value={item.label || ""} onChange={(e) => set("label", e.target.value)} data-testid="cb-f-label" /></div>
            {(edit?.type === "bank" ? BANK_FIELDS : COMPANY_FIELDS).map(([k, l]) => <div key={k}><Label className="text-xs">{l}</Label><Input value={item[k] || ""} onChange={(e) => set(k, e.target.value)} data-testid={`cb-f-${k}`} /></div>)}
            {edit?.type === "profile" && <>
              <div className="sm:col-span-2"><Label className="text-xs">Billing address</Label><Textarea rows={2} value={item.office_address || ""} onChange={(e) => set("office_address", e.target.value)} data-testid="cb-f-office_address" /></div>
              <div className="sm:col-span-2"><Label className="text-xs">Default terms & conditions</Label><Textarea rows={3} value={item.bill_terms || ""} onChange={(e) => set("bill_terms", e.target.value)} data-testid="cb-f-terms" /></div>
              <ImageUpload label="Logo" kind="logo" value={item.logo_url} onChange={(u) => set("logo_url", u)} testId="cb-f-logo" />
              <ImageUpload label="Signature" kind="signature" value={item.signature_url} onChange={(u) => set("signature_url", u)} testId="cb-f-signature" />
              <ImageUpload label="Stamp" kind="stamp" value={item.stamp_url} onChange={(u) => set("stamp_url", u)} testId="cb-f-stamp" />
            </>}
            <label className="sm:col-span-2 inline-flex items-center gap-2 text-sm"><input type="checkbox" checked={!!item.is_default} onChange={(e) => set("is_default", e.target.checked)} data-testid="cb-f-default" />Use as default for new invoices</label>
          </div>
          <DialogFooter><Button variant="outline" onClick={() => setEdit(null)}>Cancel</Button><Button onClick={save} disabled={busy} className="bg-brand text-white" data-testid="cb-save">{busy ? "Saving…" : "Save"}</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
