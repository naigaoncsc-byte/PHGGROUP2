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
import { Plus, Pencil, Trash2, Sparkles } from "lucide-react";
import { toast } from "sonner";

const EMPTY = { title: "", short_description: "", long_description: "", icon: "Sparkles", category: "", price_note: "", is_active: true, display_order: 0 };
const ICON_HINTS = ["Sparkles", "Scale", "Handshake", "FileText", "Home", "Building2", "KeyRound", "ShieldCheck", "TrendingUp", "PenLine", "Banknote", "Calculator"];

export default function Services({ canEdit }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try { const { data } = await api.get("/website/services"); setItems(data || []); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); }, []);

  const openNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const openEdit = (s) => { setEditing(s); setForm({ ...EMPTY, ...s }); setOpen(true); };

  const save = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return toast.error("Title is required");
    setBusy(true);
    try {
      const payload = { ...form, display_order: Number(form.display_order) || 0 };
      if (editing) await api.patch(`/website/services/${editing.id}`, payload);
      else await api.post("/website/services", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (s) => {
    if (!(await confirmDelete("Website Services", `Delete service "${s.title}"?`))) return;
    try { await api.delete(`/website/services/${s.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="text-sm text-muted-foreground">{items.length} service{items.length !== 1 && "s"}</div>
        {canEdit && <Button onClick={openNew} data-testid="services-add-btn"><Plus size={16} className="mr-2" />Add Service</Button>}
      </div>

      <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
        {items.map((s) => (
          <div key={s.id} className="rounded-xl border border-border bg-card p-5 hover-lift" data-testid={`service-card-${s.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <Sparkles size={16} className="text-brand shrink-0" />
                  <div className="font-display text-lg truncate">{s.title}</div>
                </div>
                {s.category && <Badge variant="outline" className="mt-1.5 text-[10px]">{s.category}</Badge>}
                {!s.is_active && <Badge variant="outline" className="ml-2 text-[10px]">Inactive</Badge>}
                {s.short_description && <p className="text-sm text-muted-foreground mt-2 line-clamp-3">{s.short_description}</p>}
                {s.price_note && <div className="text-xs mt-2 text-brand font-semibold">{s.price_note}</div>}
              </div>
              {canEdit && (
                <div className="flex gap-1 shrink-0">
                  <Button size="icon" variant="ghost" onClick={() => openEdit(s)} data-testid={`service-edit-${s.id}`}><Pencil size={14} /></Button>
                  <Button data-perm="delete" size="icon" variant="ghost" onClick={() => del(s)} className="text-destructive" data-testid={`service-del-${s.id}`}><Trash2 size={14} /></Button>
                </div>
              )}
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <div className="col-span-full text-center py-16 text-muted-foreground border border-dashed rounded-xl">
            No services yet. Add your first one.
          </div>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>{editing ? "Edit service" : "New service"}</DialogTitle></DialogHeader>
          <form onSubmit={save} className="space-y-3">
            <div>
              <Label className="text-xs text-muted-foreground mb-1 block">Title *</Label>
              <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required data-testid="service-title" />
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Category</Label>
                <Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="Legal / Loan / Advisory" />
              </div>
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Price note</Label>
                <Input value={form.price_note} onChange={(e) => setForm({ ...form, price_note: e.target.value })} placeholder="Starting ₹5,000" />
              </div>
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Lucide icon name</Label>
                <Input value={form.icon} onChange={(e) => setForm({ ...form, icon: e.target.value })} list="icon-hints" placeholder="Sparkles" />
                <datalist id="icon-hints">{ICON_HINTS.map((i) => <option key={i} value={i} />)}</datalist>
              </div>
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Display order</Label>
                <Input type="number" value={form.display_order} onChange={(e) => setForm({ ...form, display_order: e.target.value })} />
              </div>
            </div>
            <div>
              <Label className="text-xs text-muted-foreground mb-1 block">Short description</Label>
              <Textarea rows={2} value={form.short_description} onChange={(e) => setForm({ ...form, short_description: e.target.value })} />
            </div>
            <div>
              <Label className="text-xs text-muted-foreground mb-1 block">Long description</Label>
              <Textarea rows={4} value={form.long_description} onChange={(e) => setForm({ ...form, long_description: e.target.value })} />
            </div>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <Switch checked={form.is_active} onCheckedChange={(v) => setForm({ ...form, is_active: v })} data-testid="service-active" />
              Active (show on website)
            </label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} data-testid="service-save">{busy ? "Saving…" : "Save"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
