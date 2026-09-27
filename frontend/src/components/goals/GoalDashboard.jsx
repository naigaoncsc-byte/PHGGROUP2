import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { ExternalLink, Info } from "lucide-react";

export const PERIOD_LABEL = { daily: "Today", weekly: "This week", monthly: "This month", yearly: "This year" };
export const METRIC_COLOR = { calls: "bg-sky-500", follow_ups: "bg-amber-500", site_visits: "bg-violet-500", bookings: "bg-emerald-500" };
export const fmtD = (iso) => (iso ? iso.slice(0, 10).split("-").reverse().join("-") : "—");
export const fmtDT = (iso) => (iso ? new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: true }).format(new Date(iso)) : "—");

export function ProgressRow({ row, onOpen, compact = false }) {
  const pct = Math.min(100, row.pct || 0);
  const tone = !row.target ? "text-muted-foreground" : row.diff >= 0 ? "text-emerald-700" : row.pct >= 60 ? "text-amber-700" : "text-red-700";
  return (
    <div data-testid={`goal-row-${row.metric}`} className={compact ? "py-1.5" : "py-2.5"}>
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-sm">
        <div className="font-medium truncate">{row.label}</div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs">
          <span className="text-muted-foreground">Target <b className="text-foreground" data-testid={`goal-target-${row.metric}`}>{row.target}</b></span>
          <button type="button" onClick={onOpen} className="text-brand underline-offset-2 hover:underline font-semibold" title="View records" data-testid={`goal-achieved-${row.metric}`}>Achieved {row.achieved}</button>
          <span className={`font-medium ${tone}`} data-testid={`goal-status-${row.metric}`}>{row.status_label}</span>
          <span className={`min-w-[3rem] text-right font-display text-base ${tone}`} data-testid={`goal-pct-${row.metric}`}>{row.pct}%</span>
        </div>
      </div>
      <div className="h-2 rounded-full bg-muted overflow-hidden mt-1.5"><div className={`h-full rounded-full transition-all duration-700 ${row.diff >= 0 && row.target ? "bg-emerald-500" : METRIC_COLOR[row.metric]}`} style={{ width: `${pct}%` }} /></div>
    </div>
  );
}

export function RecordsDialog({ query, onClose }) {
  const [data, setData] = useState(null);
  useEffect(() => { if (!query) { setData(null); return; } api.get("/goals/records", { params: query }).then((r) => setData(r.data)).catch(() => setData({ items: [], count: 0, rule: "" })); }, [query]);
  return (
    <Dialog open={!!query} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto" data-testid="goal-records-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl">{data?.label || "Records"} · {data?.count ?? "…"}</DialogTitle><DialogDescription>{query && `${fmtD(query.start)} → ${fmtD(query.end)} (IST)`}</DialogDescription></DialogHeader>
        {data?.rule && <div className="text-xs rounded-md bg-muted/60 border border-border p-2 flex gap-1.5" data-testid="goal-records-rule"><Info size={13} className="shrink-0 mt-0.5 text-brand" />{data.rule}</div>}
        <div className="divide-y divide-border">
          {data?.items?.length === 0 && <div className="py-8 text-center text-sm text-muted-foreground">No records in this period.</div>}
          {data?.items?.map((r) => (
            <Link key={r.id} to={r.link} onClick={onClose} className="flex items-center justify-between py-2 text-sm hover:text-brand" data-testid={`goal-record-${r.id}`}>
              <div className="min-w-0"><div className="font-medium truncate">{r.title || "—"}</div><div className="text-[11px] text-muted-foreground truncate">{r.sub}</div></div>
              <div className="text-xs text-muted-foreground shrink-0 inline-flex items-center gap-1">{fmtDT(r.when)} <ExternalLink size={10} /></div>
            </Link>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export function GoalDashboard({ staffId, meta }) {
  const [data, setData] = useState(null);
  const [recQ, setRecQ] = useState(null);
  useEffect(() => { setData(null); api.get("/goals/dashboard", { params: staffId ? { staff_id: staffId } : {} }).then((r) => setData(r.data)).catch(() => setData(false)); }, [staffId]);
  if (data === null) return <div className="text-sm text-muted-foreground p-4">Loading…</div>;
  if (!data) return <div className="text-sm text-muted-foreground p-4">Could not load dashboard.</div>;
  return (
    <div className="grid md:grid-cols-2 gap-4" data-testid="goal-dashboard">
      {Object.entries(data.periods).map(([period, p]) => (
        <div key={period} className={`rounded-xl border bg-card p-4 ${period === "daily" ? "md:col-span-2 border-brand/40 shadow-[0_12px_30px_rgba(15,76,129,0.08)]" : "border-border"}`} data-testid={`goal-period-${period}`}>
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand">{period}</div><div className="font-display text-xl">{PERIOD_LABEL[period]} <span className="text-xs text-muted-foreground font-sans">{fmtD(p.start)}{p.start !== p.end && ` → ${fmtD(p.end)}`}</span></div></div>
            {!p.has_goal ? <span className="text-xs text-muted-foreground border border-dashed border-border rounded-full px-2.5 py-1" data-testid={`goal-none-${period}`}>No {period} goal set</span> : p.note ? <span className="text-xs text-muted-foreground italic">“{p.note}”</span> : null}
          </div>
          <div className="mt-2 divide-y divide-border/60">{p.rows.map((row) => <ProgressRow key={row.metric} row={row} onOpen={() => setRecQ({ metric: row.metric, start: p.start, end: p.end, staff_id: data.staff_id })} />)}</div>
        </div>
      ))}
      <RecordsDialog query={recQ} onClose={() => setRecQ(null)} />
    </div>
  );
}

export function TodayGoalsWidget() {
  const [data, setData] = useState(null);
  const [recQ, setRecQ] = useState(null);
  useEffect(() => { api.get("/goals/dashboard").then((r) => setData(r.data)).catch(() => setData(false)); }, []);
  if (!data) return null;
  const p = data.periods.daily;
  return (
    <div className="rounded-xl border border-brand/30 bg-card p-5" data-testid="widget-today-goals">
      <div className="flex items-center justify-between mb-1">
        <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand">Today's goals</div><div className="font-display text-xl">{fmtD(p.start)}</div></div>
        <Link to="/admin/goals" className="text-xs text-brand hover:underline" data-testid="widget-goals-link">All periods →</Link>
      </div>
      {!p.has_goal && <div className="text-xs text-muted-foreground mb-1">No daily goal set yet — <Link to="/admin/goals" className="text-brand">set one</Link>.</div>}
      <div className="divide-y divide-border/60">{p.rows.map((row) => <ProgressRow key={row.metric} row={row} compact onOpen={() => setRecQ({ metric: row.metric, start: p.start, end: p.end })} />)}</div>
      <RecordsDialog query={recQ} onClose={() => setRecQ(null)} />
    </div>
  );
}
