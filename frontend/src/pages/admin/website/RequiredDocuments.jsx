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
import { Plus, Pencil, Trash2, FileText, X } from "lucide-react";
import { toast } from "sonner";

const EMPTY = { title: "", description: "", category: "", items: [], is_active: true, display_order: 0 };

export default function RequiredDocuments({ canEdit }) {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [newItem, setNewItem] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try { const { data } = await api.get("/website/documents"); setItems(data || []); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); }, []);

  const openNew = () => { setEditing(null); setForm(EMPTY); setNewItem(""); setOpen(true); };
  const openEdit = (d) => { setEditing(d); setForm({ ...EMPTY, ...d, items: d.items || [] }); setNewItem(""); setOpen(true); };

  const addItem = () => {
    const v = newItem.trim();
    if (!v) return;
    setForm({ ...form, items: [...(form.items || []), v] });
    setNewItem("");
  };
  const removeItem = (idx) => setForm({ ...form, items: form.items.filter((_, i) => i !== idx) });

  const save = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) return toast.error("Title is required");
    setBusy(true);
    try {
      const payload = { ...form, display_order: Number(form.display_order) || 0 };
      if (editing) await api.patch(`/website/documents/${editing.id}`, payload);
      else await api.post("/website/documents", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (d) => {
    if (!(await confirmDelete("Required Documents", `Delete "${d.title}"?`))) return;
    try { await api.delete(`/website/documents/${d.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <div className="text-sm text-muted-foreground">{items.length} document checklist{items.length !== 1 && "s"}</div>
        {canEdit && <Button onClick={openNew} data-testid="docs-add-btn"><Plus size={16} className="mr-2" />Add Checklist</Button>}
      </div>

      <div className="grid md:grid-cols-2 gap-4">
        {items.map((d) => (
          <div key={d.id} className="rounded-xl border border-border bg-card p-5" data-testid={`doc-card-${d.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <FileText size={16} className="text-brand shrink-0" />
                  <div className="font-display text-lg">{d.title}</div>
                </div>
                {d.category && <Badge variant="outline" className="mt-1.5 text-[10px]">{d.category}</Badge>}
                {!d.is_active && <Badge variant="outline" className="ml-2 text-[10px]">Inactive</Badge>}
                {d.description && <p className="text-sm text-muted-foreground mt-2">{d.description}</p>}
                {d.items?.length > 0 && (
                  <ul className="mt-3 space-y-1 text-sm">
                    {d.items.map((it, i) => (
                      <li key={i} className="flex gap-2"><span className="text-brand">•</span><span>{it}</span></li>
                    ))}
                  </ul>
                )}
              </div>
              {canEdit && (
                <div className="flex gap-1 shrink-0">
                  <Button size="icon" variant="ghost" onClick={() => openEdit(d)} data-testid={`doc-edit-${d.id}`}><Pencil size={14} /></Button>
                  <Button data-perm="delete" size="icon" variant="ghost" onClick={() => del(d)} className="text-destructive" data-testid={`doc-del-${d.id}`}><Trash2 size={14} /></Button>
                </div>
              )}
            </div>
          </div>
        ))}
        {items.length === 0 && (
          <div className="col-span-full text-center py-16 text-muted-foreground border border-dashed rounded-xl">
            No document checklists yet.
          </div>
        )}
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-xl max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>{editing ? "Edit checklist" : "New checklist"}</DialogTitle></DialogHeader>
          <form onSubmit={save} className="space-y-3">
            <div>
              <Label className="text-xs text-muted-foreground mb-1 block">Title *</Label>
              <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required data-testid="doc-title" />
            </div>
            <div className="grid sm:grid-cols-2 gap-3">
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Category</Label>
                <Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="Home Loan / KYC / Registration" />
              </div>
              <div>
                <Label className="text-xs text-muted-foreground mb-1 block">Display order</Label>
                <Input type="number" value={form.display_order} onChange={(e) => setForm({ ...form, display_order: e.target.value })} />
              </div>
            </div>
            <div>
              <Label className="text-xs text-muted-foreground mb-1 block">Description</Label>
              <Textarea rows={2} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </div>
            <div>
              <Label className="text-xs text-muted-foreground mb-2 block">Checklist items</Label>
              <div className="flex gap-2 mb-2">
                <Input value={newItem} onChange={(e) => setNewItem(e.target.value)} placeholder="Aadhaar card copy" onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addItem())} data-testid="doc-item-input" />
                <Button type="button" onClick={addItem} data-testid="doc-item-add">Add</Button>
              </div>
              <div className="space-y-1 max-h-48 overflow-y-auto">
                {(form.items || []).map((it, i) => (
                  <div key={i} className="flex items-center justify-between gap-2 bg-muted/40 rounded px-3 py-1.5 text-sm">
                    <span>{it}</span>
                    <button type="button" onClick={() => removeItem(i)} className="text-muted-foreground hover:text-destructive"><X size={14} /></button>
                  </div>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2 text-sm cursor-pointer">
              <Switch checked={form.is_active} onCheckedChange={(v) => setForm({ ...form, is_active: v })} data-testid="doc-active" />
              Active
            </label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} data-testid="doc-save">{busy ? "Saving…" : "Save"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
