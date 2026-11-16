import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { confirmDelete } from "@/lib/confirmDelete";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { CheckCircle2, Circle, Plus, Trash2, Flame, Download, Pencil, ShieldAlert } from "lucide-react";

const today = () => new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Kolkata" })).toISOString().slice(0, 10);

function HabitRow({ h, perms, onLog, onEdit, onDelete }) {
  const [val, setVal] = useState(h.today?.value ?? 0);
  useEffect(() => setVal(h.today?.value ?? 0), [h.today?.value]);
  const pct = h.target ? Math.min(100, Math.round((val * 100) / h.target)) : h.completed ? 100 : 0;
  return (
    <div className={`rounded-xl border p-3 flex flex-col sm:flex-row sm:items-center gap-3 ${h.completed ? "border-emerald-300 bg-emerald-50/40" : "border-border bg-card"}`} data-testid={`habit-row-${h.id}`}>
      <button type="button" disabled={!perms.complete || !!h.target} onClick={() => onLog(h, { done: !h.completed })} className="shrink-0 text-emerald-600 disabled:opacity-60" data-testid={`habit-tick-${h.id}`}>
        {h.completed ? <CheckCircle2 size={26} /> : <Circle size={26} className="text-muted-foreground" />}
      </button>
      <div className="flex-1 min-w-0">
        <div className="font-medium truncate">{h.title} {h.type === "company" && <span className="ml-1 rounded-full bg-brand/10 text-brand px-2 py-0.5 text-[10px] uppercase tracking-wider">Company</span>}</div>
        <div className="text-xs text-muted-foreground">{h.target ? `${val} / ${h.target} ${h.unit || ""}` : h.completed ? "Done today" : "Not done yet"}{h.description ? ` · ${h.description}` : ""}</div>
        <div className="h-1.5 rounded-full bg-muted mt-1.5 overflow-hidden"><div className="h-full bg-emerald-500 transition-[width]" style={{ width: `${pct}%` }} /></div>
      </div>
      {h.target && perms.complete && (
        <form className="flex items-center gap-1" onSubmit={(e) => { e.preventDefault(); onLog(h, { value: Number(val) }); }}>
          <Input type="number" min={0} value={val} onChange={(e) => setVal(e.target.value)} className="h-8 w-20" data-testid={`habit-count-${h.id}`} />
          <Button type="submit" size="sm" className="h-8" data-testid={`habit-log-${h.id}`}>Log</Button>
        </form>
      )}
      <div className="flex items-center gap-1">
        {(perms.edit || perms.edit_assigned) && <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => onEdit(h)} data-testid={`habit-edit-${h.id}`}><Pencil size={14} /></Button>}
        <Button data-perm="delete" size="icon" variant="ghost" className="h-8 w-8 text-red-600" onClick={() => onDelete(h)} data-testid={`habit-delete-${h.id}`}><Trash2 size={14} /></Button>
      </div>
    </div>
  );
}

