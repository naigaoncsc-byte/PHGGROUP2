import { useRef, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Building2, Landmark, Upload, AlertTriangle, Lock } from "lucide-react";

export const COMPANY_FIELDS = [["company_name", "Business name *"], ["branch", "Office / branch"], ["mobile", "Phone"], ["email", "Email"], ["website", "Website"], ["gstin", "GSTIN"], ["pan", "PAN"], ["rera_number", "MahaRERA number"], ["signatory_name", "Authorized signatory name"]];
export const BANK_FIELDS = [["account_holder", "Account holder name"], ["bank_name", "Bank name"], ["branch", "Branch"], ["account_number", "Account number"], ["ifsc", "IFSC"], ["account_type", "Account type"], ["upi_id", "UPI ID (QR auto-generated)"]];

export function ImageUpload({ label, value, onChange, kind, disabled, testId }) {
  const ref = useRef(null);
  const [busy, setBusy] = useState(false);
  const up = async (f) => {
    if (!f) return;
    setBusy(true);
    try { const fd = new FormData(); fd.append("file", f); fd.append("kind", kind); const { data } = await api.post("/bills/assets", fd, { headers: { "Content-Type": "multipart/form-data" } }); onChange(data.url); toast.success(`${label} uploaded`); }
    catch (e) { toast.error(e.response?.data?.detail || "Upload failed"); } finally { setBusy(false); }
  };
  return (
    <div>
      <Label className="text-xs">{label}</Label>
      <div className="flex items-center gap-2 mt-1">
        {value ? <img src={value} alt={label} className="h-10 w-16 object-contain rounded border border-border bg-white" /> : <div className="h-10 w-16 rounded border border-dashed border-border grid place-items-center text-[10px] text-muted-foreground">none</div>}
        <input ref={ref} type="file" accept="image/*" className="hidden" onChange={(e) => up(e.target.files?.[0])} data-testid={`${testId}-file`} />
        {!disabled && <Button type="button" size="sm" variant="outline" disabled={busy} onClick={() => ref.current?.click()} data-testid={testId}><Upload size={12} className="mr-1" />{busy ? "…" : value ? "Replace" : "Upload"}</Button>}
        {!disabled && value && <Button type="button" size="sm" variant="ghost" onClick={() => onChange("")} data-testid={`${testId}-remove`}>Remove</Button>}
      </div>
    </div>
  );
}

