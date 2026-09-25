import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Plus, Pencil, UserCog, CheckCircle2, RotateCcw, ArrowRightLeft, History } from "lucide-react";
import { fmtDateTimeIST } from "./taskMeta";

const ACTION_META = {
  created: { label: "Created", icon: Plus, cls: "bg-sky-100 text-sky-700" },
  edited: { label: "Edited", icon: Pencil, cls: "bg-amber-100 text-amber-700" },
  reassigned: { label: "Reassigned", icon: UserCog, cls: "bg-violet-100 text-violet-700" },
  status_changed: { label: "Status changed", icon: ArrowRightLeft, cls: "bg-slate-100 text-slate-700" },
  completed: { label: "Completed", icon: CheckCircle2, cls: "bg-emerald-100 text-emerald-700" },
  reopened: { label: "Reopened", icon: RotateCcw, cls: "bg-orange-100 text-orange-700" },
};

export function TaskHistoryDialog({ task, onClose }) {
  const items = [...(task?.history || [])].reverse();
  return (
    <Dialog open={!!task} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto" data-testid="task-history-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2"><History size={18} className="text-brand" />Activity history</DialogTitle>
          <DialogDescription className="line-clamp-2">{task?.title}</DialogDescription>
        </DialogHeader>
        <ol className="relative border-l border-border ml-3 space-y-4 py-1">
          {items.length === 0 && <li className="pl-5 text-sm text-muted-foreground">No activity yet.</li>}
          {items.map((h, i) => {
            const m = ACTION_META[h.action] || ACTION_META.edited;
            const Icon = m.icon;
            return (
              <li key={i} className="pl-6 relative" data-testid={`task-history-item-${i}`}>
                <span className={`absolute -left-[13px] top-0 w-6 h-6 rounded-full grid place-items-center ${m.cls}`}><Icon size={12} /></span>
                <div className="text-sm font-medium">{m.label}{h.details ? <span className="text-muted-foreground font-normal"> · {h.details}</span> : null}</div>
                <div className="text-xs text-muted-foreground mt-0.5">{h.by_name || "—"} · {fmtDateTimeIST(h.at)} IST</div>
              </li>
            );
          })}
        </ol>
      </DialogContent>
    </Dialog>
  );
}