function HabitForm({ open, onClose, initial, perms, staff, onSaved }) {
  const blank = { title: "", description: "", target: "", unit: "", type: "personal", assigned_to: [] };
  const [f, setF] = useState(blank);
  useEffect(() => { setF(initial ? { ...blank, ...initial, target: initial.target ?? "" } : blank); }, [initial, open]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    try {
      const body = { ...f, target: f.target === "" ? null : Number(f.target) };
      if (initial?.id) await api.put(`/habits/${initial.id}`, body); else await api.post("/habits", body);
      toast.success(initial?.id ? "Habit updated" : "Habit created"); onSaved(); onClose();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent data-testid="habit-form">
        <DialogHeader><DialogTitle className="font-display text-2xl">{initial?.id ? "Edit habit" : "New habit"}</DialogTitle><DialogDescription>Daily habit — simple tick, or a count towards a target.</DialogDescription></DialogHeader>
        <div className="space-y-3">
          <Input placeholder="Habit title (e.g. 30 calls)" value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} data-testid="habit-title" />
          <Input placeholder="Description (optional)" value={f.description || ""} onChange={(e) => setF({ ...f, description: e.target.value })} data-testid="habit-desc" />
          <div className="grid grid-cols-2 gap-2">
            <Input type="number" min={1} placeholder="Daily target (blank = tick)" value={f.target} onChange={(e) => setF({ ...f, target: e.target.value })} data-testid="habit-target" />
            <Input placeholder="Unit (calls, visits…)" value={f.unit || ""} onChange={(e) => setF({ ...f, unit: e.target.value })} data-testid="habit-unit" />
          </div>
          {perms.create_company && !initial?.id && (
            <select value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} className="h-9 w-full rounded-md border border-border bg-background px-2 text-sm" data-testid="habit-type">
              <option value="personal">Personal habit (mine)</option><option value="company">Company habit (assigned to employees)</option>
            </select>
          )}
          {f.type === "company" && perms.assign && (
            <div className="max-h-40 overflow-y-auto rounded-md border border-border p-2 space-y-1" data-testid="habit-assignees">
              {staff.map((s) => (
                <label key={s.id} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.assigned_to.includes(s.id)} onChange={(e) => setF({ ...f, assigned_to: e.target.checked ? [...f.assigned_to, s.id] : f.assigned_to.filter((x) => x !== s.id) })} data-testid={`habit-assign-${s.id}`} />{s.name} <span className="text-xs text-muted-foreground">{s.role}</span></label>
              ))}
            </div>
          )}
          <Button onClick={save} disabled={!f.title.trim()} className="w-full" data-testid="habit-save">Save</Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function Habits() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [perms, setPerms] = useState(null);
  const [tab, setTab] = useState("today");
  const [staff, setStaff] = useState([]);
  const [staffId, setStaffId] = useState("");
  const [form, setForm] = useState(null);
  const [hist, setHist] = useState([]);
  const [report, setReport] = useState(null);
  const [period, setPeriod] = useState("daily");
  const [forbidden, setForbidden] = useState(false);

  const load = () => api.get("/habits", { params: { staff_id: staffId || undefined } }).then((r) => { setData(r.data); setPerms(r.data.permissions); }).catch((e) => { if (e.response?.status === 403) setForbidden(true); });
  useEffect(() => { load(); }, [staffId]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { api.get("/chat/contacts").then((r) => setStaff(r.data)).catch(() => {}); }, []);
  useEffect(() => {
    if (tab === "history") api.get("/habits/history", { params: { staff_id: staffId || undefined } }).then((r) => setHist(r.data.items)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
    if (tab === "reports") api.get("/habits/report", { params: { period, staff_id: staffId || undefined } }).then((r) => setReport(r.data)).catch((e) => { setReport(null); toast.error(formatApiError(e.response?.data?.detail)); });
  }, [tab, period, staffId]);

  const log = async (h, body) => {
    try { const { data: r } = await api.post(`/habits/${h.id}/log`, { ...body, staff_id: staffId || undefined }); toast.success(r.completed ? `Done! Streak ${r.streak} day(s)` : "Progress saved"); load(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  const del = async (h) => { if (!(await confirmDelete("Habit Tracker", `Delete habit "${h.title}" and its history?`))) return; try { await api.delete(`/habits/${h.id}`); toast.success("Habit deleted"); load(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  const delLog = async (l) => { if (!(await confirmDelete("Habit History", `Delete history record for "${l.habit_title}" on ${l.date}?`))) return; try { await api.delete(`/habits/logs/${l.id}`); toast.success("Record deleted"); setHist((p) => p.filter((x) => x.id !== l.id)); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };

  if (forbidden) return <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto" data-testid="habits-forbidden"><ShieldAlert className="mx-auto text-destructive mb-3" size={28} /><div className="font-display text-2xl">No access</div><p className="text-muted-foreground mt-2">Your administrator has not enabled the Habit Tracker for you.</p></div>;
  if (!data || !perms) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const canTeam = perms.team_history || ["super_admin", "admin"].includes(user?.role);
  const canReport = perms.report_daily || perms.report_weekly || perms.report_monthly;
  return (
    <div className="space-y-5" data-testid="habits-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand">Daily discipline</div><h1 className="font-display text-4xl leading-tight">Habit Tracker</h1><p className="text-sm text-muted-foreground">{data.date} · {data.done}/{data.total} done</p></div>
        <div className="flex items-center gap-2">
          {canTeam && <select value={staffId} onChange={(e) => setStaffId(e.target.value)} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="habits-staff"><option value="">My habits</option>{staff.filter((s) => s.id !== user?.id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>}
          {(perms.create || perms.create_company) && <Button onClick={() => setForm({})} data-testid="habit-new"><Plus size={14} className="mr-1" />New habit</Button>}
        </div>
      </div>
      <div className="flex gap-1 border-b border-border">
        {[["today", "Today"], perms.own_history || canTeam ? ["history", "History"] : null, canReport ? ["reports", "Reports"] : null].filter(Boolean).map(([k, l]) => <button key={k} type="button" onClick={() => setTab(k)} className={`px-3 py-2 text-sm border-b-2 -mb-px ${tab === k ? "border-brand text-brand" : "border-transparent text-muted-foreground"}`} data-testid={`habits-tab-${k}`}>{l}</button>)}
      </div>
      {tab === "today" && <div className="space-y-2">{data.items.length === 0 && <div className="text-sm text-muted-foreground py-8 text-center">No habits yet.</div>}{data.items.map((h) => <HabitRow key={h.id} h={h} perms={perms} onLog={log} onEdit={(x) => setForm(x)} onDelete={del} />)}</div>}
      {tab === "history" && (
        <div className="rounded-xl border border-border bg-card divide-y divide-border" data-testid="habits-history">
          {hist.length === 0 && <div className="text-sm text-muted-foreground py-8 text-center">No history in the last 30 days.</div>}
          {hist.map((l) => <div key={l.id} className="flex items-center justify-between px-3 py-2 text-sm" data-testid={`habit-hist-${l.id}`}><div><span className="font-medium">{l.habit_title}</span> <span className="text-muted-foreground">· {l.date}{l.target ? ` · ${l.value}/${l.target} ${l.unit}` : ""}{l.note ? ` · ${l.note}` : ""}</span></div><div className="flex items-center gap-2">{l.completed ? <span className="text-emerald-600 inline-flex items-center gap-1 text-xs"><CheckCircle2 size={13} />Done</span> : <span className="text-amber-600 text-xs">Partial</span>}<Button data-perm="delete" size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => delLog(l)} data-testid={`habit-hist-delete-${l.id}`}><Trash2 size={13} /></Button></div></div>)}
        </div>
      )}
      {tab === "reports" && (
        <div className="space-y-3" data-testid="habits-reports">
          <div className="flex flex-wrap items-center gap-2">
            {["daily", "weekly", "monthly"].filter((p) => perms[`report_${p}`]).map((p) => <Button key={p} size="sm" variant={period === p ? "default" : "outline"} onClick={() => setPeriod(p)} data-testid={`habits-period-${p}`}>{p}</Button>)}
            {perms.export && <Button size="sm" variant="outline" asChild data-testid="habits-export"><a href={`${process.env.REACT_APP_BACKEND_URL}/api/habits/report/export.xlsx?period=${period}${staffId ? `&staff_id=${staffId}` : ""}`}><Download size={14} className="mr-1" />Export Excel</a></Button>}
            {report && <span className="text-xs text-muted-foreground">{report.from} → {report.to} · avg {report.summary.avg_pct}%</span>}
          </div>
          <div className="overflow-x-auto rounded-xl border border-border bg-card"><table className="w-full text-sm"><thead className="bg-muted/50 text-xs uppercase tracking-wider text-muted-foreground"><tr><th className="text-left px-3 py-2">Employee</th><th className="text-left px-3 py-2">Habit</th><th className="text-right px-3 py-2">Done / days</th><th className="text-right px-3 py-2">%</th><th className="text-right px-3 py-2">Logged</th>{period === "daily" && <th className="text-right px-3 py-2">Streak</th>}</tr></thead>
            <tbody>{(report?.rows || []).map((r, i) => <tr key={i} className="border-t border-border" data-testid={`habit-report-row-${i}`}><td className="px-3 py-2">{r.staff}</td><td className="px-3 py-2">{r.habit}{r.type === "company" ? " ·C" : ""}</td><td className="px-3 py-2 text-right">{r.done_days}/{r.days}</td><td className="px-3 py-2 text-right font-medium">{r.pct}%</td><td className="px-3 py-2 text-right">{r.total_value}{r.unit ? ` ${r.unit}` : ""}</td>{period === "daily" && <td className="px-3 py-2 text-right"><span className="inline-flex items-center gap-1"><Flame size={12} className="text-orange-500" />{r.streak}</span></td>}</tr>)}</tbody></table>
            {report && report.rows.length === 0 && <div className="text-sm text-muted-foreground py-8 text-center">No data for this period.</div>}</div>
        </div>
      )}
      <HabitForm open={form !== null} onClose={() => setForm(null)} initial={form} perms={perms} staff={staff} onSaved={load} />
    </div>
  );
}
