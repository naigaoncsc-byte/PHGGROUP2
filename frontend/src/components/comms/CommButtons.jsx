import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Phone, PhoneCall, MessageCircle, MessageSquareText, CheckCircle2, PhoneMissed, PhoneOff, Ban, AlertTriangle } from "lucide-react";

export const CHANNELS = [
  { key: "call", label: "Call", title: "Normal mobile call", icon: Phone, cls: "border-brand/40 text-brand hover:bg-brand hover:text-white" },
  { key: "wa_call", label: "WA Call", title: "WhatsApp voice call", icon: PhoneCall, cls: "border-green-300 text-green-700 hover:bg-green-600 hover:text-white" },
  { key: "wa_msg", label: "WhatsApp", title: "WhatsApp message", icon: MessageCircle, cls: "border-green-300 text-green-700 hover:bg-green-600 hover:text-white" },
  { key: "sms", label: "SMS", title: "Normal SMS", icon: MessageSquareText, cls: "border-slate-300 text-slate-700 hover:bg-slate-700 hover:text-white" },
];
export const RESULTS = [
  { key: "answered", label: "Answered", icon: CheckCircle2, cls: "bg-emerald-600 text-white border-emerald-600" },
  { key: "not_answered", label: "Not Answered", icon: PhoneMissed, cls: "bg-orange-500 text-white border-orange-500" },
  { key: "busy", label: "Busy", icon: PhoneOff, cls: "bg-amber-500 text-white border-amber-500" },
  { key: "rejected", label: "Rejected", icon: Ban, cls: "bg-red-600 text-white border-red-600" },
  { key: "failed", label: "Failed", icon: AlertTriangle, cls: "bg-slate-600 text-white border-slate-600" },
];
const fill = (tpl, lead, me) => (tpl || "").replace(/\{\{?\s*(name|customer_name)\s*\}?\}/gi, lead?.name || "").replace(/\{\{?\s*(agent_name|employee_name|agent)\s*\}?\}/gi, me?.name || "").replace(/\{\{?\s*(interest|property|project|requirement)\s*\}?\}/gi, lead?.interest || lead?.property_interest || lead?.requirement || "").replace(/\{\{?\s*(follow_up_date|next_follow_up|date)\s*\}?\}/gi, lead?.next_follow_up_date || lead?.follow_up_date || "");

function launch(url) {
  if (url.startsWith("http")) window.open(url, "_blank", "noopener");
  else window.location.href = url;
}

/** Post-call confirmation: outcome + manual duration (never estimated) + remarks + next follow-up */
export function OutcomeDialog({ comm, onClose, onSaved }) {
  const [result, setResult] = useState("");
  const [mm, setMm] = useState(""); const [ss, setSs] = useState("");
  const [remarks, setRemarks] = useState(""); const [nd, setNd] = useState(""); const [nt, setNt] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setResult(""); setMm(""); setSs(""); setRemarks(""); setNd(""); setNt(""); }, [comm?.id]);
  if (!comm) return null;
  const save = async () => {
    if (!result) return toast.error("Select the call result");
    const dur = result === "answered" && (mm !== "" || ss !== "") ? (parseInt(mm || "0", 10) * 60 + parseInt(ss || "0", 10)) : null;
    setBusy(true);
    try {
      await api.post(`/comms/${comm.id}/outcome`, { result, duration_seconds: dur, remarks, next_follow_up_date: nd, next_follow_up_time: nt });
      toast.success("Call outcome recorded"); onSaved?.(); onClose();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="comm-outcome-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">How did the {comm.channel === "wa_call" ? "WhatsApp call" : "call"} go?</DialogTitle>
          <DialogDescription>{comm.lead_name} · {comm.phone}. Duration is entered manually and saved as <b>unverified</b>; leave it blank if unknown.</DialogDescription>
        </DialogHeader>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          {RESULTS.map((r) => <button type="button" key={r.key} onClick={() => setResult(r.key)} className={`rounded-md border px-2 py-2 text-xs font-medium inline-flex items-center justify-center gap-1 ${result === r.key ? r.cls : "bg-background hover:bg-muted"}`} data-testid={`comm-result-${r.key}`}><r.icon size={13} />{r.label}</button>)}
        </div>
        {result === "answered" && (
          <div><Label>Talk time (manual)</Label><div className="flex items-center gap-2"><Input type="number" min={0} placeholder="min" value={mm} onChange={(e) => setMm(e.target.value)} className="w-24" data-testid="comm-dur-min" /><span>:</span><Input type="number" min={0} max={59} placeholder="sec" value={ss} onChange={(e) => setSs(e.target.value)} className="w-24" data-testid="comm-dur-sec" /></div></div>
        )}
        <div><Label>Remarks</Label><Textarea rows={2} value={remarks} onChange={(e) => setRemarks(e.target.value)} placeholder="What was discussed / next step" data-testid="comm-remarks" /></div>
        <div className="grid grid-cols-2 gap-2"><div><Label>Next follow-up date</Label><Input type="date" value={nd} onChange={(e) => setNd(e.target.value)} data-testid="comm-next-date" /></div><div><Label>Time</Label><Input type="time" value={nt} onChange={(e) => setNt(e.target.value)} data-testid="comm-next-time" /></div></div>
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => { onSaved?.(); onClose(); }} data-testid="comm-outcome-later">Record later</Button><Button onClick={save} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="comm-outcome-save">Save outcome</Button></div>
      </DialogContent>
    </Dialog>
  );
}

