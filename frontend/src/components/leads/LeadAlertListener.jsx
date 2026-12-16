import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Volume2, VolumeX, Phone, MessageCircle, ExternalLink, X } from "lucide-react";

const KEY = "phg_lead_alert_sound";
let ctx;
const audio = () => (ctx ||= new (window.AudioContext || window.webkitAudioContext)());

export function beep(times = 3) {
  try {
    const ac = audio();
    if (ac.state === "suspended") ac.resume();
    for (let i = 0; i < times; i++) {
      const t0 = ac.currentTime + i * 0.45;
      [[880, 0], [1320, 0.12]].forEach(([f, off]) => {
        const o = ac.createOscillator(); const g = ac.createGain();
        o.type = "sine"; o.frequency.value = f;
        g.gain.setValueAtTime(0.0001, t0 + off); g.gain.exponentialRampToValueAtTime(0.5, t0 + off + 0.02); g.gain.exponentialRampToValueAtTime(0.0001, t0 + off + 0.22);
        o.connect(g).connect(ac.destination); o.start(t0 + off); o.stop(t0 + off + 0.25);
      });
    }
  } catch { /* audio unavailable */ }
}

export function LeadAlertListener() {
  const navigate = useNavigate();
  const [sound, setSound] = useState(() => localStorage.getItem(KEY) !== "off");
  const since = useRef(null);
  const seen = useRef(new Set());
  const soundRef = useRef(sound);
  soundRef.current = sound;

  useEffect(() => {
    const unlock = () => { try { audio().resume(); } catch { /* noop */ } };
    window.addEventListener("pointerdown", unlock, { once: true });
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission().catch(() => {});
    return () => window.removeEventListener("pointerdown", unlock);
  }, []);

  useEffect(() => {
    const ack = (a, action) => api.post(`/lead-alerts/${a.id}/ack`, { action }).catch(() => {});
    const show = (a) => {
      const id = `lead-alert-${a.id}`;
      toast.custom(() => (
        <div className={`w-[360px] rounded-xl border-2 ${a.kind === "escalation" ? "border-red-600" : "border-brand"} bg-card p-3 shadow-xl animate-pulse-once`} data-testid={`lead-alert-${a.id}`}>
          <div className="flex items-start gap-2">
            <span className="mt-0.5 h-2.5 w-2.5 rounded-full bg-red-500 animate-ping" />
            <div className="min-w-0 flex-1">
              <div className={`text-[10px] uppercase tracking-[0.2em] ${a.kind === "escalation" ? "text-red-700" : "text-brand"}`} data-testid="lead-alert-kind">{a.kind === "escalation" ? `Escalated · unanswered ${a.miss_minutes} min` : a.kind.endsWith("_repeat") ? "Repeat enquiry" : "New lead"} · {a.platform}</div>
              <div className="font-display text-lg leading-tight truncate" data-testid="lead-alert-name">{a.name}</div>
              <div className="text-xs text-muted-foreground truncate">{a.phone || "no phone"} · {a.property_title || a.campaign_name || (a.platform === "website" ? "Website enquiry" : "Meta ad")}</div>
              <div className="text-[11px] mt-0.5" data-testid="lead-alert-assignee">{a.kind === "escalation" ? <span className="text-red-700 font-medium">{a.original_assignee_name} did not respond → {a.transferred ? "lead moved to you" : "you"}</span> : a.assigned_to_name ? <span className="text-brand font-medium">Assigned: {a.assigned_to_name}</span> : <span className="text-red-700 font-medium">Unassigned · Admin pool</span>}</div>
            </div>
            <button type="button" onClick={() => { ack(a, "ack"); toast.dismiss(id); }} className="text-muted-foreground hover:text-foreground" data-testid="lead-alert-dismiss"><X size={14} /></button>
          </div>
          <div className="mt-2 flex gap-2">
            {a.phone && <Button size="sm" className="bg-brand text-white flex-1" asChild><a href={`tel:+91${a.phone}`} onClick={() => { ack(a, "called"); toast.dismiss(id); }} data-testid="lead-alert-call"><Phone size={13} className="mr-1" />Call now</a></Button>}
            {a.wa_link && <Button size="sm" className="bg-emerald-600 text-white flex-1" asChild><a href={a.wa_link} target="_blank" rel="noreferrer" onClick={() => { ack(a, "whatsapp"); toast.dismiss(id); }} data-testid="lead-alert-whatsapp"><MessageCircle size={13} className="mr-1" />WhatsApp</a></Button>}
            <Button size="sm" variant="outline" onClick={() => { ack(a, "opened"); toast.dismiss(id); navigate(`/admin/leads/${a.lead_id}`); }} data-testid="lead-alert-open"><ExternalLink size={13} /></Button>
          </div>
        </div>
      ), { id, duration: Infinity, position: "top-right" });
      if ("Notification" in window && Notification.permission === "granted" && document.hidden) {
        try { new Notification(`New ${a.platform} lead: ${a.name}`, { body: `${a.phone || ""} · ${a.property_title || a.campaign_name || ""}`, tag: id }); } catch { /* noop */ }
      }
    };
    const poll = async () => {
      try {
        const { data } = await api.get("/lead-alerts", since.current ? { params: { since: since.current } } : {});
        since.current = since.current || data.server_time;
        const fresh = data.items.filter((a) => !seen.current.has(a.id));
        fresh.forEach((a) => seen.current.add(a.id));
        fresh.slice(0, 3).forEach(show);
        if (fresh.length > 3) toast.info(`${fresh.length - 3} more lead alerts waiting`, { id: "lead-alert-more", duration: 8000, action: { label: "Open leads", onClick: () => navigate("/admin/leads") } });
        if (fresh.length && soundRef.current) beep(3);
      } catch { /* offline */ }
    };
    poll();
    const t = setInterval(poll, 10000);
    return () => clearInterval(t);
  }, [navigate]);

  const toggle = () => { const v = !sound; setSound(v); localStorage.setItem(KEY, v ? "on" : "off"); if (v) beep(1); };
  return (
    <Button variant="ghost" size="icon" onClick={toggle} title={sound ? "Lead alert sound on" : "Lead alert sound muted"} data-testid="lead-alert-sound-toggle">
      {sound ? <Volume2 size={18} /> : <VolumeX size={18} className="text-muted-foreground" />}
    </Button>
  );
}
