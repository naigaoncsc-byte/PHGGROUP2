import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Plus, Pencil, Trash2, MapPin, Phone, Mail, ExternalLink } from "lucide-react";
import { toast } from "sonner";
import PhoneInput from "@/components/PhoneInput";

const EMPTY = {
  name: "", branch_code: "", address_line1: "", address_line2: "",
  city: "", state: "", pincode: "", phone: "", email: "", map_link: "",
  manager_name: "", is_head_office: false, is_active: true, display_order: 0,
};

export default function Branches({ canEdit }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try { const { data } = await api.get("/website/branches"); setItems(data || []); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); }, []);

  const openNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const openEdit = (b) => { setEditing(b); setForm({ ...EMPTY, ...b }); setOpen(true); };

  const save = async (e) => {
    e.preventDefault();
    if (!form.name.trim()) return toast.error("Name is required");
    setBusy(true);
    try {
      const payload = { ...form, display_order: Number(form.display_order) || 0 };
      if (editing) await api.patch(`/website/branches/${editing.id}`, payload);
      else await api.post("/website/branches", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (b) => {
    if (!(await confirmDelete("Branches", `Delete branch "${b.name}"?`))) return;
    try { await api.delete(`/website/branches/${b.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="text-sm text-muted-foreground">{items.length} branch{items.length !== 1 && "es"}</div>
        {canEdit && <Button onClick={openNew} data-testid="branches-add-btn"><Plus size={16} className="mr-2" />Add Branch</Button>}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {items.map((b) => (
          <div key={b.id} className="rounded-xl border border-border bg-card p-5 hover-lift" data-testid={`branch-card-${b.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <div className="font-display text-lg">{b.name}</div>
                  {b.is_head_office && <Badge className="bg-gold text-brand-900 text-[10px]">HEAD OFFICE</Badge>}
                  {!b.is_active && <Badge variant="outline" className="text-[10px]">Inactive</Badge>}
                </div>
                {b.branch_code && <div className="text-[10px] uppercase tracking-widest text-muted-foreground mt-0.5">{b.branch_code}</div>}
              </div>
              {canEdit && (
                <div className="flex gap-1">
                  <Button size="icon" variant="ghost" onClick={() => openEdit(b)} data-testid={`branch-edit-${b.id}`}><Pencil size={14} /></Button>
                  <Button data-perm="delete" size="icon" variant="ghost" onClick={() => del(b)} className="text-destructive" data-testid={`branch-del-${b.id}`}><Trash2 size={14} /></Button>
                </div>
              )}
            </div>
            <div className="mt-3 space-y-1.5 text-sm text-muted-foreground">
              {(b.address_line1 || b.city) && (
                <div className="flex gap-2"><MapPin size={14} className="mt-0.5 shrink-0 text-brand" />
                  <span>{[b.address_line1, b.address_line2, b.city, b.state, b.pincode].filter(Boolean).join(", ")}</span>
                </div>
              )}
              {b.phone && <div className="flex items-center gap-2"><Phone size={14} className="text-brand" />{b.phone}</div>}
              {b.email && <div className="flex items-center gap-2"><Mail size={14} className="text-brand" />{b.email}</div>}
              {b.map_link && <a href={b.map_link} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs text-brand hover:underline"><ExternalLink size={12} />Map</a>}
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <div className="col-span-full text-center py-16 text-muted-foreground border border-dashed rounded-xl">
            No branches yet. Click "Add Branch" to get started.
          </div>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>{editing ? "Edit branch" : "New branch"}</DialogTitle></DialogHeader>
          <form onSubmit={save} className="space-y-3">
            <div className="grid sm:grid-cols-2 gap-3">
              <Field label="Branch Name *"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required data-testid="branch-name" /></Field>
              <Field label="Branch Code"><Input value={form.branch_code} onChange={(e) => setForm({ ...form, branch_code: e.target.value })} /></Field>
              <Field label="Address Line 1"><Input value={form.address_line1} onChange={(e) => setForm({ ...form, address_line1: e.target.value })} /></Field>
              <Field label="Address Line 2"><Input value={form.address_line2} onChange={(e) => setForm({ ...form, address_line2: e.target.value })} /></Field>
              <Field label="City"><Input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></Field>
              <Field label="State"><Input value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} /></Field>
              <Field label="Pincode"><Input value={form.pincode} onChange={(e) => setForm({ ...form, pincode: e.target.value })} /></Field>
              <Field label="Phone"><PhoneInput required={false} value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="branch-phone" /></Field>
              <Field label="Email"><Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
              <Field label="Manager"><Input value={form.manager_name} onChange={(e) => setForm({ ...form, manager_name: e.target.value })} /></Field>
              <Field label="Google Maps link" className="sm:col-span-2"><Input value={form.map_link} onChange={(e) => setForm({ ...form, map_link: e.target.value })} placeholder="https://maps.google.com/…" /></Field>
              <Field label="Display order"><Input type="number" value={form.display_order} onChange={(e) => setForm({ ...form, display_order: e.target.value })} /></Field>
              <div className="flex flex-col gap-2 justify-end pb-1">
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <Switch checked={form.is_head_office} onCheckedChange={(v) => setForm({ ...form, is_head_office: v })} data-testid="branch-head-office" />
                  Head office
                </label>
                <label className="flex items-center gap-2 text-sm cursor-pointer">
                  <Switch checked={form.is_active} onCheckedChange={(v) => setForm({ ...form, is_active: v })} data-testid="branch-active" />
                  Active (show on website)
                </label>
              </div>
            </div>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} data-testid="branch-save">{busy ? "Saving…" : "Save"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Field({ label, children, className = "" }) {
  return (
    <div className={className}>
      <Label className="text-xs text-muted-foreground mb-1 block">{label}</Label>
      {children}
    </div>
  );
}
