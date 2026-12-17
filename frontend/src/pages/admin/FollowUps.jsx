import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, BACKEND_URL } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { CommButtons } from "@/components/comms/CommButtons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import DatePicker from "@/components/DatePicker";
import { Plus, CalendarClock, AlertTriangle, CheckCircle2, CalendarDays, Search, Phone, Pencil, History, Trash2, ExternalLink, X, FileSpreadsheet, Upload, Flag } from "lucide-react";
import { toast } from "sonner";
import { FollowUpFormDialog } from "@/components/followups/FollowUpFormDialog";
import { FollowUpHistoryDialog } from "@/components/followups/FollowUpHistoryDialog";
import { FollowupStreak } from "@/components/followups/FollowupStreak";
import { FU_STATUSES, FU_STATUS_META, FU_PRIORITY_META, STAGE_COLOR, fmtD, fmtT, fmtDT } from "@/components/followups/fuMeta";

const SCOPES = [
  { key: "today", label: "Today", icon: CalendarClock, tone: "bg-[#FBDDB9] border-[#F5C68F]" },
  { key: "upcoming", label: "Upcoming", icon: CalendarDays, tone: "bg-[#D6E8F7] border-[#B9D6EE]" },
  { key: "overdue", label: "Overdue", icon: AlertTriangle, tone: "bg-red-50 border-red-200 text-red-800" },
  { key: "completed", label: "Completed", icon: CheckCircle2, tone: "bg-[#CDEBD1] border-[#B4DDB9]" },
];
const EMPTY_F = { q: "", stage: "all", assigned_to: "all", status: "all", date_from: "", date_to: "", overdue: false };

const StatusSelect = ({ f, onChange }) => (
  <Select value={f.status} onValueChange={(v) => onChange(f, v)}>
    <SelectTrigger className="h-7 text-xs w-auto min-w-[7.5rem] border-transparent bg-transparent hover:bg-muted/60" data-testid={`fu-status-${f.id}`}>
      <SelectValue><span className={`text-xs border rounded-full px-2 py-0.5 ${f.is_overdue ? FU_STATUS_META.missed.chip : FU_STATUS_META[f.status]?.chip}`}>{f.is_overdue ? "Overdue" : FU_STATUS_META[f.status]?.label}</span></SelectValue>
    </SelectTrigger>
    <SelectContent>{FU_STATUSES.map((s) => <SelectItem key={s} value={s}>{FU_STATUS_META[s].label}</SelectItem>)}</SelectContent>
  </Select>
);

