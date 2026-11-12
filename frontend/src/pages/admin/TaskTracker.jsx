import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Plus, ListChecks, AlertTriangle, CalendarClock, CheckCircle2, FileSpreadsheet, CalendarDays } from "lucide-react";
import { toast } from "sonner";
import { BACKEND_URL } from "@/lib/api";
import { TaskFormDialog } from "@/components/tasks/TaskFormDialog";
import { TaskHistoryDialog } from "@/components/tasks/TaskHistoryDialog";
import { TaskFilters, EMPTY_FILTERS } from "@/components/tasks/TaskFilters";
import { TaskTable, TaskCards } from "@/components/tasks/TaskTable";
import { toPayload, todayLabelIST } from "@/components/tasks/taskMeta";

const StatCard = ({ label, value, icon: Icon, tone, active, onClick, testid }) => (
  <button type="button" onClick={onClick} className={`text-left rounded-xl border p-4 transition-all hover:-translate-y-0.5 hover:shadow-md ${tone} ${active ? "ring-2 ring-brand/40" : ""}`} data-testid={testid}>
    <div className="flex items-center justify-between">
      <div className="text-[10px] uppercase tracking-[0.24em] opacity-70">{label}</div>
      <Icon size={16} className="opacity-70" />
    </div>
    <div className="font-display text-3xl mt-1">{value}</div>
  </button>
);