/** Compose a WhatsApp / SMS message (templates + free text); the text is recorded, then the app opens */
export function MessageDialog({ lead, channel, onClose, onSent }) {
  const { user: me } = useAuth();
  const [templates, setTemplates] = useState([]);
  const [tpl, setTpl] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api.get("/whatsapp/templates").then((r) => setTemplates(r.data.items || r.data || [])).catch(() => setTemplates([])); }, []);
  const send = async () => {
    if (!text.trim()) return toast.error("Type a message");
    setBusy(true);
    try {
      const { data } = await api.post("/comms/start", { lead_id: lead.id, channel, message: text, template_id: tpl });
      launch(data.launch_url); toast.success(channel === "sms" ? "SMS app opened · recorded" : "WhatsApp opened · message recorded"); onSent?.(); onClose();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-md" data-testid="comm-message-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl">{channel === "sms" ? "Send SMS" : "Send WhatsApp message"}</DialogTitle><DialogDescription>To {lead.name} · {lead.phone}. The message is saved in the lead's history; delivery/read status is not available without an authorised WhatsApp Business API.</DialogDescription></DialogHeader>
        {templates.length > 0 && (
          <div><Label>Template</Label>
            <Select value={tpl || "__none__"} onValueChange={(v) => { setTpl(v === "__none__" ? "" : v); const t = templates.find((x) => x.id === v); if (t) setText(fill(t.message, lead, me)); }}>
              <SelectTrigger data-testid="comm-template"><SelectValue placeholder="Pick a template" /></SelectTrigger>
              <SelectContent><SelectItem value="__none__">— Free text —</SelectItem>{templates.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}</SelectContent>
            </Select>
          </div>
        )}
        <div><Label>Message</Label><Textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder={`Hello ${lead.name || ""}, …`} data-testid="comm-message-text" /></div>
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={onClose}>Cancel</Button><Button onClick={send} disabled={busy} className="bg-green-600 hover:bg-green-700 text-white" data-testid="comm-message-send">{channel === "sms" ? "Open SMS app" : "Open WhatsApp"}</Button></div>
      </DialogContent>
    </Dialog>
  );
}

/** The 4 communication buttons for a lead {id, name, phone}; compact on mobile */
export function CommButtons({ lead, onLogged, size = "sm" }) {
  const [outcome, setOutcome] = useState(null);
  const [msg, setMsg] = useState(null);
  if (!lead?.phone) return null;
  const start = async (channel) => {
    if (channel === "wa_msg" || channel === "sms") return setMsg(channel);
    try {
      const { data } = await api.post("/comms/start", { lead_id: lead.id, channel });
      launch(data.launch_url);
      if (channel === "wa_call") toast.message("WhatsApp opened — tap the call icon to start the voice call, then record the outcome here.");
      setOutcome({ ...data, lead_name: lead.name, phone: lead.phone });
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  return (
    <>
      <div className="flex flex-wrap gap-1" data-testid={`comm-buttons-${lead.id}`}>
        {CHANNELS.map((c) => <Button key={c.key} type="button" variant="outline" size={size} title={c.title} className={`h-7 px-2 text-[11px] gap-1 ${c.cls}`} onClick={() => start(c.key)} data-testid={`comm-${c.key}-${lead.id}`}><c.icon size={12} /><span className="hidden sm:inline">{c.label}</span></Button>)}
      </div>
      {outcome && <OutcomeDialog comm={outcome} onClose={() => setOutcome(null)} onSaved={onLogged} />}
      {msg && <MessageDialog lead={lead} channel={msg} onClose={() => setMsg(null)} onSent={onLogged} />}
    </>
  );
}
