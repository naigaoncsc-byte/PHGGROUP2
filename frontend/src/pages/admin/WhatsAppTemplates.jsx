import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Plus, Pencil, Trash2, MessageCircle, Info } from "lucide-react";
import { toast } from "sonner";

const EMPTY = { name: "", category: "custom", message: "" };
const CATEGORY_LABEL = {
  follow_up: "Follow-up", welcome: "Welcome", site_visit: "Site visit",
  offer: "New listing", feedback: "Feedback", custom: "Custom",
};
const PLACEHOLDERS = ["{name}", "{phone}", "{interest}", "{follow_up_date}", "{budget}", "{agent_name}", "{city}"];

export default function WhatsAppTemplates() {
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try { const { data } = await api.get("/whatsapp/templates"); setItems(data); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); }, []);

  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      if (editing) await api.put(`/whatsapp/templates/${editing.id}`, form);
      else await api.post("/whatsapp/templates", form);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const del = async (t) => {
    if (!(await confirmDelete("WhatsApp Templates", `Delete template "${t.name}"?`))) return;
    try { await api.delete(`/whatsapp/templates/${t.id}`); toast.success("Deleted"); load(); }
    catch { toast.error("Delete failed"); }
  };

  const insertPlaceholder = (p) => {
    setForm((f) => ({ ...f, message: (f.message || "") + p }));
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><MessageCircle size={12} /> Messaging</div>
          <h1 className="font-display text-4xl leading-tight">WhatsApp Templates</h1>
          <p className="text-sm text-muted-foreground mt-1">Save your best-performing messages once, send them in one click from Leads and the Follow-up panel.</p>
        </div>
        <Button onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-template-btn">
          <Plus size={14} className="mr-1" />New template
        </Button>
      </div>

      <div className="rounded-lg border border-border bg-brand-50 p-4 text-sm text-brand flex gap-3">
        <Info size={16} className="mt-0.5 shrink-0" />
        <div>
          Available placeholders — {PLACEHOLDERS.map((p, i) => (<code key={p} className="mx-0.5 px-1.5 py-0.5 bg-white rounded text-brand text-xs">{p}</code>))} — are auto-replaced with each lead&apos;s details when the message is sent.
        </div>
      </div>

      {items.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-16 text-center text-muted-foreground">
          <MessageCircle className="mx-auto mb-3" size={28} />
          No templates yet. Click <b>New template</b> to write your first one.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {items.map((t) => (
            <div key={t.id} className="rounded-xl border border-border bg-card p-5 flex flex-col" data-testid={`template-card-${t.id}`}>
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="font-display text-xl leading-tight">{t.name}</div>
                  <Badge variant="secondary" className="mt-1 text-[10px] uppercase tracking-widest">{CATEGORY_LABEL[t.category] || t.category}</Badge>
                </div>
                <div className="shrink-0">
                  <Button variant="ghost" size="sm" onClick={() => { setEditing(t); setForm({ name: t.name, category: t.category, message: t.message }); setOpen(true); }} data-testid={`edit-tpl-${t.id}`}><Pencil size={14} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(t)} data-testid={`del-tpl-${t.id}`}><Trash2 size={14} className="text-destructive" /></Button>
                </div>
              </div>
              <div className="mt-3 text-sm text-foreground/85 whitespace-pre-line line-clamp-6 rounded-md bg-muted/40 p-3 border border-border/60">{t.message}</div>
            </div>
          ))}
        </div>
      )}

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit template" : "New template"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-4" data-testid="template-form">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Template name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Follow-up reminder" data-testid="t-name" /></div>
              <div><Label>Category</Label>
                <Select value={form.category} onValueChange={(v) => setForm({ ...form, category: v })}>
                  <SelectTrigger data-testid="t-category"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {Object.entries(CATEGORY_LABEL).map(([k, l]) => <SelectItem key={k} value={k}>{l}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div>
              <Label>Message</Label>
              <Textarea rows={8} required value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} placeholder="Hi {name}, following up on our chat about {interest}…" data-testid="t-message" />
              <div className="mt-2 flex flex-wrap gap-1.5">
                <span className="text-[11px] text-muted-foreground mr-1 self-center">Insert:</span>
                {PLACEHOLDERS.map((p) => (
                  <button type="button" key={p} onClick={() => insertPlaceholder(p)} className="text-[11px] px-2 py-0.5 rounded bg-brand-50 text-brand hover:bg-brand-100">{p}</button>
                ))}
              </div>
            </div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="t-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
