import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Phone, ArrowRightLeft, GitCommitHorizontal, MapPinned, Bot } from "lucide-react";

const FILTERS = [["all", "All"], ["followup", "Follow-ups"], ["stage", "Stage changes"], ["transfer", "Transfers"], ["site_visit", "Site visits"]];
const fmt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "");
const ICON = { followup: Phone, stage: GitCommitHorizontal, transfer: ArrowRightLeft, site_visit: MapPinned };
const money = (v) => (v == null ? "" : `₹${Number(v).toLocaleString("en-IN")}`);

/** Chronological lead history (latest first) with filters. Earlier history is never removed. */
export function LeadActivity({ leadId, refreshKey }) {
  const [data, setData] = useState({ items: [], counts: {} });
  const [filter, setFilter] = useState("all");
  useEffect(() => { api.get(`/leads/${leadId}/activity`).then((r) => setData(r.data)).catch(() => {}); }, [leadId, refreshKey]);
  const items = data.items.filter((i) => filter === "all" || i.kind === filter);
  return (
    <div data-testid="lead-activity">
      <div className="flex flex-wrap gap-1 mb-4">
        {FILTERS.map(([k, l]) => <button key={k} type="button" onClick={() => setFilter(k)} className={`rounded-full px-3 py-1 text-xs border ${filter === k ? "bg-brand text-white border-brand" : "border-border text-muted-foreground hover:bg-muted"}`} data-testid={`activity-filter-${k}`}>{l}{k !== "all" ? ` (${data.counts[k] || 0})` : ` (${data.items.length})`}</button>)}
      </div>
      {items.length === 0 && <div className="text-sm text-muted-foreground py-8 text-center">No activity yet.</div>}
      <ol className="relative border-l border-border ml-3 space-y-4">
        {items.map((i, idx) => {
          const Icon = i.auto ? Bot : ICON[i.kind];
          return (
            <li key={`${i.kind}-${i.id || idx}`} className="ml-5" data-testid={`activity-item-${i.kind}`}>
              <span className="absolute -left-3 grid h-6 w-6 place-items-center rounded-full bg-card border border-border"><Icon size={12} className="text-brand" /></span>
              <div className="text-[11px] text-muted-foreground">{fmt(i.at)} · {i.by_name || "—"}</div>
              {i.kind === "followup" && (
                <div className="text-sm">
                  <div className="font-medium">{i.contact_method || "Follow-up"}{i.outcome_label ? ` · ${i.outcome_label}` : ""}{i.qualifying && <span className="ml-1 text-[10px] text-emerald-700 uppercase">qualifying</span>}</div>
                  {i.notes && <div className="text-muted-foreground mt-0.5 whitespace-pre-wrap">{i.notes}</div>}
                  {i.new_stage && <div className="text-xs mt-0.5">Stage: <b>{i.previous_stage_label || "—"}</b> → <b>{i.new_stage_label}</b></div>}
                  <div className="text-xs text-muted-foreground mt-0.5">Scheduled {i.scheduled}{i.next_follow_up ? ` · Next follow-up ${i.next_follow_up}` : ""}{i.next_action ? ` · ${i.next_action}` : ""} · {i.status}</div>
                </div>
              )}
              {i.kind === "stage" && <div className="text-sm">Stage changed: <b>{i.previous_stage_label || "—"}</b> → <b>{i.new_stage_label}</b>{i.note ? <span className="text-muted-foreground"> · {i.note}</span> : ""}</div>}
              {i.kind === "transfer" && <div className="text-sm">{i.auto ? "Auto-transferred" : "Transferred"}: <b>{i.from_name || "Unassigned"}</b> → <b>{i.to_name || "Unassigned"}</b>{i.reason ? <span className="text-muted-foreground"> · {i.reason}</span> : ""}</div>}
              {i.kind === "site_visit" && (
                <div className="text-sm">
                  <div className="font-medium">Site visit · {i.visit_date} {i.visit_time || ""} · <span className="uppercase text-[10px]">{(i.status || "").replace("_", "-")}</span>{i.field_executive_name ? ` · ${i.field_executive_name}` : ""}</div>
                  <ul className="text-xs text-muted-foreground mt-0.5">{(i.properties || []).map((p, k) => <li key={k}>• {p.title}{p.unit ? ` · ${p.unit}` : ""}{p.config ? ` · ${p.config}` : ""}{p.price ? ` · ${money(p.price)}` : ""}{i.booked_property_id === p.property_id ? " · BOOKED" : ""}</li>)}</ul>
                  {i.meeting_location && <div className="text-xs text-muted-foreground">Meet at {i.meeting_location}</div>}
                  {(i.feedback || []).map((f, k) => <div key={k} className="text-xs mt-0.5">Feedback · {f.title}: {f.customer_feedback || f.remarks}{f.rating ? ` (${f.rating}/5)` : ""}</div>)}
                  {(i.history || []).length > 1 && <div className="text-[11px] text-muted-foreground mt-0.5">{i.history.slice(1).map((h, k) => <div key={k}>{fmt(h.at)} · {h.by_name}: {h.action} {h.details}</div>)}</div>}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
