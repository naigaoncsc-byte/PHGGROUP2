import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { Plus, Trash2, CheckCircle2, Pencil, LayoutDashboard, ListTodo, Flame, AlertTriangle, User, CalendarClock, FileSpreadsheet, FileText, Download } from "lucide-react";
import { toast, Toaster } from "sonner";
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Cell } from "recharts";
import DatePicker from "@/components/DatePicker";
import { BACKEND_URL } from "@/lib/api";

const PRIORITIES = ["low", "medium", "high", "very_high", "now"];
const PRIORITY_META = {
  low: { color: "#10b981", label: "Low" },
  medium: { color: "#f59e0b", label: "Medium" },
  high: { color: "#fb923c", label: "High" },
  very_high: { color: "#ef4444", label: "Very High" },
  now: { color: "#7c3aed", label: "Now" },
};
const STATUSES = ["not_started", "in_progress", "done"];
const STATUS_LABEL = { not_started: "Not Started", in_progress: "In Progress", done: "Done" };
const DEFAULT_CATEGORIES = ["Personal", "Office Work", "Sales", "Legal", "Finance", "Other"];
const PRIORITY_ORDER = { now: 0, very_high: 1, high: 2, medium: 3, low: 4 };
const EMPTY = { text: "", description: "", priority: "medium", status: "not_started", category: "Personal", delegate_to: "", delegate_to_name: "", due_date: "" };

