import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { useAuth } from "@/context/AuthContext";
import { OutcomeDialog, RESULTS } from "./CommButtons";
import { Button } from "@/components/ui/button";
import { Phone, PhoneCall, MessageCircle, MessageSquareText, ShieldCheck, PencilLine, Trash2 } from "lucide-react";

const ICON = { call: Phone, wa_call: PhoneCall, wa_msg: MessageCircle, sms: MessageSquareText };
export const fmtDur = (s) => (s == null ? "—" : `${Math.floor(s / 60)}m ${s % 60}s`);
const fmtDT = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");

/** Communication history for a lead (or any filter) — read-only for employees, delete for admins */
export function CommHistory({ leadId, staffId, refreshKey, compact = false }) {
  const { user } = useAuth();
  const [items, setItems] = useState([]);
  const [pending, setPending] = useState(null);
  const isAdmin = ["super_admin", "admin"].includes(user?.role);
  const load = () => api.get("/comms", { params: { lead_id: leadId, staff_id: staffId } }).then((r) => setItems(r.data.items)).catch(() => setItems([]));
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [leadId, staffId, refreshKey]);
  const del = async (id) => { if (!(await confirmDelete("Communication History", "Delete this communication record? (admin action, logged)"))) return; await api.delete(`/comms/${id}`); load(); };

  return (
    <div className="space-y-2" data-testid="comm-history">
      {items.length === 0 && <div className="text-sm text-muted-foreground py-6 text-center" data-testid="comm-history-empty">No calls or messages recorded yet.</div>}
      {items.map((c) => {
        const Icon = ICON[c.channel] || Phone;
        const res = RESULTS.find((r) => r.key === c.result);
        return (
          <div key={c.id} className="rounded-lg border border-border bg-card p-3 text-sm" data-testid={`comm-row-${c.id}`}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 min-w-0">
                <span className={`h-8 w-8 shrink-0 rounded-full grid place-items-center ${c.channel.startsWith("wa") ? "bg-green-100 text-green-700" : "bg-brand-50 text-brand"}`}><Icon size={14} /></span>
                <div className="min-w-0">
                  <div className="font-medium truncate">{c.channel_label}{!leadId && <span className="text-muted-foreground font-normal"> · {c.lead_name} ({c.phone})</span>}</div>
                  <div className="text-[11px] text-muted-foreground">{fmtDT(c.started_at)} · {c.employee_name}{c.employee_code ? ` (${c.employee_code})` : ""}</div>
                </div>
              </div>
              <div className="flex items-center gap-1.5 flex-wrap">
                {c.status === "initiated" && <span className="text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 border border-amber-200" data-testid={`comm-pending-${c.id}`}>Outcome pending</span>}
                {res && <span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border ${res.cls}`} data-testid={`comm-result-chip-${c.id}`}>{res.label}</span>}
                {c.status === "sent" && <span className="text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded bg-sky-100 text-sky-800 border border-sky-200">Sent · status n/a</span>}
                {c.duration_seconds != null && <span className="text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border bg-muted inline-flex items-center gap-1" title={c.verified ? "Automatically verified duration" : "Manually entered duration (unverified)"}>{c.verified ? <ShieldCheck size={10} className="text-emerald-600" /> : <PencilLine size={10} />}{fmtDur(c.duration_seconds)} · {c.verified ? "verified" : "manual"}</span>}
              </div>
            </div>
            {(c.message || c.remarks) && <div className="mt-2 text-xs text-foreground/80 whitespace-pre-wrap">{c.message || c.remarks}</div>}
            {c.next_follow_up_date && <div className="mt-1 text-[11px] text-brand">Next follow-up: {c.next_follow_up_date.split("-").reverse().join("-")} {c.next_follow_up_time}</div>}
            {!compact && (
              <div className="mt-2 flex gap-1.5">
                {c.status === "initiated" && c.employee_id_ref === user?.id && <Button size="sm" variant="outline" className="h-7 text-xs" onClick={() => setPending(c)} data-testid={`comm-record-${c.id}`}>Record outcome</Button>}
                {isAdmin && <Button data-perm="delete" size="sm" variant="ghost" className="h-7 text-xs text-destructive" onClick={() => del(c.id)} data-testid={`comm-delete-${c.id}`}><Trash2 size={12} className="mr-1" />Delete</Button>}
              </div>
            )}
          </div>
        );
      })}
      {pending && <OutcomeDialog comm={pending} onClose={() => setPending(null)} onSaved={load} />}
    </div>
  );
}
