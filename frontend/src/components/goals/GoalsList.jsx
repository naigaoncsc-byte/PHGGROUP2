import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import DatePicker from "@/components/DatePicker";
import { Pencil, Trash2, History, Plus, Target } from "lucide-react";
import { toast } from "sonner";
import { fmtD, fmtDT } from "./GoalDashboard";

const EMPTY = { staff_ids: [], period: "daily", targets: { calls: 100, follow_ups: 50, site_visits: 10, bookings: 5 }, start_date: "", end_date: "", note: "" };

export function GoalFormDialog({ open, onClose, goal, meta, onSaved }) {
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!open) return;
    setForm(goal ? { staff_ids: [goal.staff_id], period: goal.period, targets: { ...EMPTY.targets, ...goal.targets }, start_date: goal.start_date, end_date: goal.end_date || "", note: goal.note || "" }
      : { ...EMPTY, staff_ids: meta.is_admin ? [] : [meta.me.id], start_date: meta.today_ist });
  }, [open, goal, meta]);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const toggle = (id) => set("staff_ids", form.staff_ids.includes(id) ? form.staff_ids.filter((x) => x !== id) : [...form.staff_ids, id]);
  const save = async () => {
    if (!form.staff_ids.length) { toast.error("Select at least one staff member"); return; }
    if (!form.start_date) { toast.error("Start date required"); return; }
    setBusy(true);
    try {
      if (goal) await api.put(`/goals/${goal.id}`, form); else await api.post("/goals", form);
      toast.success(goal ? "Goal updated" : `Goal set for ${form.staff_ids.length} staff`); onSaved(); onClose();
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto" data-testid="goal-form-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl">{goal ? "Edit goal" : "Set goals"}</DialogTitle><DialogDescription>Targets are per {form.period} period. All values are editable examples.</DialogDescription></DialogHeader>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="md:col-span-2">
            <Label className="text-xs">Staff member(s)</Label>
            {goal ? <div className="text-sm font-medium mt-1">{goal.staff_name}</div> : meta.is_admin ? (
              <div className="mt-1 rounded-md border border-border max-h-40 overflow-y-auto p-2 grid sm:grid-cols-2 gap-1" data-testid="goal-staff-list">
                <label className="flex items-center gap-2 text-xs px-1 py-1 font-medium col-span-full border-b border-border mb-1"><Checkbox checked={form.staff_ids.length === meta.staff.length} onCheckedChange={(v) => set("staff_ids", v ? meta.staff.map((s) => s.id) : [])} data-testid="goal-staff-all" />Select all ({meta.staff.length})</label>
                {meta.staff.map((s) => <label key={s.id} className="flex items-center gap-2 text-sm px-1 py-1 rounded hover:bg-muted cursor-pointer"><Checkbox checked={form.staff_ids.includes(s.id)} onCheckedChange={() => toggle(s.id)} data-testid={`goal-staff-${s.id}`} />{s.name} <span className="text-[10px] text-muted-foreground">{s.role.replace(/_/g, " ")}</span></label>)}
              </div>
            ) : <div className="text-sm font-medium mt-1">{meta.me.name} (you)</div>}
          </div>
          <div><Label className="text-xs">Period</Label>
            <Select value={form.period} onValueChange={(v) => set("period", v)}><SelectTrigger data-testid="goal-period"><SelectValue /></SelectTrigger>
              <SelectContent>{meta.periods.map((p) => <SelectItem key={p} value={p} className="capitalize">{p}</SelectItem>)}</SelectContent></Select></div>
          <div className="grid grid-cols-2 gap-2 md:col-span-2">
            {meta.metrics.map((m) => <div key={m.key}><Label className="text-xs">{m.label}</Label><Input type="number" min="0" value={form.targets[m.key]} onChange={(e) => set("targets", { ...form.targets, [m.key]: e.target.value })} data-testid={`goal-target-input-${m.key}`} /></div>)}
          </div>
          <div><Label className="text-xs">Start date</Label><DatePicker value={form.start_date} onChange={(v) => set("start_date", v)} testid="goal-start" /></div>
          <div><Label className="text-xs">End date (optional)</Label><DatePicker value={form.end_date} onChange={(v) => set("end_date", v)} testid="goal-end" /></div>
          <div className="md:col-span-2"><Label className="text-xs">Note (optional)</Label><Textarea rows={2} value={form.note} onChange={(e) => set("note", e.target.value)} data-testid="goal-note" /></div>
        </div>
        <DialogFooter className="gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={save} disabled={busy} className="bg-brand hover:bg-brand-600 text-white" data-testid="goal-submit">{busy ? "Saving…" : goal ? "Save changes" : "Set goals"}</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export function GoalsList({ meta }) {
  const [items, setItems] = useState([]);
  const [staff, setStaff] = useState("all");
  const [period, setPeriod] = useState("all");
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [hist, setHist] = useState(null);
  const load = () => api.get("/goals", { params: { staff_id: staff, period } }).then((r) => setItems(r.data.items || [])).catch(() => setItems([]));
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [staff, period]);
  const del = async (g) => { if (!(await confirmDelete("Goals & Targets", "Delete this goal?"))) return; try { await api.delete(`/goals/${g.id}`); toast.success("Deleted"); load(); } catch (e) { toast.error(e.response?.data?.detail || "Failed"); } };
  return (
    <div className="space-y-3" data-testid="goals-list">
      <div className="flex flex-wrap items-center gap-2">
        {meta.is_admin && <Select value={staff} onValueChange={setStaff}><SelectTrigger className="h-9 w-48" data-testid="goals-filter-staff"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="all">All staff</SelectItem>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent></Select>}
        <Select value={period} onValueChange={setPeriod}><SelectTrigger className="h-9 w-36" data-testid="goals-filter-period"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="all">All periods</SelectItem>{meta.periods.map((p) => <SelectItem key={p} value={p} className="capitalize">{p}</SelectItem>)}</SelectContent></Select>
        <Button size="sm" className="ml-auto bg-brand hover:bg-brand-600 text-white" onClick={() => { setEditing(null); setFormOpen(true); }} data-testid="set-goal-btn"><Plus size={14} className="mr-1" />Set goals</Button>
      </div>
      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[860px]" data-testid="goals-table">
          <thead className="bg-muted/50 text-[11px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-3 py-3">Staff</th><th className="text-left px-3 py-3">Period</th>{meta.metrics.map((m) => <th key={m.key} className="text-right px-3 py-3">{m.label.replace("Completed ", "").replace("Confirmed ", "")}</th>)}<th className="text-left px-3 py-3">Valid</th><th className="text-left px-3 py-3">Note</th><th className="text-right px-3 py-3">Actions</th></tr></thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={9} className="text-center py-12 text-muted-foreground" data-testid="goals-empty">No goals yet. Click “Set goals”.</td></tr>}
            {items.map((g) => (
              <tr key={g.id} className="border-t border-border hover:bg-muted/30" data-testid={`goal-row-${g.id}`}>
                <td className="px-3 py-2 font-medium">{g.staff_name}</td>
                <td className="px-3 py-2 capitalize"><span className="text-[10px] uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{g.period}</span></td>
                {meta.metrics.map((m) => <td key={m.key} className="px-3 py-2 text-right font-display text-lg">{g.targets?.[m.key] ?? 0}</td>)}
                <td className="px-3 py-2 text-xs">{fmtD(g.start_date)}{g.end_date ? ` → ${fmtD(g.end_date)}` : " → open"}</td>
                <td className="px-3 py-2 text-xs text-muted-foreground max-w-[200px] truncate" title={g.note}>{g.note || "—"}</td>
                <td className="px-3 py-2"><div className="flex justify-end gap-0.5">
                  <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => { setEditing(g); setFormOpen(true); }} data-testid={`goal-edit-${g.id}`}><Pencil size={13} /></Button>
                  <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setHist(g)} data-testid={`goal-history-${g.id}`}><History size={13} /></Button>
                  <Button data-perm="delete" size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => del(g)} data-testid={`goal-delete-${g.id}`}><Trash2 size={13} /></Button>
                </div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <GoalFormDialog open={formOpen} onClose={() => setFormOpen(false)} goal={editing} meta={meta} onSaved={load} />
      <Dialog open={!!hist} onOpenChange={(o) => !o && setHist(null)}>
        <DialogContent className="max-w-lg" data-testid="goal-history-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl flex items-center gap-2"><Target size={16} className="text-brand" />Goal change history</DialogTitle><DialogDescription>{hist?.staff_name} · {hist?.period}</DialogDescription></DialogHeader>
          <ol className="space-y-3 max-h-[60vh] overflow-y-auto">
            {[...(hist?.history || [])].reverse().map((h, i) => (
              <li key={i} className="rounded-md border border-border p-2.5 text-xs" data-testid={`goal-history-item-${i}`}>
                <div className="font-medium capitalize">{h.action} <span className="text-muted-foreground font-normal">· {h.by_name} · {fmtDT(h.at)} IST</span></div>
                <div className="mt-1 flex flex-wrap gap-x-3 text-muted-foreground">{meta.metrics.map((m) => <span key={m.key}>{m.label.split(" ").pop()}: <b className="text-foreground">{h.targets?.[m.key] ?? 0}</b>{h.previous_targets && h.previous_targets[m.key] !== h.targets?.[m.key] ? <span className="line-through ml-1">{h.previous_targets[m.key] ?? 0}</span> : null}</span>)}</div>
                <div className="text-muted-foreground mt-1">{fmtD(h.start_date)}{h.end_date ? ` → ${fmtD(h.end_date)}` : " → open"}{h.note ? ` · “${h.note}”` : ""}</div>
              </li>
            ))}
          </ol>
        </DialogContent>
      </Dialog>
    </div>
  );
}