/** Company + bank details saved ON the invoice (snapshot) — selectable from saved profiles or entered manually. */
export function CompanyBankSection({ company, bank, onCompany, onBank, profiles, bankAccounts, canEdit, verificationRequired, qrDataUrl }) {
  const pickProfile = (id) => { const p = profiles.find((x) => x.id === id); if (!p) return; onCompany({ ...company, ...Object.fromEntries(COMPANY_FIELDS.map(([k]) => [k, p[k] || ""])), office_address: p.office_address || "", logo_url: p.logo_url || "", signature_url: p.signature_url || "", stamp_url: p.stamp_url || "", profile_id: p.id }); };
  const pickBank = (id) => { if (id === "__none") { onBank({}); return; } const b = bankAccounts.find((x) => x.id === id); if (!b) return; onBank({ ...Object.fromEntries(BANK_FIELDS.map(([k]) => [k, b[k] || ""])), account_id: b.id }); };
  const dis = !canEdit;
  return (
    <div className="rounded-xl border border-border bg-card p-4 md:p-5 space-y-4" data-testid="bill-company-bank">
      <div className="flex flex-wrap items-center gap-2">
        <Building2 size={15} className="text-brand" /><div className="text-[10px] uppercase tracking-[0.22em] text-brand">Issuing company & bank details (saved on this invoice)</div>
        {!canEdit && <span className="ml-auto inline-flex items-center gap-1 text-[11px] text-muted-foreground"><Lock size={11} />Needs “Edit Invoice Company & Bank Details” permission</span>}
      </div>
      {verificationRequired && <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900 flex gap-2" data-testid="bill-verify-banner"><AlertTriangle size={14} className="shrink-0 mt-0.5" /><p>This invoice was saved before company &amp; bank details were stored on invoices. The fields below are pre-filled from the <b>current</b> defaults for your review — verify or correct them, then save. Nothing is substituted silently; PDF / Word downloads stay blocked until you confirm.</p></div>}
      <div className="grid md:grid-cols-2 gap-3">
        <div><Label className="text-xs">Use a saved company profile</Label>
          <select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" disabled={dis} value={company.profile_id || ""} onChange={(e) => pickProfile(e.target.value)} data-testid="bill-company-profile"><option value="">— manual / as saved —</option>{profiles.map((p) => <option key={p.id} value={p.id}>{p.label || p.company_name}{p.is_default ? " (default)" : ""}</option>)}</select></div>
        <div><Label className="text-xs">Use a saved bank account</Label>
          <select className="mt-1 h-9 w-full rounded-md border border-border bg-background px-2 text-sm" disabled={dis} value={bank.account_id || ""} onChange={(e) => pickBank(e.target.value)} data-testid="bill-bank-account"><option value="">— manual / as saved —</option><option value="__none">No bank details on this invoice</option>{bankAccounts.map((b) => <option key={b.id} value={b.id}>{b.label || b.bank_name} ··{String(b.account_number || "").slice(-4)}{b.is_default ? " (default)" : ""}</option>)}</select></div>
      </div>
      <div className="grid md:grid-cols-3 gap-3">
        {COMPANY_FIELDS.map(([k, l]) => <div key={k}><Label className="text-xs">{l}</Label><Input value={company[k] || ""} disabled={dis} onChange={(e) => onCompany({ ...company, [k]: e.target.value, profile_id: "" })} data-testid={`bill-co-${k}`} /></div>)}
        <div className="md:col-span-2"><Label className="text-xs">Billing address</Label><Textarea rows={2} value={company.office_address || ""} disabled={dis} onChange={(e) => onCompany({ ...company, office_address: e.target.value, profile_id: "" })} data-testid="bill-co-office_address" /></div>
        <ImageUpload label="Logo" kind="logo" value={company.logo_url} disabled={dis} onChange={(u) => onCompany({ ...company, logo_url: u })} testId="bill-co-logo" />
        <ImageUpload label="Signature" kind="signature" value={company.signature_url} disabled={dis} onChange={(u) => onCompany({ ...company, signature_url: u })} testId="bill-co-signature" />
        <ImageUpload label="Stamp" kind="stamp" value={company.stamp_url} disabled={dis} onChange={(u) => onCompany({ ...company, stamp_url: u })} testId="bill-co-stamp" />
      </div>
      <div className="flex items-center gap-2 pt-2 border-t border-border"><Landmark size={14} className="text-brand" /><div className="text-[10px] uppercase tracking-[0.22em] text-brand">Bank & payment details</div></div>
      <div className="grid md:grid-cols-3 gap-3">
        {BANK_FIELDS.map(([k, l]) => <div key={k}><Label className="text-xs">{l}</Label><Input value={bank[k] || ""} disabled={dis} onChange={(e) => onBank({ ...bank, [k]: e.target.value, account_id: "" })} data-testid={`bill-bank-${k}`} /></div>)}
        <div><Label className="text-xs">Payment QR</Label><div className="mt-1 text-xs text-muted-foreground flex items-center gap-2">{qrDataUrl ? <img src={qrDataUrl} alt="UPI QR" className="h-14 w-14 border border-border rounded" data-testid="bill-qr" /> : <span data-testid="bill-qr-none">No QR — add a UPI ID and save to generate.</span>}{bank.upi_id && <span>Regenerated on save when the UPI ID changes.</span>}</div></div>
      </div>
    </div>
  );
}
