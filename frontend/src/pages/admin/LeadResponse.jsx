import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Timer, PhoneCall, AlertTriangle, CheckCircle2, Hourglass, FileSpreadsheet } from "lucide-react";
import { TransferReport } from "@/components/leads/TransferReport";
import { PushDeliveryLog } from "@/components/leads/PushDeliveryLog";

const fmt = (s) => (s == null ? "—" : s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s` : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`);
const STATUS = { answered: "bg-emerald-100 text-emerald-800", late: "bg-amber-100 text-amber-800", missed: "bg-red-100 text-red-800", pending: "bg-sky-100 text-sky-800" };
const iso = (d) => d.toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

export default function LeadResponse() {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [f, setF] = useState({ date_from: iso(new Date(Date.now() - 6 * 86400000)), date_to: iso(new Date()), staff: "" });
  const load = () => api.get("/lead-response-report", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v)) }).then((r) => setD(r.data)).catch((e) => { setErr(e.response?.status === 403 ? "This report is available to managers and admins only." : "Could not load report"); toast.error(e.response?.data?.detail || "Could not load report"); });
  useEffect(() => { load(); }, [f]); // eslint-disable-line react-hooks/exhaustive-deps
  const [exporting, setExporting] = useState(false);
  const exportXlsx = async () => {
    setExporting(true);
    try {
      const res = await api.get("/lead-response-report/export", { params: Object.fromEntries(Object.entries(f).filter(([, v]) => v)), responseType: "blob" });
      const url = URL.createObjectURL(res.data); const a = document.createElement("a"); a.href = url; a.download = `lead-response-report_${f.date_from}_to_${f.date_to}.xlsx`; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
      toast.success("Excel report downloaded");
    } catch (e) { toast.error("Could not export report"); } finally { setExporting(false); }
  };
  const preset = (days) => setF({ ...f, date_from: iso(new Date(Date.now() - (days - 1) * 86400000)), date_to: iso(new Date()) });
  if (err) return <div className="rounded-xl border border-border bg-card p-6 text-sm text-muted-foreground" data-testid="lead-response-forbidden">{err}</div>;
  if (!d) return <div className="text-sm text-muted-foreground">Loading…</div>;
  const T = d.totals;
  const cards = [["Leads alerted", T.leads, Timer, ""], ["Answered in time", T.answered, CheckCircle2, "text-emerald-700"], ["Late", T.late, Hourglass, "text-amber-700"], ["Missed", T.missed, AlertTriangle, "text-red-700"], ["Pending", T.pending, Hourglass, "text-sky-700"], ["Avg response", fmt(T.avg_seconds), PhoneCall, ""]];
  return (
    <div className="space-y-5" data-testid="lead-response-page">
      <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand inline-flex items-center gap-1"><Timer size={11} />Instant response</div><h1 className="font-display text-4xl leading-tight">Lead Response Report</h1><p className="text-sm text-muted-foreground">How fast staff answer Meta &amp; website lead alerts. A lead counts as <b>missed</b> when nobody responds within {d.miss_minutes} minutes (IST). Range {d.range.from} → {d.range.to}.</p></div>
      <div className="flex flex-wrap gap-2 items-end text-xs">
        {[["Today", 1], ["7 days", 7], ["30 days", 30]].map(([l, n]) => <Button key={l} size="sm" variant="outline" onClick={() => preset(n)} data-testid={`lr-preset-${n}`}>{l}</Button>)}
        <Input type="date" className="w-36" value={f.date_from} onChange={(e) => setF({ ...f, date_from: e.target.value })} data-testid="lr-from" /><Input type="date" className="w-36" value={f.date_to} onChange={(e) => setF({ ...f, date_to: e.target.value })} data-testid="lr-to" />
        <select className="h-9 rounded-md border border-border bg-background px-2 text-sm" value={f.staff} onChange={(e) => setF({ ...f, staff: e.target.value })} data-testid="lr-staff"><option value="">All staff</option>{d.by_staff.filter((s) => s.assigned_to).map((s) => <option key={s.assigned_to} value={s.assigned_to}>{s.assigned_to_name}</option>)}</select>
        <Button size="sm" className="bg-brand text-white ml-auto" onClick={exportXlsx} disabled={exporting} data-testid="lr-export"><FileSpreadsheet size={13} className="mr-1" />{exporting ? "Preparing…" : "Export Excel"}</Button>
      </div>
      <div className="grid gap-3 grid-cols-2 md:grid-cols-3 xl:grid-cols-6">{cards.map(([l, v, I, c]) => <div key={l} className="rounded-xl border border-border bg-card p-3" data-testid={`lr-card-${l.toLowerCase().replace(/\s+/g, "-")}`}><div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground flex items-center gap-1"><I size={11} />{l}</div><div className={`font-display text-2xl ${c}`}>{v}</div></div>)}</div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="lr-by-staff">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">By staff</div>
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Staff</th><th className="text-right px-2 py-2">Leads</th><th className="text-right px-2 py-2">Answered</th><th className="text-right px-2 py-2">Late</th><th className="text-right px-2 py-2">Missed</th><th className="text-right px-2 py-2">Avg</th><th className="text-right px-4 py-2">Rate</th></tr></thead>
            <tbody>{d.by_staff.length === 0 && <tr><td colSpan={7} className="text-center py-8 text-xs text-muted-foreground">No lead alerts in this range.</td></tr>}{d.by_staff.map((s) => <tr key={s.assigned_to_name} className="border-t border-border" data-testid={`lr-staff-row-${s.assigned_to || "unassigned"}`}><td className="px-4 py-2 font-medium">{s.assigned_to_name}</td><td className="px-2 py-2 text-right">{s.leads}</td><td className="px-2 py-2 text-right text-emerald-700">{s.answered}</td><td className="px-2 py-2 text-right text-amber-700">{s.late}</td><td className="px-2 py-2 text-right text-red-700 font-semibold">{s.missed}</td><td className="px-2 py-2 text-right">{fmt(s.avg_seconds)}</td><td className="px-4 py-2 text-right">{s.answer_rate}%</td></tr>)}</tbody></table>
        </div>
        <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="lr-by-day">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">Daily</div>
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Date</th><th className="text-right px-2 py-2">Leads</th><th className="text-right px-2 py-2">Answered</th><th className="text-right px-2 py-2">Late</th><th className="text-right px-2 py-2">Missed</th><th className="text-right px-4 py-2">Avg</th></tr></thead>
            <tbody>{d.by_day.length === 0 && <tr><td colSpan={6} className="text-center py-8 text-xs text-muted-foreground">No data.</td></tr>}{d.by_day.map((x) => <tr key={x.date_ist} className="border-t border-border"><td className="px-4 py-2">{x.date_ist}</td><td className="px-2 py-2 text-right">{x.leads}</td><td className="px-2 py-2 text-right text-emerald-700">{x.answered}</td><td className="px-2 py-2 text-right text-amber-700">{x.late}</td><td className="px-2 py-2 text-right text-red-700 font-semibold">{x.missed}</td><td className="px-4 py-2 text-right">{fmt(x.avg_seconds)}</td></tr>)}</tbody></table>
        </div>
      </div>
      <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="lr-leads">
        <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">Lead by lead</div>
        <table className="w-full text-sm min-w-[820px]"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Received (IST)</th><th className="text-left px-2 py-2">Lead</th><th className="text-left px-2 py-2">Source</th><th className="text-left px-2 py-2">Assigned to</th><th className="text-left px-2 py-2">Responded by</th><th className="text-right px-2 py-2">Response</th><th className="text-left px-4 py-2">Status</th></tr></thead>
          <tbody>{d.leads.map((x) => <tr key={x.id} className="border-t border-border" data-testid={`lr-lead-${x.id}`}><td className="px-4 py-2 text-xs text-muted-foreground">{new Date(x.created_at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</td><td className="px-2 py-2"><Link to={`/admin/leads/${x.lead_id}`} className="text-brand hover:underline">{x.name}</Link><div className="text-[10px] text-muted-foreground">{x.phone}</div></td><td className="px-2 py-2 text-xs capitalize">{x.platform}</td><td className="px-2 py-2 text-xs">{x.assigned_to_name}{x.assignment_type ? <span className="text-muted-foreground"> · {x.assignment_type.replace("_", " ")}</span> : ""}</td><td className="px-2 py-2 text-xs">{x.responded_by || "—"}</td><td className="px-2 py-2 text-right">{fmt(x.response_seconds)}</td><td className="px-4 py-2"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${STATUS[x.status]}`}>{x.status}</span></td></tr>)}</tbody></table>
      </div>
      <TransferReport filters={f} />
      <PushDeliveryLog />
    </div>
  );
}
