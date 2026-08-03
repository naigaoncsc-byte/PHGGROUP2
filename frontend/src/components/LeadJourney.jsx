import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { UserPlus, Phone, RefreshCcw, MapPin, ClipboardCheck, FileSignature, Files, Landmark, BadgeIndianRupee, KeyRound, CheckCircle2, Circle, ArrowRight, XCircle } from "lucide-react";
import { toast } from "sonner";

const STEP_ICON = {
  new: UserPlus,
  contacted: Phone,
  follow_up: RefreshCcw,
  site_visit: MapPin,
  booking: ClipboardCheck,
  sale_agreement: FileSignature,
  loan_documentation: Files,
  loan_sanction: Landmark,
  loan_disbursement: BadgeIndianRupee,
  key_handover: KeyRound,
};

export default function LeadJourney({ leadId, onAdvanced }) {
  const [data, setData] = useState(null);
  const [dlg, setDlg] = useState(null); // { to, label } | null
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get(`/leads/${leadId}/journey`);
      setData(data);
    } catch {
      setData(null);
    }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [leadId]);

  const advance = async () => {
    setBusy(true);
    try {
      await api.post(`/leads/${leadId}/advance-journey`, { to: dlg.to, note });
      toast.success(`Advanced to ${dlg.label}`);
      setDlg(null); setNote("");
      await load();
      onAdvanced && onAdvanced();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed to advance");
    } finally { setBusy(false); }
  };

  const markLost = async () => {
    const reason = window.prompt("Why is this lead marked lost?");
    if (!reason) return;
    setBusy(true);
    try {
      await api.post(`/leads/${leadId}/advance-journey`, { to: "lost", note: reason });
      toast.success("Marked as lost");
      await load();
      onAdvanced && onAdvanced();
    } catch (e) {
      toast.error(e.response?.data?.detail || "Failed");
    } finally { setBusy(false); }
  };

  if (!data) return <div className="text-muted-foreground text-sm">Loading journey…</div>;

  const nextStep = data.steps.find((s) => s.status === "current" && s.key !== "key_handover");
  const nextKey = (() => {
    const idx = data.steps.findIndex((s) => s.status === "current");
    return idx >= 0 && idx < data.steps.length - 1 ? data.steps[idx + 1] : null;
  })();

  return (
    <div className="space-y-6" data-testid="lead-journey">
      {/* Progress bar */}
      <div className="rounded-xl border border-border bg-card p-4 md:p-5">
        <div className="flex items-center justify-between mb-2">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Purchase journey</div>
            <div className="font-display text-xl mt-0.5">
              {data.is_lost ? "Lead marked lost" : `Stage ${data.steps.findIndex((s) => s.status === "current") + 1} of ${data.steps.length}`}
            </div>
          </div>
          <div className="text-right">
            <div className="font-display text-3xl font-bold text-brand" data-testid="journey-progress">{data.progress_pct}%</div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground">complete</div>
          </div>
        </div>
        <div className="h-2 bg-muted rounded-full overflow-hidden">
          <div
            className={`h-full transition-all duration-500 ${data.is_lost ? "bg-red-500" : "bg-gradient-to-r from-brand to-gold"}`}
            style={{ width: `${data.progress_pct}%` }}
          />
        </div>
        {nextKey && !data.is_lost && (
          <div className="mt-3 flex items-center justify-between flex-wrap gap-2">
            <div className="text-sm text-muted-foreground">Next up: <span className="font-medium text-foreground">{nextKey.label}</span></div>
            <div className="flex gap-2">
              <Button size="sm" onClick={() => setDlg({ to: nextKey.key, label: nextKey.label })} className="bg-brand text-white hover:bg-brand-600" data-testid="advance-next">
                Advance to {nextKey.label} <ArrowRight size={12} className="ml-1" />
              </Button>
              {!data.is_lost && <Button size="sm" variant="outline" onClick={markLost} disabled={busy} data-testid="mark-lost"><XCircle size={12} className="mr-1 text-red-600" />Mark lost</Button>}
            </div>
          </div>
        )}
      </div>

      {/* Vertical stepper */}
      <ol className="relative border-l-2 border-border ml-3 space-y-6">
        {data.steps.map((step, i) => {
          const Icon = STEP_ICON[step.key] || Circle;
          const isCurrent = step.status === "current";
          const isDone = step.status === "completed";
          const nextIdx = data.steps.findIndex((s) => s.status === "current");
          const canJumpHere = !data.is_lost && i > nextIdx && step.status === "pending";
          return (
            <li key={step.key} className="ml-8" data-testid={`journey-step-${step.key}`}>
              <span className={`absolute -left-[17px] w-8 h-8 rounded-full border-2 border-white grid place-items-center shadow-sm ${
                isDone ? "bg-emerald-500 text-white" :
                isCurrent ? "bg-brand text-white ring-4 ring-brand/25" :
                "bg-muted text-muted-foreground"
              }`}>
                {isDone ? <CheckCircle2 size={16} /> : <Icon size={14} />}
              </span>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-[9px] uppercase tracking-widest text-muted-foreground font-mono">{String(i + 1).padStart(2, "0")}</span>
                    <span className={`font-medium ${isCurrent ? "text-brand" : ""}`}>{step.label}</span>
                    {isCurrent && <span className="text-[9px] uppercase tracking-widest bg-brand text-white px-1.5 py-0.5 rounded">Current</span>}
                    {isDone && <span className="text-[9px] uppercase tracking-widest bg-emerald-100 text-emerald-800 px-1.5 py-0.5 rounded">Done</span>}
                  </div>
                  {step.note && <div className="text-xs text-muted-foreground mt-1 max-w-[560px]">{step.note}</div>}
                  {step.at && (
                    <div className="text-[10px] text-muted-foreground mt-1">
                      {new Date(step.at).toLocaleString()} {step.by_name && `· ${step.by_name}`}
                    </div>
                  )}
                </div>
                {canJumpHere && (
                  <Button size="sm" variant="outline" onClick={() => setDlg({ to: step.key, label: step.label })} data-testid={`jump-${step.key}`}>
                    Jump here <ArrowRight size={12} className="ml-1" />
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ol>

      <Dialog open={!!dlg} onOpenChange={(o) => !o && setDlg(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Advance to {dlg?.label}</DialogTitle></DialogHeader>
          <div className="space-y-3">
            <p className="text-sm text-muted-foreground">This action is forward-only. Add a note describing what happened at this stage.</p>
            <div>
              <Label>Note <span className="text-muted-foreground text-xs">(optional but recommended)</span></Label>
              <Textarea rows={4} value={note} onChange={(e) => setNote(e.target.value)} placeholder={`e.g. Token amount received · ₹1L · Cheque #1234`} data-testid="journey-note" />
            </div>
          </div>
          <DialogFooter>
            <Button variant="outline" onClick={() => setDlg(null)}>Cancel</Button>
            <Button onClick={advance} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="advance-submit">{busy ? "Saving…" : "Advance"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
