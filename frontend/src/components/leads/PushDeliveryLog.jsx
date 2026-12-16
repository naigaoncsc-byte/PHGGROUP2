import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Smartphone, FileSpreadsheet, ChevronDown, ChevronRight } from "lucide-react";

const STATUS = {
  delivered: ["Delivered", "bg-emerald-100 text-emerald-800"], quiet_hours: ["Quiet hours", "bg-amber-100 text-amber-800"], no_device: ["No device", "bg-slate-100 text-slate-700"],
  expired: ["Expired", "bg-orange-100 text-orange-800"], failed: ["Failed", "bg-red-100 text-red-800"],
};
const KIND = { noon_followup_check: "Noon follow-up check (managers)", overdue_followups: "Morning overdue follow-ups", undelivered_warning: "Admin warning · nobody reached", escalation: "Escalation", meta_lead: "New Meta lead", website_lead: "New website lead", meta_lead_repeat: "Repeat Meta enquiry", website_lead_repeat: "Repeat website enquiry" };
const ist = (s) => new Date(s).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });

export function PushDeliveryLog() {
  const { user } = useAuth();
  const [date, setDate] = useState(today());
  const [d, setD] = useState(null);
  const [open, setOpen] = useState({});
  const [exporting, setExporting] = useState(false);
  const isAdmin = ["super_admin", "admin"].includes(user?.role);
  useEffect(() => {
    if (!isAdmin) return;
    api.get("/push/delivery-log", { params: { date } }).then((r) => setD(r.data)).catch(() => setD({ error: true }));
  }, [date, isAdmin]);
  if (!isAdmin || !d || d.error) return null;
  const exportXlsx = async () => {
    setExporting(true);
    try {
      const res = await api.get("/push/delivery-log/export", { params: { date }, responseType: "blob" });
      const url = URL.createObjectURL(res.data); const a = document.createElement("a"); a.href = url; a.download = `push-delivery-log_${date}.xlsx`; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
    } catch { toast.error("Could not export log"); } finally { setExporting(false); }
  };
  const T = d.totals;
  return (
    <div className="space-y-4" data-testid="push-delivery-log">
      <div className="flex items-end justify-between flex-wrap gap-2">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand inline-flex items-center gap-1"><Smartphone size={11} />Phone alerts</div><h2 className="font-display text-2xl leading-tight">Push Delivery Log</h2><p className="text-xs text-muted-foreground">Which staff phones received each lead alert, which were silenced by quiet hours, had no phone registered, or failed — and why.</p></div>
        <div className="flex items-center gap-2">
          <Input type="date" className="w-36 h-8" value={date} onChange={(e) => setDate(e.target.value)} data-testid="pdl-date" />
          <Button size="sm" variant="outline" onClick={exportXlsx} disabled={exporting} data-testid="pdl-export"><FileSpreadsheet size={13} className="mr-1" />Excel</Button>
        </div>
      </div>
      <div className="grid gap-3 grid-cols-3 md:grid-cols-6">
        {[["Alerts", T.alerts, "", "alerts"], ["Delivered", T.delivered, "text-emerald-700", "delivered"], ["Quiet hours", T.quiet_hours, "text-amber-700", "quiet"], ["No device", T.no_device, "text-slate-600", "no-device"], ["Failed", T.failed + T.expired, "text-red-700", "failed"], ["Nobody reached", T.unreached, "text-red-700 font-semibold", "unreached"]].map(([l, v, c, k]) => (
          <div key={l} className="rounded-xl border border-border bg-card px-4 py-2" data-testid={`pdl-card-${k}`}><div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">{l}</div><div className={`font-display text-xl ${c}`}>{v}</div></div>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-5">
        <div className="rounded-xl border border-border bg-card overflow-x-auto lg:col-span-2" data-testid="pdl-by-staff">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">By staff</div>
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Staff</th><th className="text-right px-2 py-2">Got it</th><th className="text-right px-2 py-2">Quiet</th><th className="text-right px-2 py-2">No device</th><th className="text-right px-4 py-2">Failed</th></tr></thead>
            <tbody>{d.by_staff.length === 0 && <tr><td colSpan={5} className="text-center py-8 text-xs text-muted-foreground">No phone alerts on this day.</td></tr>}{d.by_staff.map((s) => <tr key={s.staff_id} className="border-t border-border" data-testid={`pdl-staff-row-${s.staff_id}`}><td className="px-4 py-2"><div className="font-medium">{s.staff_name}</div><div className="text-[10px] text-muted-foreground capitalize">{s.role.replace(/_/g, " ")}</div></td><td className="px-2 py-2 text-right text-emerald-700">{s.delivered}</td><td className="px-2 py-2 text-right text-amber-700 font-semibold">{s.quiet_hours}</td><td className="px-2 py-2 text-right text-slate-600">{s.no_device}</td><td className="px-4 py-2 text-right text-red-700">{s.failed + s.expired}</td></tr>)}</tbody></table>
        </div>
        <div className="rounded-xl border border-border bg-card lg:col-span-3" data-testid="pdl-alerts">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">Alert by alert</div>
          {d.alerts.length === 0 && <div className="text-center py-8 text-xs text-muted-foreground">No lead alerts were pushed on this day.</div>}
          <div className="divide-y divide-border">{d.alerts.map((a) => {
            const k = a.alert_id || a.at; const isOpen = !!open[k];
            return (
              <div key={k} data-testid={`pdl-alert-${a.alert_id}`}>
                <button type="button" onClick={() => setOpen({ ...open, [k]: !isOpen })} className="w-full flex flex-wrap items-center gap-2 px-4 py-2 text-left text-sm hover:bg-muted/40" data-testid={`pdl-alert-toggle-${a.alert_id}`}>
                  {isOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}<span className="text-xs text-muted-foreground">{ist(a.at)}</span>
                  {a.lead_id ? <Link to={`/admin/leads/${a.lead_id}`} onClick={(e) => e.stopPropagation()} className="text-brand hover:underline font-medium">{a.lead_name || a.lead_code || "Lead"}</Link> : <span className="font-medium">{a.lead_name}</span>}
                  <span className={`text-[10px] uppercase tracking-widest ${a.kind === "undelivered_warning" ? "text-red-700 font-semibold" : "text-muted-foreground"}`}>{KIND[a.kind] || a.kind}</span>
                  {a.admin_warned && <span className="text-[10px] px-1.5 py-0.5 rounded bg-red-100 text-red-800" data-testid={`pdl-unreached-${a.alert_id}`}>Nobody reached · admins warned</span>}
                  <span className="ml-auto flex gap-1 text-[10px]">{["delivered", "quiet_hours", "no_device", "failed"].filter((s) => a[s]).map((s) => <span key={s} className={`px-1.5 py-0.5 rounded ${STATUS[s][1]}`}>{a[s]} {STATUS[s][0]}</span>)}</span>
                </button>
                {isOpen && <table className="w-full text-xs mb-2"><tbody>{a.recipients.map((r, i) => <tr key={i} className="border-t border-border/60" data-testid={`pdl-recipient-${a.alert_id}-${r.user_id}`}><td className="pl-10 pr-2 py-1.5 font-medium">{r.user_name}<span className="text-muted-foreground capitalize"> · {r.role.replace(/_/g, " ")}</span></td><td className="px-2 py-1.5 text-muted-foreground">{r.device || "—"}</td><td className="px-2 py-1.5"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${STATUS[r.status]?.[1]}`}>{STATUS[r.status]?.[0] || r.status}</span></td><td className="px-4 py-1.5 text-muted-foreground">{r.reason}</td></tr>)}</tbody></table>}
              </div>
            );
          })}</div>
        </div>
      </div>
    </div>
  );
}
