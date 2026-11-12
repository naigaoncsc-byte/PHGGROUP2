import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { PhoneCall, Plus, Trash2, Clock, User, Loader2 } from "lucide-react";
import { toast } from "sonner";
import DatePicker from "@/components/DatePicker";

const OUTCOMES = [
  { v: "interested", label: "Interested", cls: "bg-emerald-100 text-emerald-700 border-emerald-200" },
  { v: "follow_up", label: "Follow-up needed", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  { v: "not_interested", label: "Not interested", cls: "bg-red-100 text-red-700 border-red-200" },
  { v: "no_answer", label: "No answer", cls: "bg-sky-100 text-sky-700 border-sky-200" },
  { v: "converted", label: "Converted", cls: "bg-gold/20 text-gold-dark border-gold/40" },
  { v: "other", label: "Other", cls: "bg-muted text-muted-foreground" },
];

function today() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/**
 * CallHistoryDialog
 * Props:
 *   open        (bool)
 *   onOpenChange (bool) => void
 *   entityType  'lead' | 'customer'
 *   entityId    string
 *   entityName  string — used in the header
 */
export default function CallHistoryDialog({ open, onOpenChange, entityType, entityId, entityName }) {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ call_date: today(), notes: "", duration_minutes: 0, outcome: "follow_up" });

  const load = async () => {
    if (!entityId) return;
    setLoading(true);
    try {
      const { data } = await api.get("/call-logs", { params: { entity_type: entityType, entity_id: entityId } });
      setLogs(data);
    } catch {
      setLogs([]);
    } finally { setLoading(false); }
  };

  useEffect(() => {
    if (open) {
      setForm({ call_date: today(), notes: "", duration_minutes: 0, outcome: "follow_up" });
      load();
    }
    // eslint-disable-next-line
  }, [open, entityId]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.notes.trim()) {
      toast.error("Please enter what the customer said");
      return;
    }
    setBusy(true);
    try {
      await api.post("/call-logs", {
        entity_type: entityType,
        entity_id: entityId,
        call_date: form.call_date,
        notes: form.notes.trim(),
        duration_minutes: Number(form.duration_minutes) || 0,
        outcome: form.outcome,
      });
      toast.success("Call logged");
      setForm({ call_date: today(), notes: "", duration_minutes: 0, outcome: "follow_up" });
      load();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to log call");
    } finally { setBusy(false); }
  };

  const del = async (id) => {
    if (!(await confirmDelete("Call History", "Delete this call log?"))) return;
    try {
      await api.delete(`/call-logs/${id}`);
      toast.success("Deleted");
      load();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Delete failed");
    }
  };

  const outcomeMeta = (v) => OUTCOMES.find((o) => o.v === v) || OUTCOMES[5];

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto" data-testid="call-history-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2">
            <PhoneCall size={20} className="text-brand" /> Call History — {entityName || "—"}
          </DialogTitle>
          <p className="text-xs text-muted-foreground mt-1">Log every conversation with this {entityType} — date, what they said, next steps.</p>
        </DialogHeader>

        {/* Add form */}
        <form onSubmit={submit} className="rounded-lg border border-border bg-muted/30 p-4 space-y-3" data-testid="call-log-form">
          <div className="grid md:grid-cols-3 gap-3">
            <div>
              <Label className="text-xs">Date of call</Label>
              <DatePicker
                value={form.call_date}
                onChange={(v) => setForm({ ...form, call_date: v })}
                placeholder="Pick date"
                testid="cl-date"
              />
            </div>
            <div>
              <Label className="text-xs">Duration (min)</Label>
              <Input type="number" min="0" value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} data-testid="cl-duration" />
            </div>
            <div>
              <Label className="text-xs">Outcome</Label>
              <Select value={form.outcome} onValueChange={(v) => setForm({ ...form, outcome: v })}>
                <SelectTrigger data-testid="cl-outcome"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {OUTCOMES.map((o) => <SelectItem key={o.v} value={o.v}>{o.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div>
            <Label className="text-xs">What did the {entityType} say?</Label>
            <Textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} placeholder="e.g. Interested in 2BHK, budget 55L, wants to visit Sunday" data-testid="cl-notes" required />
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="cl-submit">
              {busy ? <Loader2 size={14} className="mr-2 animate-spin" /> : <Plus size={14} className="mr-2" />}
              {busy ? "Saving…" : "Log call"}
            </Button>
          </div>
        </form>

        {/* Timeline */}
        <div className="mt-2">
          <div className="text-xs uppercase tracking-widest text-brand mb-3 flex items-center gap-2">
            <Clock size={12} /> Timeline · {logs.length} call{logs.length !== 1 ? "s" : ""}
          </div>
          {loading ? (
            <div className="py-8 text-center text-sm text-muted-foreground">Loading…</div>
          ) : logs.length === 0 ? (
            <div className="py-8 text-center text-sm text-muted-foreground border border-dashed border-border rounded-lg">
              No calls logged yet. Log the first conversation above.
            </div>
          ) : (
            <ol className="relative border-l-2 border-border ml-3 space-y-4">
              {logs.map((l) => {
                const m = outcomeMeta(l.outcome);
                return (
                  <li key={l.id} className="ml-4" data-testid={`call-log-${l.id}`}>
                    <span className="absolute -left-[9px] mt-1 w-4 h-4 rounded-full bg-brand ring-4 ring-background grid place-items-center">
                      <PhoneCall size={9} className="text-white" />
                    </span>
                    <div className="rounded-lg border border-border bg-card p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="text-sm font-medium">{new Date(l.call_date).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" })}</span>
                            <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border ${m.cls}`}>{m.label}</span>
                            {l.duration_minutes > 0 && <span className="text-[10px] text-muted-foreground">· {l.duration_minutes} min</span>}
                          </div>
                          <p className="text-sm mt-2 whitespace-pre-wrap break-words">{l.notes}</p>
                          <div className="text-[10px] text-muted-foreground mt-2 flex items-center gap-1"><User size={10} /> {l.created_by_name || "—"} · {new Date(l.created_at).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" })}</div>
                        </div>
                        <Button data-perm="delete" variant="ghost" size="icon" onClick={() => del(l.id)} data-testid={`cl-delete-${l.id}`} aria-label="Delete">
                          <Trash2 size={14} className="text-destructive" />
                        </Button>
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>
          )}
        </div>
      </DialogContent>
    </Dialog>
  );
}
