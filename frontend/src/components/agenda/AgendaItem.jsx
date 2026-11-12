import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { CheckCircle2, Phone, MessageCircle, CalendarClock, MessageSquarePlus, ExternalLink, User, MapPin, Clock, UserCircle2, StickyNote, AlarmClockOff, BellOff } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu";
import { BUCKET_META, KIND_META, fmtDate, fmtTime } from "./agendaMeta";

function Meta({ icon: Icon, children, testid }) {
  if (!children) return null;
  return <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground min-w-0" data-testid={testid}><Icon size={11} className="shrink-0" /><span className="truncate">{children}</span></span>;
}

export function AgendaItem({ item, onChanged, onClose }) {
  const navigate = useNavigate();
  const [mode, setMode] = useState(null); // "reschedule" | "remark"
  const [form, setForm] = useState({ date: item.date || "", time: item.time || "", remarks: "" });
  const [busy, setBusy] = useState(false);
  const b = BUCKET_META[item.bucket] || BUCKET_META.pending;
  const k = KIND_META[item.kind];
  const done = item.bucket === "completed";
  const digits = (item.phone || "").replace(/\D/g, "");
  const waNumber = digits.length === 10 ? `91${digits}` : digits;

  const act = async (action, extra = {}) => {
    setBusy(true);
    try {
      await api.post(`/daily-agenda/${item.kind}/${item.id}/action`, { action, ...extra });
      toast.success(action === "complete" ? "Marked as completed" : action === "reschedule" ? "Rescheduled" : "Remark added");
      setMode(null);
      setForm((f) => ({ ...f, remarks: "" }));
      onChanged?.();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail));
    } finally {
      setBusy(false);
    }
  };

  const view = () => { onClose?.(); navigate(k.link(item)); };
  const snooze = async (until) => {
    setBusy(true);
    try {
      await api.post(`/daily-agenda/${item.kind}/${item.id}/snooze`, { until });
      toast.success(until === "clear" ? "Snooze removed" : until === "1h" ? "Snoozed for 1 hour" : "Snoozed until tomorrow 8 AM");
      onChanged?.();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };

  return (
    <div className={`rounded-lg border border-border border-l-4 ${b.bar} ${b.bg} p-3`} data-testid={`agenda-item-${item.kind}-${item.id}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border ${k.chip}`}>{k.label}</span>
            <span className={`text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border ${b.chip}`} data-testid={`agenda-status-${item.id}`}>{b.label}</span>
            {item.priority && <span className="text-[10px] uppercase tracking-widest text-muted-foreground">{String(item.priority).replace(/_/g, " ")}</span>}
            {item.snoozed && <span className="text-[10px] uppercase tracking-widest px-1.5 py-0.5 rounded border bg-slate-100 text-slate-600 border-slate-200 inline-flex items-center gap-1" data-testid={`agenda-snoozed-${item.id}`}><BellOff size={9} />Snoozed · back {fmtTime(String(item.snoozed_until).slice(11, 16))}</span>}
          </div>
          <div className="font-medium text-sm mt-1.5 leading-snug" data-testid={`agenda-desc-${item.id}`}>{item.description || item.title}</div>
          {item.description && item.title && item.description !== item.title && <div className="text-[11px] text-muted-foreground">{item.title}</div>}
        </div>
        <div className="text-right shrink-0">
          <div className={`text-sm font-semibold ${item.bucket === "overdue" ? "text-red-600" : "text-foreground"}`} data-testid={`agenda-date-${item.id}`}>{fmtDate(item.date)}</div>
          {item.time && <div className="text-[11px] text-muted-foreground inline-flex items-center gap-1"><Clock size={10} />{fmtTime(item.time)}</div>}
        </div>
      </div>

      <div className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-x-4 gap-y-1">
        <Meta icon={User} testid={`agenda-customer-${item.id}`}>{item.customer_name}</Meta>
        <Meta icon={Phone} testid={`agenda-phone-${item.id}`}>{item.phone}</Meta>
        <Meta icon={MapPin} testid={`agenda-property-${item.id}`}>{item.property}</Meta>
        <Meta icon={UserCircle2} testid={`agenda-assignee-${item.id}`}>{item.assigned_to_name}</Meta>
      </div>
      {item.remarks && <div className="mt-1.5 text-[11px] text-foreground/80 inline-flex items-start gap-1"><StickyNote size={11} className="mt-0.5 shrink-0" /><span className="line-clamp-2">{item.remarks}</span></div>}

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        {!done && <Button size="sm" variant="outline" className="h-7 text-xs gap-1 border-emerald-300 text-emerald-700 hover:bg-emerald-50" disabled={busy} onClick={() => act("complete")} data-testid={`agenda-complete-${item.id}`}><CheckCircle2 size={12} />Complete</Button>}
        {item.phone && <Button asChild size="sm" variant="outline" className="h-7 text-xs gap-1"><a href={`tel:${item.phone}`} data-testid={`agenda-call-${item.id}`}><Phone size={12} />Call</a></Button>}
        {item.phone && <Button asChild size="sm" variant="outline" className="h-7 text-xs gap-1 border-green-300 text-green-700 hover:bg-green-50"><a href={`https://wa.me/${waNumber}`} target="_blank" rel="noreferrer" data-testid={`agenda-whatsapp-${item.id}`}><MessageCircle size={12} />WhatsApp</a></Button>}
        {!done && <Button size="sm" variant="outline" className="h-7 text-xs gap-1" onClick={() => setMode(mode === "reschedule" ? null : "reschedule")} data-testid={`agenda-reschedule-${item.id}`}><CalendarClock size={12} />Reschedule</Button>}
        <Button size="sm" variant="outline" className="h-7 text-xs gap-1" onClick={() => setMode(mode === "remark" ? null : "remark")} data-testid={`agenda-remark-${item.id}`}><MessageSquarePlus size={12} />Remarks</Button>
        {!done && (item.snoozed ? (
          <Button size="sm" variant="outline" className="h-7 text-xs gap-1" disabled={busy} onClick={() => snooze("clear")} data-testid={`agenda-unsnooze-${item.id}`}><AlarmClockOff size={12} />Unsnooze</Button>
        ) : (
          <DropdownMenu>
            <DropdownMenuTrigger asChild><Button size="sm" variant="outline" className="h-7 text-xs gap-1" disabled={busy} data-testid={`agenda-snooze-${item.id}`}><BellOff size={12} />Snooze</Button></DropdownMenuTrigger>
            <DropdownMenuContent align="start">
              <DropdownMenuItem onClick={() => snooze("1h")} data-testid={`agenda-snooze-1h-${item.id}`}>Snooze 1 hour</DropdownMenuItem>
              <DropdownMenuItem onClick={() => snooze("tomorrow")} data-testid={`agenda-snooze-tomorrow-${item.id}`}>Until tomorrow (8 AM)</DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        ))}
        <Button size="sm" variant="ghost" className="h-7 text-xs gap-1 text-brand" onClick={view} data-testid={`agenda-view-${item.id}`}><ExternalLink size={12} />View</Button>
      </div>

      {mode === "reschedule" && (
        <div className="mt-2 flex flex-wrap items-end gap-2 rounded-md bg-muted/60 p-2" data-testid={`agenda-reschedule-form-${item.id}`}>
          <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} className="h-8 w-[150px] text-xs" data-testid={`agenda-reschedule-date-${item.id}`} />
          <Input type="time" value={form.time} onChange={(e) => setForm({ ...form, time: e.target.value })} className="h-8 w-[120px] text-xs" data-testid={`agenda-reschedule-time-${item.id}`} />
          <Button size="sm" className="h-8 text-xs bg-brand text-white hover:bg-brand-600" disabled={busy || !form.date} onClick={() => act("reschedule", { date: form.date, time: form.time })} data-testid={`agenda-reschedule-save-${item.id}`}>Save</Button>
        </div>
      )}
      {mode === "remark" && (
        <div className="mt-2 flex flex-col gap-2 rounded-md bg-muted/60 p-2" data-testid={`agenda-remark-form-${item.id}`}>
          <Textarea rows={2} value={form.remarks} onChange={(e) => setForm({ ...form, remarks: e.target.value })} placeholder="Add a remark…" className="text-xs" data-testid={`agenda-remark-text-${item.id}`} />
          <div><Button size="sm" className="h-8 text-xs bg-brand text-white hover:bg-brand-600" disabled={busy || !form.remarks.trim()} onClick={() => act("remark", { remarks: form.remarks })} data-testid={`agenda-remark-save-${item.id}`}>Save remark</Button></div>
        </div>
      )}
    </div>
  );
}
