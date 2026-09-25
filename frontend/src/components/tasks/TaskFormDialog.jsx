import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import DatePicker from "@/components/DatePicker";
import { toast } from "sonner";
import { PRIORITIES, PRIORITY_META, OPEN_STATUSES, STATUS_META, EMPTY_TASK, toPayload } from "./taskMeta";

export function TaskFormDialog({ open, onClose, task, meta, onSaved }) {
  const [form, setForm] = useState(EMPTY_TASK);
  const [busy, setBusy] = useState(false);
  const [related, setRelated] = useState([]);
  const [relQ, setRelQ] = useState("");
  const [newCat, setNewCat] = useState("");
  const [cats, setCats] = useState(meta.categories || []);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  useEffect(() => {
    if (!open) return;
    setForm(task ? toPayload(task) : { ...EMPTY_TASK, assigned_to: meta.me.id, assigned_to_name: meta.me.name });
    setRelQ(task?.related_name || ""); setRelated([]); setCats(meta.categories || []);
  }, [open, task, meta]);

  useEffect(() => {
    if (!open || form.related_type === "none") { setRelated([]); return; }
    const h = setTimeout(() => {
      api.get("/tasks/related-search", { params: { type: form.related_type, q: relQ } }).then((r) => setRelated(r.data.items || [])).catch(() => setRelated([]));
    }, 250);
    return () => clearTimeout(h);
  }, [relQ, form.related_type, open]);

  const addCategory = async () => {
    const name = newCat.trim();
    if (!name) return;
    try {
      await api.post("/todo-categories", { name });
      setCats((c) => (c.includes(name) ? c : [...c, name])); set("category", name); setNewCat("");
    } catch (e) { toast.error(e.response?.data?.detail || "Could not add category"); }
  };

  const save = async () => {
    if (!form.title.trim()) { toast.error("Task title is required"); return; }
    setBusy(true);
    try {
      const staff = meta.staff.find((s) => s.id === form.assigned_to);
      const payload = { ...form, assigned_to_name: staff?.name || form.assigned_to_name };
      const r = task ? await api.put(`/tasks/${task.id}`, payload) : await api.post("/tasks", payload);
      toast.success(task ? "Task updated" : "Task added");
      onSaved(r.data); onClose();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto" data-testid="task-form-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{task ? "Edit Task" : "Add Task"}</DialogTitle>
          <DialogDescription>Dates & times are in IST (Asia/Kolkata).</DialogDescription>
        </DialogHeader>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2">
            <Label>Task title *</Label>
            <Input value={form.title} onChange={(e) => set("title", e.target.value)} placeholder="e.g. Collect quotation payment from Jo" data-testid="task-title-input" />
          </div>
          <div className="md:col-span-2">
            <Label>Detailed description</Label>
            <Textarea rows={3} value={form.description} onChange={(e) => set("description", e.target.value)} placeholder="What exactly needs to be done…" data-testid="task-description-input" />
          </div>
          <div>
            <Label>Category / Project</Label>
            <Select value={form.category} onValueChange={(v) => set("category", v)}>
              <SelectTrigger data-testid="task-category-select"><SelectValue /></SelectTrigger>
              <SelectContent>{cats.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
            </Select>
            <div className="flex gap-2 mt-2">
              <Input value={newCat} onChange={(e) => setNewCat(e.target.value)} placeholder="New category…" className="h-8 text-xs" data-testid="task-new-category-input" />
              <Button type="button" size="sm" variant="outline" className="h-8" onClick={addCategory} data-testid="task-add-category-btn">Add</Button>
            </div>
          </div>
          <div>
            <Label>Priority</Label>
            <Select value={form.priority} onValueChange={(v) => set("priority", v)}>
              <SelectTrigger data-testid="task-priority-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                {PRIORITIES.map((p) => <SelectItem key={p} value={p}><span className="inline-flex items-center gap-2"><span className={`w-2.5 h-2.5 rounded-full ${PRIORITY_META[p].dot}`} />{PRIORITY_META[p].label}</span></SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label>Due date</Label>
            <DatePicker value={form.due_date} onChange={(v) => set("due_date", v)} testid="task-due-date" className="w-full" />
          </div>
          <div>
            <Label>Due time (IST)</Label>
            <Input type="time" value={form.due_time} onChange={(e) => set("due_time", e.target.value)} data-testid="task-due-time-input" />
          </div>
          <div>
            <Label>Status</Label>
            <Select value={form.status} onValueChange={(v) => set("status", v)}>
              <SelectTrigger data-testid="task-status-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                {OPEN_STATUSES.map((s) => <SelectItem key={s} value={s}>{STATUS_META[s].label}</SelectItem>)}
                {task && <SelectItem value="completed">Completed</SelectItem>}
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label>Assign to (Delegate)</Label>
            <Select value={form.assigned_to} onValueChange={(v) => set("assigned_to", v)} disabled={!meta.can_manage}>
              <SelectTrigger data-testid="task-assignee-select"><SelectValue placeholder="Staff member" /></SelectTrigger>
              <SelectContent>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name} <span className="text-muted-foreground text-xs">· {s.role.replace(/_/g, " ")}</span></SelectItem>)}</SelectContent>
            </Select>
            {!meta.can_manage && <p className="text-[11px] text-muted-foreground mt-1">Only managers can assign to others.</p>}
          </div>
          <div>
            <Label>Related to (optional)</Label>
            <Select value={form.related_type} onValueChange={(v) => { set("related_type", v); set("related_id", ""); set("related_name", ""); setRelQ(""); }}>
              <SelectTrigger data-testid="task-related-type-select"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="none">None</SelectItem>
                <SelectItem value="lead">Lead</SelectItem>
                <SelectItem value="customer">Customer</SelectItem>
                <SelectItem value="property">Property</SelectItem>
              </SelectContent>
            </Select>
          </div>
          {form.related_type !== "none" && (
            <div className="relative">
              <Label>Search {form.related_type}</Label>
              <Input value={relQ} onChange={(e) => { setRelQ(e.target.value); set("related_id", ""); set("related_name", e.target.value); }} placeholder="Type a name / phone…" data-testid="task-related-search-input" />
              {related.length > 0 && !form.related_id && (
                <div className="absolute z-20 mt-1 w-full rounded-md border border-border bg-popover shadow-lg max-h-44 overflow-y-auto">
                  {related.map((r) => (
                    <button key={r.id} type="button" className="w-full text-left px-3 py-2 text-sm hover:bg-muted" onClick={() => { set("related_id", r.id); set("related_name", r.name); setRelQ(r.name); setRelated([]); }} data-testid={`task-related-option-${r.id}`}>{r.name}</button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
        <DialogFooter className="gap-2">
          <Button variant="outline" onClick={onClose} data-testid="task-form-cancel-btn">Cancel</Button>
          <Button onClick={save} disabled={busy} className="bg-brand hover:bg-brand-600 text-white" data-testid="task-form-save-btn">{busy ? "Saving…" : task ? "Save changes" : "Add Task"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