export default function TaskTracker() {
  const [meta, setMeta] = useState(null);
  const [tab, setTab] = useState("in_progress");
  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState({ in_progress: 0, overdue: 0, due_today: 0, completed: 0 });
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [sort, setSort] = useState({ field: "due_date", order: "asc" });
  const [loading, setLoading] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [historyTask, setHistoryTask] = useState(null);
  const [quick, setQuick] = useState("");

  useEffect(() => { api.get("/tasks/meta").then((r) => setMeta(r.data)).catch(() => toast.error("Could not load task settings")); }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { tab, sort: sort.field, order: sort.order };
      Object.entries(filters).forEach(([k, v]) => { if (v && v !== "all") params[k] = v; });
      if (quick === "overdue") params.status = "overdue";
      if (quick === "due_today") { params.due_from = meta?.today_ist; params.due_to = meta?.today_ist; }
      const { data } = await api.get("/tasks", { params });
      setItems(data.items || []); setCounts(data.counts || counts);
    } catch (e) { toast.error(e.response?.data?.detail || "Failed to load tasks"); }
    finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, sort, filters, quick, meta?.today_ist]);

  useEffect(() => { if (meta) load(); }, [meta, load]);
  useEffect(() => { setSort({ field: tab === "completed" ? "completed_at" : "due_date", order: tab === "completed" ? "desc" : "asc" }); setQuick(""); }, [tab]);

  const refreshMeta = () => api.get("/tasks/meta").then((r) => setMeta(r.data)).catch(() => {});

  const act = async (fn, okMsg) => {
    try { await fn(); if (okMsg) toast.success(okMsg); await load(); }
    catch (e) { toast.error(e.response?.data?.detail || "Action failed"); }
  };
  const onComplete = (t) => act(() => api.patch(`/tasks/${t.id}/complete`), "Task marked completed");
  const onReopen = (t) => act(() => api.patch(`/tasks/${t.id}/reopen`), "Task reopened");
  const onDelete = async (t) => { if (await confirmDelete("Task Tracker", `Delete "${t.title}"?`)) act(() => api.delete(`/tasks/${t.id}`), "Task deleted"); };
  const onInline = (t, patch) => {
    if (patch.status && Object.keys(patch).length === 1) return act(() => api.patch(`/tasks/${t.id}/status`, { status: patch.status }));
    return act(() => api.put(`/tasks/${t.id}`, { ...toPayload(t), ...patch }));
  };
  const onEdit = (t) => { setEditing(t); setFormOpen(true); };

  const exportXlsx = async () => {
    const res = await fetch(`${BACKEND_URL}/api/tasks/export.xlsx?tab=${tab}`, { credentials: "include" });
    if (!res.ok) { toast.error("Export failed"); return; }
    const a = document.createElement("a"); a.href = URL.createObjectURL(await res.blob()); a.download = `tasks_${tab}.xlsx`; a.click(); URL.revokeObjectURL(a.href);
  };

  const todayLabel = useMemo(() => todayLabelIST(), []);
  const tableProps = { items, tab, meta, onComplete, onInline, onEdit, onHistory: setHistoryTask, onReopen, onDelete };

  if (!meta) return <div className="p-8 text-sm text-muted-foreground" data-testid="task-tracker-loading">Loading task tracker…</div>;
  if (!meta.can_view) return <div className="p-8 text-sm text-muted-foreground" data-testid="task-tracker-forbidden">You don't have permission to view tasks.</div>;

  return (
    <div className="space-y-5" data-testid="task-tracker-page">
      <div className="grid md:grid-cols-[1fr_auto] gap-4 items-stretch">
        <div className="rounded-xl bg-[#C9C4E6] text-slate-800 px-6 py-5 flex items-center justify-between gap-4 border border-[#B5AFDD]">
          <div>
            <div className="font-display text-2xl md:text-3xl tracking-[0.18em] uppercase">Task Tracker</div>
            <div className="text-[10px] uppercase tracking-[0.32em] opacity-70 mt-1">— Task list —</div>
          </div>
          <div className="flex gap-2 shrink-0">
            <Button variant="outline" size="sm" className="bg-white/60 hidden sm:inline-flex" onClick={exportXlsx} data-testid="task-export-btn"><FileSpreadsheet size={14} className="mr-1.5" />Excel</Button>
            {meta.can_create && <Button size="sm" className="bg-brand hover:bg-brand-600 text-white" onClick={() => { setEditing(null); setFormOpen(true); }} data-testid="add-task-btn"><Plus size={14} className="mr-1.5" />Add Task</Button>}
          </div>
        </div>
        <div className="rounded-xl bg-[#CDEBD1] border border-[#B4DDB9] text-slate-800 px-6 py-4 md:min-w-[280px]" data-testid="today-date-card">
          <div className="text-[10px] uppercase tracking-[0.32em] opacity-70 flex items-center gap-1.5"><CalendarDays size={11} />Today's date · IST</div>
          <div className="font-display text-xl md:text-2xl mt-1">{todayLabel}</div>
        </div>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="task-counts">
        <StatCard label="In Progress" value={counts.in_progress} icon={ListChecks} tone="bg-[#D6E8F7] border-[#B9D6EE]" active={tab === "in_progress" && !quick} onClick={() => { setTab("in_progress"); setQuick(""); }} testid="count-in-progress" />
        <StatCard label="Overdue" value={counts.overdue} icon={AlertTriangle} tone="bg-red-50 border-red-200 text-red-800" active={quick === "overdue"} onClick={() => { setTab("in_progress"); setQuick("overdue"); }} testid="count-overdue" />
        <StatCard label="Due Today" value={counts.due_today} icon={CalendarClock} tone="bg-[#FBDDB9] border-[#F5C68F]" active={quick === "due_today"} onClick={() => { setTab("in_progress"); setQuick("due_today"); }} testid="count-due-today" />
        <StatCard label="Completed" value={counts.completed} icon={CheckCircle2} tone="bg-[#CDEBD1] border-[#B4DDB9]" active={tab === "completed"} onClick={() => setTab("completed")} testid="count-completed" />
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="grid grid-cols-2 w-full sm:w-auto sm:inline-grid">
          <TabsTrigger value="in_progress" data-testid="tab-in-progress">In Progress <span className="ml-1.5 text-[10px] rounded-full bg-brand/10 text-brand px-1.5">{counts.in_progress}</span></TabsTrigger>
          <TabsTrigger value="completed" data-testid="tab-completed">Completed <span className="ml-1.5 text-[10px] rounded-full bg-emerald-100 text-emerald-700 px-1.5">{counts.completed}</span></TabsTrigger>
        </TabsList>
      </Tabs>

      <TaskFilters filters={filters} setFilters={setFilters} meta={meta} tab={tab} />

      <div className={loading ? "opacity-60 pointer-events-none transition-opacity" : "transition-opacity"}>
        <div className="rounded-t-xl bg-[#F4C2CB] border border-b-0 border-[#EDA9B6] px-4 py-2 text-center text-[11px] uppercase tracking-[0.3em] text-slate-700 hidden md:block">{tab === "completed" ? "Completed tasks" : "Task list"} · {items.length}</div>
        <TaskTable {...tableProps} sort={sort} setSort={setSort} />
        <TaskCards {...tableProps} />
      </div>

      <TaskFormDialog open={formOpen} onClose={() => setFormOpen(false)} task={editing} meta={meta} onSaved={() => { load(); refreshMeta(); }} />
      <TaskHistoryDialog task={historyTask} onClose={() => setHistoryTask(null)} />
    </div>
  );
}
