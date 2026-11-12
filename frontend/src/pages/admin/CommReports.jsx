import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { PhoneCall, Search } from "lucide-react";
import { CommHistory, fmtDur } from "@/components/comms/CommHistory";

const ALLOWED = ["super_admin", "admin", "senior_manager", "manager", "team_leader"];

export default function CommReports() {
  const { user } = useAuth();
  const [period, setPeriod] = useState("daily");
  const [date, setDate] = useState(() => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }));
  const [data, setData] = useState({ rows: [], totals: {} });
  const [staff, setStaff] = useState(null);
  const [leadQ, setLeadQ] = useState("");
  const [leads, setLeads] = useState([]);
  const [lead, setLead] = useState(null);
  const allowed = user && ALLOWED.includes(user.role);

  useEffect(() => {
    if (!allowed) return;
    api.get("/comms/report", { params: { period, date } }).then((r) => setData(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  }, [period, date, allowed]);
  useEffect(() => {
    if (leadQ.trim().length < 2) { setLeads([]); return; }
    const t = setTimeout(() => api.get("/leads", { params: { search: leadQ } }).then((r) => setLeads((r.data || []).slice(0, 8))).catch(() => setLeads([])), 300);
    return () => clearTimeout(t);
  }, [leadQ]);

  if (!allowed) return <div className="rounded-xl border border-border bg-card p-8 text-center text-muted-foreground" data-testid="comm-reports-forbidden">Call reports are available to managers and admins only.</div>;
  const t = data.totals || {};
  return (
    <div className="space-y-4" data-testid="comm-reports-page">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand">Communication</div><h1 className="font-display text-3xl sm:text-4xl leading-tight">Call &amp; WhatsApp Reports</h1><p className="text-sm text-muted-foreground">{data.is_admin ? "All employees" : "Your reporting team"} · {data.start?.split("-").reverse().join("-")} → {data.end?.split("-").reverse().join("-")}</p></div>
        <div className="flex items-end gap-2 flex-wrap">
          <Tabs value={period} onValueChange={setPeriod}><TabsList>{["daily", "weekly", "monthly"].map((p) => <TabsTrigger key={p} value={p} className="capitalize" data-testid={`comm-period-${p}`}>{p}</TabsTrigger>)}</TabsList></Tabs>
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="h-9 w-[160px]" data-testid="comm-report-date" />
        </div>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2">
        {[["Total calls", t.total_calls], ["Answered", t.answered, "text-emerald-700"], ["Unanswered", t.unanswered, "text-orange-700"], ["WA calls", t.wa_calls], ["WA messages", t.wa_messages, "text-green-700"], ["SMS", t.sms], ["Talk time", fmtDur(t.duration_seconds || 0)]].map(([l, v, c]) => (
          <div key={l} className="rounded-lg border border-border bg-card px-3 py-2.5" data-testid={`comm-total-${l.toLowerCase().replace(/ /g, "-")}`}><div className={`text-xl font-semibold leading-none ${c || ""}`}>{v ?? 0}</div><div className="text-[10px] uppercase tracking-widest mt-1 text-muted-foreground">{l}</div></div>
        ))}
      </div>
      <div className="rounded-xl border border-border bg-card overflow-hidden" data-testid="comm-report-table">
        <div className="overflow-x-auto"><table className="w-full text-sm min-w-[820px]">
          <thead className="text-[10px] uppercase tracking-widest text-muted-foreground bg-muted/40"><tr><th className="text-left px-4 py-2">Employee</th><th className="text-right px-3 py-2">Calls</th><th className="text-right px-3 py-2">Answered</th><th className="text-right px-3 py-2">Unanswered</th><th className="text-right px-3 py-2">Pending</th><th className="text-right px-3 py-2">WA calls</th><th className="text-right px-3 py-2">WA msgs</th><th className="text-right px-3 py-2">SMS</th><th className="text-right px-3 py-2">Talk time</th><th className="text-right px-3 py-2">Leads</th><th className="px-3 py-2" /></tr></thead>
          <tbody>
            {data.rows.length === 0 && <tr><td colSpan={11} className="px-4 py-8 text-center text-muted-foreground" data-testid="comm-report-empty">No communication recorded in this period.</td></tr>}
            {data.rows.map((r) => (
              <tr key={r.employee_id} className="border-t border-border" data-testid={`comm-report-row-${r.employee_id}`}>
                <td className="px-4 py-2"><div className="font-medium">{r.name}</div><div className="text-[10px] text-muted-foreground">{r.employee_code}</div></td>
                <td className="px-3 py-2 text-right">{r.total_calls}</td><td className="px-3 py-2 text-right text-emerald-700">{r.answered}</td><td className="px-3 py-2 text-right text-orange-700">{r.unanswered}</td><td className="px-3 py-2 text-right text-amber-700">{r.pending_outcome}</td>
                <td className="px-3 py-2 text-right">{r.wa_calls}</td><td className="px-3 py-2 text-right">{r.wa_messages}</td><td className="px-3 py-2 text-right">{r.sms}</td><td className="px-3 py-2 text-right">{fmtDur(r.duration_seconds)}</td><td className="px-3 py-2 text-right">{r.unique_leads}</td>
                <td className="px-3 py-2 text-right"><Button size="sm" variant="ghost" className="h-7 text-xs" onClick={() => { setStaff(r); setLead(null); }} data-testid={`comm-report-view-${r.employee_id}`}>History</Button></td>
              </tr>
            ))}
          </tbody></table></div>
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-border bg-card p-4" data-testid="comm-customer-history">
          <div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-2 inline-flex items-center gap-1"><Search size={11} />Customer-wise history</div>
          <Input value={leadQ} onChange={(e) => setLeadQ(e.target.value)} placeholder="Search customer by name or mobile…" data-testid="comm-lead-search" />
          {leads.length > 0 && !lead && <div className="mt-2 divide-y divide-border rounded-md border border-border">{leads.map((l) => <button type="button" key={l.id} onClick={() => { setLead(l); setStaff(null); setLeads([]); }} className="w-full text-left px-3 py-2 text-sm hover:bg-muted" data-testid={`comm-lead-opt-${l.id}`}>{l.name} <span className="text-muted-foreground">· {l.phone} · {l.lead_code}</span></button>)}</div>}
          {lead && <div className="mt-3"><div className="flex items-center justify-between mb-2"><div className="font-medium">{lead.name} · {lead.phone}</div><button type="button" className="text-xs text-brand underline" onClick={() => setLead(null)}>clear</button></div><CommHistory leadId={lead.id} compact /></div>}
        </div>
        <div className="rounded-xl border border-border bg-card p-4" data-testid="comm-staff-history">
          <div className="text-[10px] uppercase tracking-[0.2em] text-brand mb-2 inline-flex items-center gap-1"><PhoneCall size={11} />{staff ? `${staff.name} — recent activity` : "Employee history"}</div>
          {staff ? <CommHistory staffId={staff.employee_id} compact /> : <div className="text-sm text-muted-foreground py-6 text-center">Pick “History” on an employee row.</div>}
        </div>
      </div>
    </div>
  );
}