export default function AdminTodos() {
  const [items, setItems] = useState([]);
  const [tab, setTab] = useState("list");
  const [dashboard, setDashboard] = useState(null);
  const [staff, setStaff] = useState([]);
  const [categories, setCategories] = useState(DEFAULT_CATEGORIES);
  const [customCats, setCustomCats] = useState([]);
  const [filter, setFilter] = useState({ priority: "all", status: "all", category: "all", delegate: "all" });
  const [search, setSearch] = useState("");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [newCat, setNewCat] = useState("");
  const [reportRange, setReportRange] = useState({ start: "", end: "", status: "all" });

  const downloadReport = async (kind) => {
    const params = new URLSearchParams();
    if (reportRange.start) params.set("start_date", reportRange.start);
    if (reportRange.end) params.set("end_date", reportRange.end);
    if (reportRange.status) params.set("status", reportRange.status);
    const url = `${BACKEND_URL}/api/todos/export.${kind}?${params}`;
    const res = await fetch(url, { credentials: "include" });
    if (!res.ok) { toast.error(`Export failed (${res.status})`); return; }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `tasks_${reportRange.start || "all"}_${reportRange.end || "all"}_${reportRange.status}.${kind === "xlsx" ? "xlsx" : "pdf"}`;
    a.click();
    URL.revokeObjectURL(a.href);
    toast.success(`${kind.toUpperCase()} downloaded`);
  };

  const load = async () => {
    const { data } = await api.get("/todos");
    setItems(data);
  };
  const loadCategories = async () => {
    try {
      const { data } = await api.get("/todo-categories");
      setCategories(data.items || DEFAULT_CATEGORIES);
      setCustomCats(data.custom || []);
    } catch { setCategories(DEFAULT_CATEGORIES); }
  };
  const loadDashboard = async () => {
    const { data } = await api.get("/todos/dashboard");
    setDashboard(data);
  };
  useEffect(() => {
    load();
    loadCategories();
    api.get("/staff/all-delegatable").then((r) => setStaff(r.data.items || [])).catch(() => setStaff([]));
  }, []);
  useEffect(() => { if (tab === "dashboard") loadDashboard(); /* eslint-disable-next-line */ }, [tab, items]);

  const addNewCategory = async () => {
    const name = newCat.trim();
    if (!name) return;
    try {
      await api.post("/todo-categories", { name });
      toast.success(`Category "${name}" added`);
      setNewCat("");
      await loadCategories();
      setForm((f) => ({ ...f, category: name }));
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    }
  };

  const deleteCat = async (name) => {
    if (!window.confirm(`Delete category "${name}"?`)) return;
    try {
      await api.delete(`/todo-categories/${encodeURIComponent(name)}`);
      toast.success("Category deleted");
      loadCategories();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };

  const filtered = useMemo(() => {
    const list = items.filter((t) => {
      if (filter.priority !== "all" && (t.priority || "medium") !== filter.priority) return false;
      if (filter.status !== "all" && (t.status || (t.done ? "done" : "not_started")) !== filter.status) return false;
      if (filter.category !== "all" && (t.category || "Personal") !== filter.category) return false;
      if (filter.delegate !== "all") {
        if (filter.delegate === "__self__") { if (t.delegate_to) return false; }
        else if (t.delegate_to !== filter.delegate) return false;
      }
      if (search.trim() && !(`${t.text} ${t.description || ""} ${t.delegate_to_name || ""}`).toLowerCase().includes(search.trim().toLowerCase())) return false;
      return true;
    });
    // Sort: incomplete first, then by priority (Now → Very High → High → Medium → Low), then earliest due date
    return list.sort((a, b) => {
      if (!!a.done !== !!b.done) return a.done ? 1 : -1;
      const pa = PRIORITY_ORDER[a.priority || "medium"] ?? 3;
      const pb = PRIORITY_ORDER[b.priority || "medium"] ?? 3;
      if (pa !== pb) return pa - pb;
      const da = a.due_date || "9999-12-31";
      const db = b.due_date || "9999-12-31";
      return da.localeCompare(db);
    });
  }, [items, filter, search]);

  const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (t) => {
    setEditing(t);
    setForm({
      text: t.text || "",
      description: t.description || "",
      priority: t.priority || "medium",
      status: t.status || (t.done ? "done" : "not_started"),
      category: t.category || "Personal",
      delegate_to: t.delegate_to || "",
      delegate_to_name: t.delegate_to_name || "",
      due_date: t.due_date || "",
    });
    setOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!form.text.trim()) { toast.error("Task title required"); return; }
    setBusy(true);
    try {
      const payload = { ...form };
      if (payload.delegate_to) {
        const s = staff.find(x => x.id === payload.delegate_to);
        payload.delegate_to_name = s?.name || "";
      } else { payload.delegate_to_name = ""; }
      if (editing) await api.put(`/todos/${editing.id}`, payload);
      else await api.post("/todos", payload);
      toast.success(editing ? "Task updated" : "Task added");
      setOpen(false); load();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };

  const toggle = async (t) => { await api.patch(`/todos/${t.id}/toggle`); load(); };
  const del = async (t) => {
    if (!window.confirm(`Delete "${t.text}"?`)) return;
    await api.delete(`/todos/${t.id}`); toast.success("Removed"); load();
  };

  const PriorityDot = ({ p }) => (
    <span className="inline-block w-2.5 h-2.5 rounded-full" style={{ background: PRIORITY_META[p || "medium"].color }} />
  );

  const today = new Date().toISOString().slice(0, 10);
  const isOverdue = (t) => t.due_date && t.due_date < today && !t.done;
  const isToday = (t) => t.due_date === today;

  return (
    <div className="space-y-6">
      <Toaster richColors position="top-right" />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><ListTodo size={12} />Task Tracker</div>
          <h1 className="font-display text-4xl leading-tight">To-Do & Task Tracker</h1>
          <p className="text-sm text-muted-foreground mt-1">Prioritise, categorise, delegate. Anyone assigned to a task will see it too.</p>
        </div>
        <div className="flex gap-2">
          <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-todo-btn"><Plus size={14} className="mr-1" />New task</Button>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList data-testid="todo-tabs">
          <TabsTrigger value="list" data-testid="tab-list"><ListTodo size={13} className="mr-1" />Task list</TabsTrigger>
          <TabsTrigger value="dashboard" data-testid="tab-dashboard"><LayoutDashboard size={13} className="mr-1" />Dashboard</TabsTrigger>
        </TabsList>

        <TabsContent value="list" className="mt-6 space-y-3">
          <div className="flex flex-wrap gap-2">
            <Input placeholder="Search task / description / staff…" value={search} onChange={(e) => setSearch(e.target.value)} className="w-64" data-testid="todo-search" />
            <Select value={filter.priority} onValueChange={(v) => setFilter({ ...filter, priority: v })}>
              <SelectTrigger className="w-36" data-testid="filter-priority"><SelectValue placeholder="Priority" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All priorities</SelectItem>
                {PRIORITIES.map((p) => <SelectItem key={p} value={p}><span className="inline-flex items-center gap-2"><PriorityDot p={p} />{PRIORITY_META[p].label}</span></SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={filter.status} onValueChange={(v) => setFilter({ ...filter, status: v })}>
              <SelectTrigger className="w-36" data-testid="filter-status"><SelectValue placeholder="Status" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All statuses</SelectItem>
                {STATUSES.map((s) => <SelectItem key={s} value={s}>{STATUS_LABEL[s]}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={filter.category} onValueChange={(v) => setFilter({ ...filter, category: v })}>
              <SelectTrigger className="w-40" data-testid="filter-category"><SelectValue placeholder="Category" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All categories</SelectItem>
                {categories.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={filter.delegate} onValueChange={(v) => setFilter({ ...filter, delegate: v })}>
              <SelectTrigger className="w-44" data-testid="filter-delegate"><SelectValue placeholder="Delegate" /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All delegates</SelectItem>
                <SelectItem value="__self__">Own tasks (not delegated)</SelectItem>
                {staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>

          <div className="rounded-xl border border-border bg-gradient-to-br from-brand-50/50 to-gold/10 p-4 flex flex-wrap items-end gap-3" data-testid="report-panel">
            <div className="flex items-center gap-2 mr-2">
              <Download size={14} className="text-brand" />
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Generate report</div>
                <div className="text-xs text-muted-foreground">Date-wise export · Not Started / In Progress / Done</div>
              </div>
            </div>
            <div>
              <Label className="text-xs">From</Label>
              <DatePicker value={reportRange.start} onChange={(v) => setReportRange({ ...reportRange, start: v })} testid="report-start" />
            </div>
            <div>
              <Label className="text-xs">To</Label>
              <DatePicker value={reportRange.end} onChange={(v) => setReportRange({ ...reportRange, end: v })} testid="report-end" />
            </div>
            <div>
              <Label className="text-xs">Status</Label>
              <Select value={reportRange.status} onValueChange={(v) => setReportRange({ ...reportRange, status: v })}>
                <SelectTrigger className="w-40" data-testid="report-status"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All statuses</SelectItem>
                  <SelectItem value="not_started">Not Started</SelectItem>
                  <SelectItem value="in_progress">In Progress</SelectItem>
                  <SelectItem value="done">Done</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="flex gap-2 ml-auto">
              <Button size="sm" variant="outline" onClick={() => downloadReport("xlsx")} data-testid="export-xlsx"><FileSpreadsheet size={13} className="mr-1" />Excel</Button>
              <Button size="sm" variant="outline" onClick={() => downloadReport("pdf")} data-testid="export-pdf"><FileText size={13} className="mr-1" />PDF</Button>
            </div>
          </div>

          <div className="rounded-xl border border-border bg-card overflow-x-auto">
            <table className="w-full text-sm min-w-[960px]">
              <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
                <tr>
                  <th className="text-left px-3 py-3 w-8"></th>
                  <th className="text-left px-3 py-3">Task</th>
                  <th className="text-left px-3 py-3">Due date</th>
                  <th className="text-left px-3 py-3">Priority</th>
                  <th className="text-left px-3 py-3">Status</th>
                  <th className="text-left px-3 py-3">Category</th>
                  <th className="text-left px-3 py-3">Delegate</th>
                  <th className="text-right px-3 py-3">Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.length === 0 && <tr><td colSpan={8} className="text-center py-14 text-muted-foreground">No tasks match your filters.</td></tr>}
                {filtered.map((t) => {
                  const st = t.status || (t.done ? "done" : "not_started");
                  const p = t.priority || "medium";
                  return (
                    <tr key={t.id} className={`border-t border-border hover:bg-muted/30 ${t.done ? "opacity-60" : ""} ${isOverdue(t) ? "bg-red-50/50" : ""}`} data-testid={`todo-${t.id}`}>
                      <td className="px-3 py-2"><Checkbox checked={t.done} onCheckedChange={() => toggle(t)} data-testid={`todo-toggle-${t.id}`} /></td>
                      <td className="px-3 py-2">
                        <div className={`font-medium text-sm ${t.done ? "line-through" : ""}`}>{t.text}</div>
                        {t.description && <div className="text-[11px] text-muted-foreground truncate max-w-[300px]">{t.description}</div>}
                      </td>
                      <td className="px-3 py-2 text-xs">
                        {t.due_date ? (
                          <span className={isOverdue(t) ? "text-red-600 font-semibold" : isToday(t) ? "text-amber-700 font-semibold" : ""}>{t.due_date}</span>
                        ) : <span className="text-muted-foreground">—</span>}
                      </td>
                      <td className="px-3 py-2"><span className="inline-flex items-center gap-1.5 text-xs"><PriorityDot p={p} />{PRIORITY_META[p].label}</span></td>
                      <td className="px-3 py-2">
                        <span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded ${st === "done" ? "bg-emerald-100 text-emerald-800 border-emerald-200" : st === "in_progress" ? "bg-sky-100 text-sky-800 border-sky-200" : "bg-slate-100 text-slate-700 border-slate-200"}`}>{STATUS_LABEL[st]}</span>
                      </td>
                      <td className="px-3 py-2 text-xs text-muted-foreground">{t.category || "Personal"}</td>
                      <td className="px-3 py-2 text-xs">{t.delegate_to_name || <span className="text-muted-foreground">—</span>}</td>
                      <td className="px-3 py-2 text-right">
                        <Button size="sm" variant="ghost" onClick={() => startEdit(t)}><Pencil size={12} /></Button>
                        <Button size="sm" variant="ghost" onClick={() => del(t)}><Trash2 size={12} className="text-destructive" /></Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </TabsContent>

        <TabsContent value="dashboard" className="mt-6">
          {!dashboard ? <div className="text-muted-foreground text-sm">Loading…</div> : (
            <div className="space-y-6">
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <KPI title="Total tasks" value={dashboard.counts.total} icon={ListTodo} color="text-brand" testid="kpi-total" />
                <KPI title="Today's tasks" value={dashboard.counts.todays} icon={CalendarClock} color="text-sky-600" testid="kpi-today" />
                <KPI title="Overdue" value={dashboard.counts.overdue} icon={AlertTriangle} color="text-red-600" testid="kpi-overdue" />
                <KPI title="Completed" value={dashboard.counts.completed} icon={CheckCircle2} color="text-emerald-600" testid="kpi-done" />
              </div>

              <div className="grid lg:grid-cols-2 gap-4">
                <div className="rounded-xl border border-border bg-card p-4">
                  <div className="flex items-center gap-2 mb-3"><Flame size={14} className="text-brand" /><div className="font-display text-lg">Tasks by priority</div></div>
                  <div className="h-56">
                    <ResponsiveContainer>
                      <BarChart data={PRIORITIES.map(p => ({ name: PRIORITY_META[p].label, count: dashboard.by_priority[p] || 0, fill: PRIORITY_META[p].color }))}>
                        <CartesianGrid strokeDasharray="3 3" opacity={0.15} />
                        <XAxis dataKey="name" fontSize={11} />
                        <YAxis fontSize={11} allowDecimals={false} />
                        <Tooltip />
                        <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                          {PRIORITIES.map((p, i) => <Cell key={i} fill={PRIORITY_META[p].color} />)}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
                <div className="rounded-xl border border-border bg-card p-4">
                  <div className="flex items-center gap-2 mb-3"><User size={14} className="text-brand" /><div className="font-display text-lg">Delegated to</div></div>
                  {dashboard.by_delegate.length === 0 ? <p className="text-xs text-muted-foreground">No delegations yet.</p> : (
                    <ul className="space-y-2">
                      {dashboard.by_delegate.map((d, i) => (
                        <li key={i} className="flex items-center justify-between text-sm">
                          <span className="truncate">{d.name}</span>
                          <span className="text-xs bg-brand-50 text-brand px-2 py-0.5 rounded font-semibold">{d.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>

              <div className="grid lg:grid-cols-2 gap-4">
                <ListCard title="Overdue tasks" items={dashboard.overdue} empty="Nothing overdue — nice." tone="red" testid="list-overdue" />
                <ListCard title="Today's tasks" items={dashboard.todays} empty="Nothing due today." tone="amber" testid="list-today" />
              </div>
            </div>
          )}
        </TabsContent>
      </Tabs>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent className="max-w-2xl">
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit task" : "New task"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3">
            <div><Label>Task <span className="text-red-600">*</span></Label><Input required value={form.text} onChange={(e) => setForm({ ...form, text: e.target.value })} placeholder="e.g. manish sharma for agreement paper" data-testid="t-title" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Due date</Label><DatePicker value={form.due_date} onChange={(v) => setForm({ ...form, due_date: v })} testid="t-due" /></div>
              <div>
                <Label>Priority</Label>
                <Select value={form.priority} onValueChange={(v) => setForm({ ...form, priority: v })}>
                  <SelectTrigger data-testid="t-priority"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {PRIORITIES.map(p => <SelectItem key={p} value={p}><span className="inline-flex items-center gap-2"><PriorityDot p={p} />{PRIORITY_META[p].label}</span></SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Status</Label>
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                  <SelectTrigger data-testid="t-status"><SelectValue /></SelectTrigger>
                  <SelectContent>{STATUSES.map(s => <SelectItem key={s} value={s}>{STATUS_LABEL[s]}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div>
                <Label>Category</Label>
                <Select value={form.category} onValueChange={(v) => setForm({ ...form, category: v })}>
                  <SelectTrigger data-testid="t-category"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {categories.map(c => <SelectItem key={c} value={c}>{c}</SelectItem>)}
                  </SelectContent>
                </Select>
                <div className="flex gap-1 mt-1.5">
                  <Input value={newCat} onChange={(e) => setNewCat(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addNewCategory(); } }} placeholder="+ Add new category" className="h-7 text-xs" data-testid="new-category-input" />
                  <Button type="button" size="sm" variant="outline" onClick={addNewCategory} className="h-7 px-2" data-testid="new-category-btn">Save</Button>
                </div>
                {customCats.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2">
                    {customCats.map((c) => (
                      <span key={c} className="text-[10px] bg-brand-50 text-brand px-1.5 py-0.5 rounded flex items-center gap-1">
                        {c}
                        <button type="button" onClick={() => deleteCat(c)} className="hover:text-red-600" aria-label={`Delete ${c}`}>×</button>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>
            <div>
              <Label>Delegate to <span className="text-muted-foreground text-xs">(optional)</span></Label>
              <Select value={form.delegate_to || "__self__"} onValueChange={(v) => setForm({ ...form, delegate_to: v === "__self__" ? "" : v })}>
                <SelectTrigger data-testid="t-delegate"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="__self__">Myself</SelectItem>
                  {staff.map(s => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div><Label>Description</Label><Textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} placeholder="Extra details, links, notes…" /></div>
            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setOpen(false)}>Cancel</Button>
              <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="t-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function KPI({ title, value, icon: Icon, color, testid }) {
  return (
    <div className="rounded-xl border border-border bg-card p-4" data-testid={testid}>
      <div className="flex items-center justify-between">
        <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">{title}</div>
        <Icon size={14} className={color} />
      </div>
      <div className="font-display text-3xl font-bold mt-2">{value}</div>
    </div>
  );
}

function ListCard({ title, items, empty, tone, testid }) {
  const toneCls = { red: "border-red-200 bg-red-50/40", amber: "border-amber-200 bg-amber-50/40" }[tone] || "border-border bg-card";
  return (
    <div className={`rounded-xl border-2 p-4 ${toneCls}`} data-testid={testid}>
      <div className="font-display text-lg mb-3">{title} <span className="text-xs bg-white text-slate-700 px-1.5 py-0.5 rounded ml-1">{items.length}</span></div>
      {items.length === 0 ? <p className="text-xs text-muted-foreground">{empty}</p> : (
        <ul className="space-y-1.5 max-h-72 overflow-y-auto pr-1">
          {items.map((t) => (
            <li key={t.id} className="bg-white rounded-md px-2 py-1.5 text-sm">
              <div className="font-medium truncate">{t.text}</div>
              <div className="text-[10px] text-muted-foreground flex gap-2 mt-0.5">
                {t.due_date && <span>{t.due_date}</span>}
                {t.priority && <span className="uppercase">{t.priority.replace("_", " ")}</span>}
                {t.delegate_to_name && <span>· {t.delegate_to_name}</span>}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
