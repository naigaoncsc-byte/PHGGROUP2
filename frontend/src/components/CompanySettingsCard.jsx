import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Building2, Save } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";

export default function CompanySettingsCard() {
  const { user } = useAuth();
  const canEdit = ["super_admin", "admin"].includes(user?.role);
  const [form, setForm] = useState({
    company_name: "", office_address: "", mobile: "", email: "", website: "", rera_number: "", bill_terms: "",
  });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const { data } = await api.get("/settings/company");
        setForm(data);
      } catch {}
    })();
  }, []);

  const save = async () => {
    setBusy(true);
    try {
      const { data } = await api.patch("/settings/company", form);
      setForm(data);
      toast.success("Company settings saved — used on all bills & invoices");
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to save");
    } finally { setBusy(false); }
  };

  return (
    <div className="rounded-xl border border-border bg-card p-6" data-testid="company-settings-card">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
        <div className="flex items-center gap-2">
          <Building2 size={16} className="text-brand" />
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Company settings</div>
        </div>
        {canEdit && (
          <Button size="sm" onClick={save} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="company-save">
            <Save size={12} className="mr-1" />{busy ? "Saving…" : "Save"}
          </Button>
        )}
      </div>
      <p className="text-xs text-muted-foreground mb-4">These details are printed on every Sale Bill / Invoice header. Nothing is hard-coded — update here once and all future bills pick it up.</p>
      <div className="grid md:grid-cols-3 gap-3">
        <div><Label className="text-xs">Company Name</Label><Input value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} disabled={!canEdit} data-testid="c-name" /></div>
        <div><Label className="text-xs">Mobile Number</Label><Input value={form.mobile} onChange={(e) => setForm({ ...form, mobile: e.target.value })} disabled={!canEdit} data-testid="c-mobile" /></div>
        <div><Label className="text-xs">Email ID</Label><Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} disabled={!canEdit} data-testid="c-email" /></div>
        <div><Label className="text-xs">Website</Label><Input value={form.website} onChange={(e) => setForm({ ...form, website: e.target.value })} disabled={!canEdit} data-testid="c-website" /></div>
        <div className="md:col-span-2"><Label className="text-xs">MahaRERA Registration Number</Label><Input value={form.rera_number} onChange={(e) => setForm({ ...form, rera_number: e.target.value })} disabled={!canEdit} data-testid="c-rera" /></div>
        <div className="md:col-span-3"><Label className="text-xs">Office Address</Label><Textarea rows={2} value={form.office_address} onChange={(e) => setForm({ ...form, office_address: e.target.value })} disabled={!canEdit} data-testid="c-address" /></div>
        <div className="md:col-span-3"><Label className="text-xs">Default Bill Terms &amp; Conditions (one per line)</Label><Textarea rows={5} value={form.bill_terms} onChange={(e) => setForm({ ...form, bill_terms: e.target.value })} disabled={!canEdit} data-testid="c-terms" className="text-xs" /></div>
      </div>
    </div>
  );
}
