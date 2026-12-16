import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { ArrowRightLeft } from "lucide-react";

const TYPE = { auto_transfer: ["Auto-transfer", "bg-amber-100 text-amber-800"], escalation_transfer: ["Escalation transfer", "bg-red-100 text-red-800"] };

export function TransferReport({ filters }) {
  const [d, setD] = useState(null);
  useEffect(() => {
    api.get("/lead-transfer-report", { params: Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) }).then((r) => setD(r.data)).catch(() => setD({ error: true }));
  }, [filters]);
  if (!d) return null;
  if (d.error) return null;
  const T = d.totals;
  return (
    <div className="space-y-4" data-testid="transfer-report">
      <div className="flex items-end justify-between flex-wrap gap-2">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand inline-flex items-center gap-1"><ArrowRightLeft size={11} />Lead movement</div><h2 className="font-display text-2xl leading-tight">Transfer Report</h2><p className="text-xs text-muted-foreground">Leads moved by the auto-transfer timer and by escalation (missed alerts), per staff member who lost the lead.</p></div>
        <div className="flex gap-3 text-sm">
          {[["Escalations", T.escalations, "text-red-700", "escalations"], ["Escalation transfers", T.escalation_transfers, "text-red-700", "escalation-transfers"], ["Auto-transfers", T.auto_transfers, "text-amber-700", "auto-transfers"]].map(([l, v, c, k]) => <div key={l} className="rounded-xl border border-border bg-card px-4 py-2" data-testid={`tr-card-${k}`}><div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground">{l}</div><div className={`font-display text-xl ${c}`}>{v}</div></div>)}
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="tr-by-staff">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">By staff</div>
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Staff</th><th className="text-right px-2 py-2">Escalations</th><th className="text-right px-2 py-2">Lost (escalation)</th><th className="text-right px-2 py-2">Lost (timer)</th><th className="text-right px-4 py-2">Received</th></tr></thead>
            <tbody>{d.by_staff.length === 0 && <tr><td colSpan={5} className="text-center py-8 text-xs text-muted-foreground">No transfers in this range.</td></tr>}{d.by_staff.map((s) => <tr key={s.staff_id || s.staff_name} className="border-t border-border" data-testid={`tr-staff-row-${s.staff_id || "unassigned"}`}><td className="px-4 py-2 font-medium">{s.staff_name}</td><td className="px-2 py-2 text-right text-red-700">{s.escalations}</td><td className="px-2 py-2 text-right text-red-700 font-semibold">{s.escalation_transfers}</td><td className="px-2 py-2 text-right text-amber-700 font-semibold">{s.auto_transfers}</td><td className="px-4 py-2 text-right text-emerald-700">{s.received}</td></tr>)}</tbody></table>
        </div>
        <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="tr-by-day">
          <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">Daily</div>
          <table className="w-full text-sm"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">Date</th><th className="text-right px-2 py-2">Escalations</th><th className="text-right px-2 py-2">Escalation transfers</th><th className="text-right px-4 py-2">Auto-transfers</th></tr></thead>
            <tbody>{d.by_day.length === 0 && <tr><td colSpan={4} className="text-center py-8 text-xs text-muted-foreground">No data.</td></tr>}{d.by_day.map((x) => <tr key={x.date_ist} className="border-t border-border"><td className="px-4 py-2">{x.date_ist}</td><td className="px-2 py-2 text-right text-red-700">{x.escalations || 0}</td><td className="px-2 py-2 text-right text-red-700 font-semibold">{x.escalation_transfers}</td><td className="px-4 py-2 text-right text-amber-700 font-semibold">{x.auto_transfers}</td></tr>)}</tbody></table>
        </div>
      </div>
      <div className="rounded-xl border border-border bg-card overflow-x-auto" data-testid="tr-items">
        <div className="px-4 py-3 text-[10px] uppercase tracking-[0.2em] text-brand border-b border-border">Transfer by transfer</div>
        <table className="w-full text-sm min-w-[820px]"><thead className="text-[10px] uppercase tracking-widest text-muted-foreground"><tr><th className="text-left px-4 py-2">When (IST)</th><th className="text-left px-2 py-2">Lead</th><th className="text-left px-2 py-2">Type</th><th className="text-left px-2 py-2">From</th><th className="text-left px-2 py-2">To</th><th className="text-left px-4 py-2">Reason</th></tr></thead>
          <tbody>{d.items.length === 0 && <tr><td colSpan={6} className="text-center py-8 text-xs text-muted-foreground">No transfers in this range.</td></tr>}{d.items.map((x) => <tr key={x.id} className="border-t border-border" data-testid={`tr-item-${x.id}`}><td className="px-4 py-2 text-xs text-muted-foreground">{new Date(x.at).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</td><td className="px-2 py-2"><Link to={`/admin/leads/${x.lead_id}`} className="text-brand hover:underline">{x.lead_name}</Link></td><td className="px-2 py-2"><span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${TYPE[x.type]?.[1]}`}>{TYPE[x.type]?.[0] || x.type}</span></td><td className="px-2 py-2 text-xs">{x.from_name}</td><td className="px-2 py-2 text-xs">{x.to_name || "Admin pool"}</td><td className="px-4 py-2 text-xs text-muted-foreground">{x.reason}</td></tr>)}</tbody></table>
      </div>
    </div>
  );
}