export default function AdminFollowUps() {
  const [meta, setMeta] = useState(null);
  const [scope, setScope] = useState(() => (["today", "upcoming", "overdue", "completed", "all"].includes(new URLSearchParams(window.location.search).get("scope")) ? new URLSearchParams(window.location.search).get("scope") : "today"));
  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState({});
  const [filters, setFilters] = useState(EMPTY_F);
  const [loading, setLoading] = useState(true);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [historyFu, setHistoryFu] = useState(null);
  const [exp, setExp] = useState({ period: "month", date_from: "", date_to: "" });
  const [importing, setImporting] = useState(false);

  useEffect(() => { api.get("/follow-ups/meta").then((r) => setMeta(r.data)).catch(() => toast.error("Could not load settings")); }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { scope };
      Object.entries(filters).forEach(([k, v]) => { if (v && v !== "all") params[k] = v; });
      const { data } = await api.get("/follow-ups", { params });
      setItems(data.items || []); setCounts(data.counts || {});
    } catch (e) { toast.error(e.response?.data?.detail || "Failed to load"); }
    finally { setLoading(false); }
  }, [scope, filters]);
  useEffect(() => { if (meta) { const h = setTimeout(load, filters.q ? 300 : 0); return () => clearTimeout(h); } }, [meta, load, filters.q]);

  const act = async (fn, msg) => { try { await fn(); if (msg) toast.success(msg); load(); } catch (e) { toast.error(e.response?.data?.detail || "Action failed"); } };
  const setStatus = (f, status) => act(() => api.patch(`/follow-ups/${f.id}/status`, { status }), `Marked ${FU_STATUS_META[status].label}`);
  const del = async (f) => { if (await confirmDelete("Follow-ups", "Delete this follow-up?")) act(() => api.delete(`/follow-ups/${f.id}`), "Deleted"); };
  const setF = (k, v) => setFilters((x) => ({ ...x, [k]: v }));
  const dirty = JSON.stringify(filters) !== JSON.stringify(EMPTY_F);

  const doExport = async () => {
    const p = new URLSearchParams({ period: exp.period });
    if (exp.period === "custom") { if (!exp.date_from || !exp.date_to) { toast.error("Pick both dates"); return; } p.set("date_from", exp.date_from); p.set("date_to", exp.date_to); }
    const res = await fetch(`${BACKEND_URL}/api/follow-ups/export.xlsx?${p}`, { credentials: "include" });
    if (!res.ok) { toast.error("Export failed"); return; }
    const a = document.createElement("a"); a.href = URL.createObjectURL(await res.blob()); a.download = `followups_${exp.period}.xlsx`; a.click(); URL.revokeObjectURL(a.href);
  };
  const doImport = async (file) => {
    if (!file) return; setImporting(true);
    const fd = new FormData(); fd.append("file", file);
    try {
      const res = await fetch(`${BACKEND_URL}/api/follow-ups/import`, { method: "POST", body: fd, credentials: "include" });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Import failed");
      toast.success(`Imported ${data.created} follow-up(s)${data.error_count ? ` · ${data.error_count} skipped` : ""}`);
      if (data.errors?.length) console.warn(data.errors);
      load();
    } catch (e) { toast.error(e.message); } finally { setImporting(false); }
  };

  if (!meta) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>;

  return (
    <div className="space-y-5" data-testid="followups-page">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalendarClock size={12} />CRM</div>
          <h1 className="font-display text-3xl md:text-4xl leading-tight">Follow-ups</h1>
          <p className="text-sm text-muted-foreground mt-1">{meta.can_manage ? "All follow-ups across the team." : "Follow-ups assigned to you."} Today: {fmtD(meta.today_ist)}</p>
        </div>
        <Button className="bg-brand hover:bg-brand-600 text-white" onClick={() => { setEditing(null); setFormOpen(true); }} data-testid="new-followup-btn"><Plus size={14} className="mr-1.5" />New Follow-up</Button>
      </div>

      <FollowupStreak refreshKey={items.length + (counts.overdue ?? 0) + (counts.completed ?? 0)} />

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="fu-counts">
        {SCOPES.map(({ key, label, icon: Icon, tone }) => (
          <button key={key} type="button" onClick={() => setScope(key)} className={`text-left rounded-xl border p-4 transition hover:-translate-y-0.5 hover:shadow-md ${tone} ${scope === key ? "ring-2 ring-brand/40" : ""}`} data-testid={`fu-scope-${key}`}>
            <div className="flex items-center justify-between"><div className="text-[10px] uppercase tracking-[0.24em] opacity-70">{label}</div><Icon size={16} className="opacity-70" /></div>
            <div className="font-display text-3xl mt-1">{counts[key] ?? 0}</div>
          </button>
        ))}
      </div>

      <div className="rounded-xl border border-border bg-card p-3 grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2 items-center" data-testid="fu-filters">
        <div className="relative col-span-2"><Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input value={filters.q} onChange={(e) => setF("q", e.target.value)} placeholder="Customer name or phone…" className="pl-8 h-9" data-testid="fu-search" /></div>
        <Select value={filters.stage} onValueChange={(v) => setF("stage", v)}><SelectTrigger className="h-9" data-testid="fu-filter-stage"><SelectValue placeholder="Stage" /></SelectTrigger><SelectContent><SelectItem value="all">All stages</SelectItem>{meta.stages.map((s) => <SelectItem key={s.value} value={s.value}>{s.label}</SelectItem>)}</SelectContent></Select>
        {meta.can_manage && <Select value={filters.assigned_to} onValueChange={(v) => setF("assigned_to", v)}><SelectTrigger className="h-9" data-testid="fu-filter-assignee"><SelectValue placeholder="Assignee" /></SelectTrigger><SelectContent><SelectItem value="all">All staff</SelectItem>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent></Select>}
        <Select value={filters.status} onValueChange={(v) => setF("status", v)}><SelectTrigger className="h-9" data-testid="fu-filter-status"><SelectValue placeholder="Status" /></SelectTrigger><SelectContent><SelectItem value="all">All statuses</SelectItem>{FU_STATUSES.map((s) => <SelectItem key={s} value={s}>{FU_STATUS_META[s].label}</SelectItem>)}</SelectContent></Select>
        <DatePicker value={filters.date_from} onChange={(v) => setF("date_from", v)} placeholder="From" testid="fu-filter-from" className="h-9 w-full" />
        <DatePicker value={filters.date_to} onChange={(v) => setF("date_to", v)} placeholder="To" testid="fu-filter-to" className="h-9 w-full" />
        <label className="flex items-center gap-2 text-xs h-9 px-2 rounded-md border border-border cursor-pointer"><Checkbox checked={filters.overdue} onCheckedChange={(v) => setF("overdue", !!v)} data-testid="fu-filter-overdue" />Overdue only</label>
        {dirty && <Button variant="ghost" size="sm" className="h-9 text-xs" onClick={() => setFilters(EMPTY_F)} data-testid="fu-filter-clear"><X size={12} className="mr-1" />Clear</Button>}
      </div>

      <div className={`rounded-xl border border-border bg-card overflow-x-auto ${loading ? "opacity-60" : ""}`}>
        <table className="w-full text-sm min-w-[1100px]" data-testid="fu-table">
          <thead className="bg-muted/50 text-[11px] uppercase tracking-widest text-muted-foreground">
            <tr><th className="text-left px-3 py-3">Customer</th><th className="text-left px-3 py-3">Stage</th><th className="text-left px-3 py-3">Assigned</th><th className="text-left px-3 py-3">{scope === "completed" ? "Completed" : "Follow-up"}</th><th className="text-left px-3 py-3">Priority</th><th className="text-left px-3 py-3">Status</th><th className="text-left px-3 py-3">Conversation / Next action</th><th className="text-right px-3 py-3">Actions</th></tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={8} className="text-center py-14 text-muted-foreground" data-testid="fu-empty">Nothing here.</td></tr>}
            {items.map((f) => (
              <tr key={f.id} className={`border-t border-border hover:bg-muted/30 ${f.is_overdue ? "bg-red-50/70" : ""} ${f.status === "completed" ? "opacity-75" : ""}`} data-testid={`fu-row-${f.id}`}>
                <td className="px-3 py-2 align-top">
                  <Link to={`/admin/leads/${f.lead_id}`} className="font-medium hover:text-brand inline-flex items-center gap-1" data-testid={`fu-lead-link-${f.id}`}>{f.lead_name || "—"} <ExternalLink size={10} /></Link>
                  <div className="text-[11px] text-muted-foreground flex items-center gap-2">{f.lead_code}{f.phone && <a href={`tel:${f.phone}`} className="inline-flex items-center gap-0.5 hover:text-brand"><Phone size={10} />{f.phone}</a>}</div>
                  <div className="mt-1.5"><CommButtons lead={{ id: f.lead_id, name: f.lead_name, phone: f.phone }} onLogged={load} /></div>
                </td>
                <td className="px-3 py-2 align-top"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${STAGE_COLOR[f.stage] || "bg-muted"}`} data-testid={`fu-stage-${f.id}`}>{(meta.stages.find((s) => s.value === f.stage)?.label) || f.stage}</span></td>
                <td className="px-3 py-2 align-top text-xs" data-testid={`fu-assignee-${f.id}`}>{f.assigned_to_name || "—"}</td>
                <td className="px-3 py-2 align-top text-xs">
                  {scope === "completed" ? <>{fmtDT(f.completed_at)}<div className="text-muted-foreground">by {f.completed_by_name}</div></> : (
                    <div className={f.is_overdue ? "text-red-600 font-semibold" : f.is_today ? "text-orange-600 font-semibold" : ""}>{fmtD(f.follow_up_date)} {fmtT(f.follow_up_time)}{f.is_overdue && <div className="text-[10px] uppercase tracking-widest">Overdue</div>}{f.next_follow_up_date && <div className="text-[11px] text-muted-foreground font-normal">Next: {fmtD(f.next_follow_up_date)} {fmtT(f.next_follow_up_time)}</div>}</div>
                  )}
                </td>
                <td className="px-3 py-2 align-top"><span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded inline-flex items-center gap-1 ${FU_PRIORITY_META[f.priority] || ""}`}><Flag size={9} />{f.priority}</span></td>
                <td className="px-3 py-2 align-top"><StatusSelect f={f} onChange={setStatus} /></td>
                <td className="px-3 py-2 align-top text-xs text-muted-foreground max-w-[260px]"><div className="line-clamp-2" title={f.conversation}>{f.conversation || "—"}</div>{f.next_action && <div className="text-foreground/80 mt-0.5 truncate">→ {f.next_action}</div>}</td>
                <td className="px-3 py-2 align-top">
                  <div className="flex items-center justify-end gap-0.5">
                    {f.status !== "completed" && <Button size="icon" variant="ghost" className="h-7 w-7 text-emerald-600" onClick={() => setStatus(f, "completed")} title="Mark completed" data-testid={`fu-complete-${f.id}`}><CheckCircle2 size={14} /></Button>}
                    <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => { setEditing(f); setFormOpen(true); }} title="Edit" data-testid={`fu-edit-${f.id}`}><Pencil size={13} /></Button>
                    <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => setHistoryFu(f)} title="History" data-testid={`fu-history-${f.id}`}><History size={13} /></Button>
                    {(meta.can_manage || f.created_by === meta.me.id) && <Button data-perm="delete" size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => del(f)} title="Delete" data-testid={`fu-delete-${f.id}`}><Trash2 size={13} /></Button>}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {meta.can_export && (
        <div className="rounded-xl border border-border bg-gradient-to-br from-brand-50/50 to-gold/10 p-4 flex flex-wrap items-end gap-3" data-testid="fu-export-panel">
          <div className="mr-2"><div className="text-[10px] uppercase tracking-[0.24em] text-brand">Export / Import</div><div className="text-xs text-muted-foreground">Super Admin only · Excel</div></div>
          <div><Label className="text-xs">Period</Label>
            <Select value={exp.period} onValueChange={(v) => setExp({ ...exp, period: v })}><SelectTrigger className="w-40 h-9" data-testid="fu-export-period"><SelectValue /></SelectTrigger>
              <SelectContent><SelectItem value="month">This month</SelectItem><SelectItem value="quarter">This quarter</SelectItem><SelectItem value="year">This year</SelectItem><SelectItem value="custom">Custom dates</SelectItem></SelectContent></Select></div>
          {exp.period === "custom" && <><div><Label className="text-xs">From</Label><DatePicker value={exp.date_from} onChange={(v) => setExp({ ...exp, date_from: v })} testid="fu-export-from" className="h-9" /></div><div><Label className="text-xs">To</Label><DatePicker value={exp.date_to} onChange={(v) => setExp({ ...exp, date_to: v })} testid="fu-export-to" className="h-9" /></div></>}
          <Button size="sm" variant="outline" className="h-9" onClick={doExport} data-testid="fu-export-btn"><FileSpreadsheet size={13} className="mr-1" />Export Excel</Button>
          <label className="ml-auto"><input type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => { doImport(e.target.files?.[0]); e.target.value = ""; }} data-testid="fu-import-input" />
            <span className="inline-flex items-center h-9 px-3 rounded-md border border-border bg-card text-sm cursor-pointer hover:bg-muted"><Upload size={13} className="mr-1" />{importing ? "Importing…" : "Import Excel / CSV"}</span></label>
        </div>
      )}

      <FollowUpFormDialog open={formOpen} onClose={() => setFormOpen(false)} followUp={editing} meta={meta} onSaved={load} />
      <FollowUpHistoryDialog followUp={historyFu} onClose={() => setHistoryFu(null)} />
    </div>
  );
}
