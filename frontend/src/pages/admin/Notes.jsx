import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogTrigger } from "@/components/ui/dialog";
import { Plus, Trash2, Pencil, Pin, PinOff, StickyNote, Search, Tag } from "lucide-react";
import { toast } from "sonner";

const COLOR_SWATCHES = [
  { v: "yellow", cls: "bg-amber-100 border-amber-200" },
  { v: "blue", cls: "bg-sky-100 border-sky-200" },
  { v: "green", cls: "bg-emerald-100 border-emerald-200" },
  { v: "pink", cls: "bg-rose-100 border-rose-200" },
  { v: "purple", cls: "bg-violet-100 border-violet-200" },
  { v: "gray", cls: "bg-slate-100 border-slate-200" },
];
const colorCls = (v) => (COLOR_SWATCHES.find((c) => c.v === v) || COLOR_SWATCHES[0]).cls;
const EMPTY = { title: "", body: "", color: "yellow", tags: [], pinned: false };

export default function AdminNotes() {
  const [items, setItems] = useState([]);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [tagInput, setTagInput] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async (searchTerm) => {
    const params = searchTerm ? { q: searchTerm } : {};
    const { data } = await api.get("/notes", { params });
    setItems(data);
  };
  useEffect(() => { load(); }, []);
  useEffect(() => {
    const t = setTimeout(() => load(q.trim()), 300);
    return () => clearTimeout(t);
  }, [q]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.title.trim() && !form.body.trim()) { toast.error("Add a title or body"); return; }
    setBusy(true);
    try {
      const payload = { ...form, title: form.title.trim() || "Untitled" };
      if (editing) await api.put(`/notes/${editing.id}`, payload);
      else await api.post("/notes", payload);
      toast.success(editing ? "Note updated" : "Note saved");
      setOpen(false); setForm(EMPTY); setEditing(null); setTagInput("");
      load(q.trim());
    } catch (err) {
      toast.error(err.response?.data?.detail || "Save failed");
    } finally { setBusy(false); }
  };

  const togglePin = async (n) => {
    await api.put(`/notes/${n.id}`, { ...n, pinned: !n.pinned });
    load(q.trim());
  };

  const del = async (n) => {
    if (!(await confirmDelete("Notes", `Delete "${n.title || "Untitled"}"?`))) return;
    await api.delete(`/notes/${n.id}`);
    toast.success("Deleted");
    load(q.trim());
  };

  const startEdit = (n) => {
    setEditing(n);
    setForm({ title: n.title || "", body: n.body || "", color: n.color || "yellow", tags: n.tags || [], pinned: !!n.pinned });
    setOpen(true);
  };

  const addTag = () => {
    const t = tagInput.trim();
    if (!t) return;
    if (!form.tags.includes(t)) setForm({ ...form, tags: [...form.tags, t] });
    setTagInput("");
  };

  const removeTag = (t) => setForm({ ...form, tags: form.tags.filter((x) => x !== t) });

  const { pinned, others } = useMemo(() => {
    const p = items.filter((n) => n.pinned);
    const o = items.filter((n) => !n.pinned);
    return { pinned: p, others: o };
  }, [items]);

  const Card = ({ n }) => (
    <div className={`rounded-xl border p-4 flex flex-col gap-2 shadow-sm hover:shadow-md transition ${colorCls(n.color)}`} data-testid={`note-${n.id}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="font-semibold text-slate-900 truncate flex-1">{n.title || "Untitled"}</div>
        <button onClick={() => togglePin(n)} className="text-slate-600 hover:text-brand" data-testid={`pin-note-${n.id}`} aria-label={n.pinned ? "Unpin" : "Pin"}>
          {n.pinned ? <Pin size={14} fill="currentColor" /> : <PinOff size={14} />}
        </button>
      </div>
      {n.body && <p className="text-sm text-slate-800 whitespace-pre-wrap break-words line-clamp-6">{n.body}</p>}
      {n.tags?.length > 0 && (
        <div className="flex flex-wrap gap-1 mt-1">
          {n.tags.map((t) => (
            <span key={t} className="text-[10px] uppercase tracking-widest bg-white/70 text-slate-700 px-1.5 py-0.5 rounded border border-white">{t}</span>
          ))}
        </div>
      )}
      <div className="flex items-center justify-between mt-auto pt-2 text-[10px] text-slate-500">
        <span>{(n.updated_at || n.created_at || "").slice(0, 10)}</span>
        <div className="flex gap-0.5">
          <Button variant="ghost" size="sm" onClick={() => startEdit(n)} data-testid={`edit-note-${n.id}`}><Pencil size={13} /></Button>
          <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(n)} data-testid={`del-note-${n.id}`}><Trash2 size={13} className="text-red-600" /></Button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><StickyNote size={12} />Personal</div>
          <h1 className="font-display text-4xl leading-tight">Notes</h1>
          <p className="text-sm text-muted-foreground mt-1">Private sticky notes — pin, colour, tag and search. Only you can see these.</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search notes…" className="pl-8 w-56" data-testid="notes-search" />
          </div>
          <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) { setEditing(null); setForm(EMPTY); setTagInput(""); } }}>
            <DialogTrigger asChild>
              <Button onClick={() => { setEditing(null); setForm(EMPTY); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-note-btn"><Plus size={14} className="mr-1" />New note</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit note" : "New note"}</DialogTitle></DialogHeader>
              <form onSubmit={submit} className="space-y-3">
                <div><Label>Title</Label><Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Note title" data-testid="n-title" /></div>
                <div><Label>Body</Label><Textarea rows={6} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} placeholder="Write your note…" data-testid="n-body" /></div>
                <div>
                  <Label>Colour</Label>
                  <div className="flex gap-2 mt-1">
                    {COLOR_SWATCHES.map((c) => (
                      <button
                        key={c.v}
                        type="button"
                        onClick={() => setForm({ ...form, color: c.v })}
                        className={`w-8 h-8 rounded-md border-2 ${c.cls} ${form.color === c.v ? "ring-2 ring-brand ring-offset-1" : ""}`}
                        data-testid={`n-color-${c.v}`}
                        aria-label={c.v}
                      />
                    ))}
                  </div>
                </div>
                <div>
                  <Label>Tags</Label>
                  <div className="flex gap-2">
                    <Input value={tagInput} onChange={(e) => setTagInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addTag(); } }} placeholder="Add a tag and press Enter" data-testid="n-tag-input" />
                    <Button type="button" variant="outline" onClick={addTag} data-testid="n-add-tag"><Tag size={13} /></Button>
                  </div>
                  {form.tags.length > 0 && (
                    <div className="flex flex-wrap gap-1 mt-2">
                      {form.tags.map((t) => (
                        <span key={t} className="text-xs bg-brand-50 text-brand px-2 py-0.5 rounded flex items-center gap-1">
                          {t}
                          <button type="button" onClick={() => removeTag(t)} className="hover:text-red-600" aria-label={`Remove ${t}`}>×</button>
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={form.pinned} onChange={(e) => setForm({ ...form, pinned: e.target.checked })} data-testid="n-pin" />
                  Pin to top
                </label>
                <DialogFooter><Button type="submit" disabled={busy} data-testid="n-submit" className="bg-brand text-white hover:bg-brand-600">{busy ? "Saving…" : "Save note"}</Button></DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      {items.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-16 text-center text-muted-foreground">
          {q ? "No notes match your search." : <>No notes yet. Click <strong>New note</strong> to create one.</>}
        </div>
      ) : (
        <>
          {pinned.length > 0 && (
            <div className="space-y-2">
              <div className="text-[10px] uppercase tracking-[0.28em] text-muted-foreground flex items-center gap-1"><Pin size={11} />Pinned</div>
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                {pinned.map((n) => <Card key={n.id} n={n} />)}
              </div>
            </div>
          )}
          {others.length > 0 && (
            <div className="space-y-2">
              {pinned.length > 0 && <div className="text-[10px] uppercase tracking-[0.28em] text-muted-foreground">Others</div>}
              <div className="grid sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                {others.map((n) => <Card key={n.id} n={n} />)}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
