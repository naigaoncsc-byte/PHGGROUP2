import { useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Mic, X, ShieldCheck } from "lucide-react";

/** Floating microphone — rendered only while the server says voice_access is true (polled every 30 s) */
export function VoiceMicButton() {
  const { user } = useAuth();
  const [perm, setPerm] = useState(null);
  const [open, setOpen] = useState(false);
  const hadAccess = useRef(false);

  useEffect(() => {
    if (!user) return;
    const load = () => api.get("/voice/me").then((r) => {
      setPerm(r.data);
      if (hadAccess.current && !r.data.voice_access) { setOpen(false); toast.warning("Voice Agent access was turned off by your administrator."); }
      hadAccess.current = r.data.voice_access;
    }).catch(() => {});
    load();
    const t = setInterval(load, 30000);
    return () => clearInterval(t);
  }, [user]);

  if (!perm?.voice_access) return null;
  const allowed = Object.entries(perm.voice_permissions || {}).filter(([, v]) => v).map(([k]) => k);
  const run = async (cmd) => {
    try { const { data } = await api.post("/voice/command", { command: cmd, text: "" }); toast.success(data.message); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); if (e.response?.status === 403) api.get("/voice/me").then((r) => { setPerm(r.data); hadAccess.current = r.data.voice_access; if (!r.data.voice_access) setOpen(false); }).catch(() => {}); }
  };
  return (
    <>
      <div className="h-16 md:hidden" aria-hidden="true" />
      <button type="button" onClick={() => setOpen(!open)} className="fixed bottom-5 right-5 z-[90] h-14 w-14 rounded-full bg-brand text-white shadow-xl grid place-items-center hover:scale-105 transition-transform" title="AI Voice Agent" data-testid="voice-mic-btn"><Mic size={22} /></button>
      {open && (
        <div className="fixed bottom-24 right-5 z-[90] w-80 rounded-2xl border border-border bg-card shadow-2xl p-4" data-testid="voice-panel">
          <div className="flex items-center justify-between"><div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><ShieldCheck size={11} />AI Voice Agent</div><button type="button" onClick={() => setOpen(false)} data-testid="voice-panel-close"><X size={14} /></button></div>
          <p className="text-xs text-muted-foreground mt-1">Your permitted voice commands (verified by the server on every request):</p>
          <div className="mt-2 grid grid-cols-2 gap-1.5">
            {allowed.length === 0 && <div className="col-span-2 text-xs text-muted-foreground">No commands permitted yet.</div>}
            {allowed.map((k) => <Button key={k} size="sm" variant="outline" className="h-8 text-[11px] justify-start" onClick={() => run(k)} data-testid={`voice-cmd-${k}`}>{perm.labels?.[k] || k}</Button>)}
          </div>
        </div>
      )}
    </>
  );
}
