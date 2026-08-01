import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Plus, Trash2, Pencil, ListChecks, Flag, CalendarClock, User } from "lucide-react";
import { toast, Toaster } from "sonner";
import DatePicker from "@/components/DatePicker";

const EMPTY = { title: "", description: "", due_date: "", priority: "medium", status: "open", assigned_to: "" };
const PRIORITIES = [
  { v: "low", label: "Low", cls: "bg-sky-100 text-sky-700 border-sky-200" },
  { v: "medium", label: "Medium", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  { v: "high", label: "High", cls: "bg-red-100 text-red-700 border-red-200" },
];
const STATUSES = [
  { v: "open", label: "Open" },
  { v: "in_progress", label: "In progress" },
  { v: "done", label: "Done" },
];

export default function AdminTasks() {
  const [items, setItems] = useState([]);
  const [filter, setFilter] = useState("all");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const params = filter !== "all" ? { status: filter } : {};
    const { data } = await api.get("/tasks", { params });
    setItems(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [filter]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.title.trim()) { toast.error("Title required"); return; }
    setBusy(true);
    try {
      if (editing) await api.put(`/tasks/${editing.id}`, form);
      else await api.post("/tasks", form);
      toast.success(editing ? "Task updated" : "Task created");
      setOpen(false); setForm(EMPTY); setEditing(null);
      load();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Save failed");
    } finally { setBusy(false); }
  };

  const toggleDone = async (t) => {
    await api.patch(`/tasks/${t.id}/toggle`);
    load();
  };

  const del = async (t) => {
    if (!window.confirm(`Delete task "${t.title}"?`)) return;
    await api.delete(`/tasks/${t.id}`);
    toast.success("Deleted");
    load();
  };

  const startEdit = (t) => { setEditing(t); setForm({ ...EMPTY, ...t }); setOpen(true); };
  const priorityMeta = (v) => PRIORITIES.find(p => p.v === v) || PRIORITIES[1];

  return (
    <div className="space-y-6">
      <Toaster richColors position="top-right" />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><ListChecks size={12} />Productivity</div>
          <h1 className="font-display text-4xl leading-tight">Tasks</h1>
          <p className="text-sm text-muted-foreground mt-1">Team tasks with priorities, due dates and assignees.</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Select value={filter} onValueChange={setFilter}>
            <SelectTrigger className="w-40" data-testid="tasks-filter"><SelectValue placeholder="All" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              {STATUSES.map(s => <SelectItem key={s.v} value={s.v}>{s.label}</SelectItem>)}
            </SelectContent>
          </Select>
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button onClick={() => { setEditing(null); setForm(EMPTY); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-task-btn"><Plus size={14} className="mr-1" />New task</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit task" : "New task"}</DialogTitle></DialogHeader>
              <form onSubmit={submit} className="space-y-3">
                <div><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="t-title" /></div>
                <div><Label>Description</Label><Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
                <div className="grid grid-cols-2 gap-3">
                  <div><Label>Due date</Label><DatePicker value={form.due_date} onChange={(v) => setForm({ ...form, due_date: v })} testid="t-due" /></div>
                  <div>
                    <Label>Priority</Label>
                    <Select value={form.priority} onValueChange={(v) => setForm({ ...form, priority: v })}>
                      <SelectTrigger data-testid="t-priority"><SelectValue /></SelectTrigger>
                      <SelectContent>{PRIORITIES.map(p => <SelectItem key={p.v} value={p.v}>{p.label}</SelectItem>)}</SelectContent>
                    </Select>
                  </div>
                </div>
                <div>
                  <Label>Status</Label>
                  <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                    <SelectTrigger data-testid="t-status"><SelectValue /></SelectTrigger>
                    <SelectContent>{STATUSES.map(s => <SelectItem key={s.v} value={s.v}>{s.label}</SelectItem>)}</SelectContent>
                  </Select>
                </div>
                <DialogFooter><Button type="submit" disabled={busy} data-testid="t-submit" className="bg-brand text-white hover:bg-brand-600">{busy ? "Saving…" : "Save"}</Button></DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card p-4 md:p-6">
        {items.length === 0 ? (
          <div className="text-center py-16 text-muted-foreground">No tasks yet. Click <strong>New task</strong> to add one.</div>
        ) : (
          <div className="space-y-2">
            {items.map((t) => {
              const p = priorityMeta(t.priority);
              return (
                <div key={t.id} className={`rounded-lg border p-3 flex items-center gap-3 ${t.status === "done" ? "opacity-60 bg-muted/30" : ""} ${t.is_overdue ? "border-red-300 bg-red-50/50" : "border-border"}`} data-testid={`task-${t.id}`}>
                  <Checkbox checked={t.status === "done"} onCheckedChange={() => toggleDone(t)} data-testid={`task-toggle-${t.id}`} />
                  <div className="flex-1 min-w-0">
                    <div className={`font-medium ${t.status === "done" ? "line-through" : ""} truncate`}>{t.title}</div>
                    {t.description && <div className="text-xs text-muted-foreground truncate">{t.description}</div>}
                    <div className="flex flex-wrap items-center gap-2 mt-1">
                      <span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded ${p.cls}`}><Flag size={9} className="inline mr-0.5" />{p.label}</span>
                      {t.due_date && <span className="text-[10px] text-muted-foreground flex items-center gap-1"><CalendarClock size={10} />{t.due_date}</span>}
                      {t.assigned_to_name && <span className="text-[10px] text-muted-foreground flex items-center gap-1"><User size={10} />{t.assigned_to_name}</span>}
                      {t.is_overdue && <span className="text-[10px] uppercase tracking-widest text-red-600 font-semibold">Overdue</span>}
                    </div>
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => startEdit(t)} data-testid={`edit-task-${t.id}`}><Pencil size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => del(t)} data-testid={`del-task-${t.id}`}><Trash2 size={14} className="text-destructive" /></Button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
