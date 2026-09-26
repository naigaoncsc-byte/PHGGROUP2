import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Plus, Pencil, UserCog, ArrowRightLeft, Flag, History, MessageSquareText } from "lucide-react";
import { fmtDT, fmtD, fmtT } from "./fuMeta";

const META = {
  created: { label: "Created", icon: Plus, cls: "bg-sky-100 text-sky-700" },
  edited: { label: "Edited", icon: Pencil, cls: "bg-amber-100 text-amber-700" },
  reassigned: { label: "Reassigned", icon: UserCog, cls: "bg-violet-100 text-violet-700" },
  stage_changed: { label: "Stage changed", icon: Flag, cls: "bg-emerald-100 text-emerald-700" },
  status_changed: { label: "Status changed", icon: ArrowRightLeft, cls: "bg-slate-100 text-slate-700" },
};

export function FollowUpHistoryDialog({ followUp, onClose }) {
  const items = [...(followUp?.history || [])].sort((a, b) => (a.at < b.at ? 1 : -1));
  return (
    <Dialog open={!!followUp} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto" data-testid="fu-history-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2"><History size={18} className="text-brand" />Follow-up history</DialogTitle>
          <DialogDescription>{followUp?.lead_name} · {fmtD(followUp?.follow_up_date)} {fmtT(followUp?.follow_up_time)}</DialogDescription>
        </DialogHeader>
        {followUp?.conversation && (
          <div className="rounded-lg bg-muted/50 border border-border p-3 text-sm" data-testid="fu-history-conversation">
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground flex items-center gap-1 mb-1"><MessageSquareText size={11} />Conversation</div>
            <p className="whitespace-pre-line">{followUp.conversation}</p>
            {followUp.next_action && <p className="mt-2 text-xs"><span className="text-muted-foreground">Next action:</span> {followUp.next_action}{followUp.next_follow_up_date ? ` · ${fmtD(followUp.next_follow_up_date)} ${fmtT(followUp.next_follow_up_time)}` : ""}</p>}
          </div>
        )}
        <ol className="relative border-l border-border ml-3 space-y-4 py-1">
          {items.length === 0 && <li className="pl-5 text-sm text-muted-foreground">No activity yet.</li>}
          {items.map((h, i) => { const m = META[h.action] || META.edited; const Icon = m.icon; return (
            <li key={i} className="pl-6 relative" data-testid={`fu-history-item-${i}`}>
              <span className={`absolute -left-[13px] top-0 w-6 h-6 rounded-full grid place-items-center ${m.cls}`}><Icon size={12} /></span>
              <div className="text-sm font-medium">{m.label}{h.details ? <span className="text-muted-foreground font-normal"> · {h.details}</span> : null}</div>
              <div className="text-xs text-muted-foreground mt-0.5">{h.by_name || "—"} · {fmtDT(h.at)} IST</div>
            </li>); })}
        </ol>
      </DialogContent>
    </Dialog>
  );
}
