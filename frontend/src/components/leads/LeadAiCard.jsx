import { useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Sparkles, RefreshCw } from "lucide-react";

const PRI = { hot: "bg-red-100 text-red-700 border-red-200", warm: "bg-amber-100 text-amber-800 border-amber-200", cold: "bg-sky-100 text-sky-800 border-sky-200" };
const fmt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

/** AI summary + priority recommendation for a lead (auto-refreshed on updates, manual refresh here). */
export function LeadAiCard({ lead, onRefreshed }) {
  const [busy, setBusy] = useState(false);
  const refresh = async () => {
    setBusy(true);
    try { await api.post(`/leads/${lead.id}/ai-summary`); toast.success("AI summary refreshed"); onRefreshed?.(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <div className="rounded-xl border border-brand/30 bg-brand/5 p-4 mb-5" data-testid="lead-ai-card">
      <div className="flex items-start justify-between gap-2">
        <div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><Sparkles size={11} />Lead Management Agent</div>
        <div className="flex items-center gap-2">
          {lead.ai_priority && <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border ${PRI[lead.ai_priority] || ""}`} data-testid="lead-ai-priority">{lead.ai_priority}</span>}
          <Button size="sm" variant="ghost" className="h-7 text-xs" onClick={refresh} disabled={busy} data-testid="lead-ai-refresh"><RefreshCw size={12} className={`mr-1 ${busy ? "animate-spin" : ""}`} />{lead.ai_summary ? "Refresh" : "Generate AI summary"}</Button>
        </div>
      </div>
      {lead.ai_summary ? (
        <div className="mt-2 text-sm space-y-1">
          <p data-testid="lead-ai-summary">{lead.ai_summary}</p>
          {lead.ai_reason && <p className="text-xs text-muted-foreground">Why: {lead.ai_reason}</p>}
          {lead.ai_next_action && <p className="text-xs"><b>Next best action:</b> {lead.ai_next_action}</p>}
          <p className="text-[11px] text-muted-foreground">Updated {fmt(lead.ai_updated_at)} · based only on CRM records</p>
        </div>
      ) : <p className="mt-2 text-sm text-muted-foreground">No AI summary yet — it is generated automatically when the lead changes, or click Generate.</p>}
    </div>
  );
}
