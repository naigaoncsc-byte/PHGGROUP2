import React, { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TrendingUp, TrendingDown, Minus, Clock } from "lucide-react";
import { RecordsDialog } from "./GoalDashboard";

const monthLabel = (m) => new Date(`${m}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
const monthOptions = () => { const out = []; const d = new Date(); for (let i = 0; i < 18; i++) { const x = new Date(d.getFullYear(), d.getMonth() - i, 1); out.push(`${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, "0")}`); } return out; };

const Change = ({ change, pct, testid }) => {
  const Icon = change > 0 ? TrendingUp : change < 0 ? TrendingDown : Minus;
  const cls = change > 0 ? "text-emerald-700 bg-emerald-50" : change < 0 ? "text-red-700 bg-red-50" : "text-muted-foreground bg-muted";
  return <span className={`inline-flex items-center gap-1 text-[11px] rounded-full px-2 py-0.5 ${cls}`} data-testid={testid}><Icon size={11} />{change > 0 ? "+" : ""}{change} ({pct > 0 ? "+" : ""}{pct}%)</span>;
};

export function MonthlyComparison({ meta }) {
  const [month, setMonth] = useState(monthOptions()[0]);
  const [staff, setStaff] = useState("all");
  const [data, setData] = useState(null);
  const [recQ, setRecQ] = useState(null);
  useEffect(() => { setData(null); api.get("/goals/monthly", { params: { month, staff_id: staff } }).then((r) => setData(r.data)).catch(() => setData(false)); }, [month, staff]);
  const open = (metric, sid, prev) => setRecQ({ metric, staff_id: sid, start: prev ? data.prev_range[0] : data.range[0], end: prev ? data.prev_range[1] : data.range[1] });
  return (
    <div className="space-y-4" data-testid="monthly-comparison">
      <div className="flex flex-wrap items-center gap-2">
        <Select value={month} onValueChange={setMonth}><SelectTrigger className="h-9 w-48" data-testid="monthly-month"><SelectValue /></SelectTrigger><SelectContent>{monthOptions().map((m) => <SelectItem key={m} value={m}>{monthLabel(m)}</SelectItem>)}</SelectContent></Select>
        {meta.is_admin && <Select value={staff} onValueChange={setStaff}><SelectTrigger className="h-9 w-48" data-testid="monthly-staff"><SelectValue /></SelectTrigger><SelectContent><SelectItem value="all">All staff</SelectItem>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent></Select>}
        {data?.in_progress && <span className="inline-flex items-center gap-1 text-xs bg-amber-100 text-amber-800 border border-amber-200 rounded-full px-2.5 py-1" data-testid="monthly-in-progress">
          <Clock size={11} />Month in progress — day {data.days_elapsed}; figures are partial</span>}
      </div>
      {data === null && <div className="text-sm text-muted-foreground p-4">Loading…</div>}
      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" data-testid="monthly-summary">
            {meta.metrics.map((m) => { const s = data.summary[m.key]; return (
              <div key={m.key} className="rounded-xl border border-border bg-card p-4">
                <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">{m.label}</div>
                <div className="flex items-end justify-between mt-1"><div className="font-display text-3xl" data-testid={`monthly-summary-actual-${m.key}`}>{s.actual}</div><div className="text-xs text-muted-foreground text-right">target {s.target}<br />{s.pct !== null ? `${s.pct}%` : "—"}</div></div>
                <div className="mt-2 text-[11px] text-muted-foreground">vs {monthLabel(data.prev_month)}: {s.prev_actual}</div>
                <Change change={s.change} pct={s.change_pct} testid={`monthly-summary-change-${m.key}`} />
              </div>); })}
          </div>
          <div className="rounded-xl border border-border bg-card overflow-x-auto">
            <table className="w-full text-sm min-w-[960px]" data-testid="monthly-table">
              <thead className="bg-muted/50 text-[11px] uppercase tracking-widest text-muted-foreground">
                <tr><th className="text-left px-3 py-3" rowSpan={2}>Staff</th>{meta.metrics.map((m) => <th key={m.key} className="text-center px-3 py-2 border-l border-border" colSpan={3}>{m.label}</th>)}</tr>
                <tr>{meta.metrics.map((m) => <React.Fragment key={m.key}><th className="text-right px-2 py-1.5 border-l border-border font-normal">Target</th><th className="text-right px-2 py-1.5 font-normal">{monthLabel(data.month).split(" ")[0]}</th><th className="text-right px-2 py-1.5 font-normal">vs {monthLabel(data.prev_month).split(" ")[0]}</th></React.Fragment>)}</tr>
              </thead>
              <tbody>
                {data.rows.length === 0 && <tr><td colSpan={13} className="text-center py-10 text-muted-foreground">No staff.</td></tr>}
                {data.rows.map((r) => (
                  <tr key={r.staff_id} className="border-t border-border hover:bg-muted/30" data-testid={`monthly-row-${r.staff_id}`}>
                    <td className="px-3 py-2 font-medium">{r.staff_name}<div className="text-[10px] text-muted-foreground capitalize">{r.role.replace(/_/g, " ")}</div></td>
                    {meta.metrics.map((m) => { const x = r.metrics[m.key]; return (<React.Fragment key={m.key}>
                      <td className="px-2 py-2 text-right text-xs text-muted-foreground border-l border-border">{x.target}{x.pct !== null && <div className={x.pct >= 100 ? "text-emerald-700" : ""}>{x.pct}%</div>}</td>
                      <td className="px-2 py-2 text-right"><button type="button" className="font-display text-lg text-brand hover:underline" onClick={() => open(m.key, r.staff_id, false)} data-testid={`monthly-actual-${r.staff_id}-${m.key}`}>{x.actual}</button></td>
                      <td className="px-2 py-2 text-right"><button type="button" className="text-xs text-muted-foreground hover:underline" onClick={() => open(m.key, r.staff_id, true)}>{x.prev_actual}</button><div><Change change={x.change} pct={x.change_pct} /></div></td>
                    </React.Fragment>); })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <RecordsDialog query={recQ} onClose={() => setRecQ(null)} />
    </div>
  );
}
