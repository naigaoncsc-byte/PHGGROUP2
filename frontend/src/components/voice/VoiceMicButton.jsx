import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Mic } from "lucide-react";
import { VoiceAssistant } from "./VoiceAssistant";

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
  return (
    <>
      <div className="h-16 md:hidden" aria-hidden="true" />
      {!open && (
        <button type="button" onClick={() => setOpen(true)} className="fixed bottom-5 right-5 z-[90] h-14 w-14 rounded-full bg-brand text-white shadow-xl grid place-items-center hover:scale-105 transition-transform" title="AI Voice Work Agent" data-testid="voice-mic-btn"><Mic size={22} /></button>
      )}
      {open && <VoiceAssistant perm={perm} onClose={() => setOpen(false)} />}
    </>
  );
}
