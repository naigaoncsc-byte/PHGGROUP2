import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { API } from "@/lib/api";
import { useVoiceIO, speechSupported } from "./useVoiceIO";
import { Button } from "@/components/ui/button";
import { Mic, MicOff, Send, X, Volume2, VolumeX, Repeat, ExternalLink, Loader2, Check, Ban, RotateCcw } from "lucide-react";

const LANGS = [["auto", "Auto"], ["hi-IN", "हिंदी"], ["en-IN", "English"]];
const newSid = () => `vs-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
const leadIdFrom = (path) => (path.match(/\/admin\/leads\/([a-f0-9]{24})/i) || [])[1] || null;

const ToolChip = ({ name, status }) => (
  <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium ${status === "error" ? "bg-red-50 text-red-700" : status === "done" ? "bg-emerald-50 text-emerald-700" : status === "pending" ? "bg-sky-50 text-sky-700" : "bg-amber-50 text-amber-700"}`} data-testid={`voice-tool-${name}`}>
    {status === "running" ? <Loader2 size={10} className="animate-spin" /> : status === "error" ? <Ban size={10} /> : <Check size={10} />}{name.replace(/_/g, " ")}{status === "pending" ? " · awaiting confirm" : ""}
  </span>
);

export function VoiceAssistant({ onClose, perm }) {
  const [sid, setSid] = useState(newSid);
  const [lang, setLang] = useState(() => localStorage.getItem("voice_lang") || "auto");
  const [autoSpeak, setAutoSpeak] = useState(() => localStorage.getItem("voice_tts") !== "0");
  const [continuous, setContinuous] = useState(false);
  const [turns, setTurns] = useState([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(null);
  const [effects, setEffects] = useState([]);
  const scrollRef = useRef(null);
  const navigate = useNavigate();
  const location = useLocation();
  const continuousRef = useRef(continuous);
  continuousRef.current = continuous;
  const ioRef = useRef(null);

  useEffect(() => { localStorage.setItem("voice_lang", lang); }, [lang]);
  useEffect(() => { localStorage.setItem("voice_tts", autoSpeak ? "1" : "0"); }, [autoSpeak]);
  useEffect(() => { scrollRef.current?.scrollTo({ top: 1e9, behavior: "smooth" }); }, [turns, pending]);

  const send = useCallback(async (text) => {
    const t = (text || "").trim();
    if (!t || busy) return;
    setBusy(true); setDraft(""); setEffects([]);
    setTurns((p) => [...p, { role: "user", text: t }, { role: "assistant", text: "", tools: [] }]);
    const patch = (fn) => setTurns((p) => { const n = [...p]; n[n.length - 1] = fn(n[n.length - 1]); return n; });
    let reply = "", finalEv = null;
    try {
      const res = await fetch(`${API}/voice/agent/chat`, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sid, text: t, lang, context: { path: location.pathname, lead_id: leadIdFrom(location.pathname) } }) });
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`);
      const reader = res.body.getReader(); const dec = new TextDecoder(); let buf = "";
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const parts = buf.split("\n\n"); buf = parts.pop();
        for (const part of parts) {
          if (!part.startsWith("data: ")) continue;
          const ev = JSON.parse(part.slice(6));
          if (ev.t === "delta") { reply += ev.c; patch((x) => ({ ...x, text: reply })); }
          else if (ev.t === "tool") patch((x) => ({ ...x, tools: [...x.tools.filter((k) => k.name !== ev.name), { name: ev.name, status: ev.status }] }));
          else if (ev.t === "error") { reply = ev.message; patch((x) => ({ ...x, text: ev.message, error: true })); }
          else if (ev.t === "done") finalEv = ev;
        }
      }
    } catch (e) {
      reply = `Network error: ${e.message}`; patch((x) => ({ ...x, text: reply, error: true }));
    }
    setBusy(false);
    setPending(finalEv?.pending || null);
    const fx = finalEv?.effects || [];
    setEffects(fx.filter((f) => f.launch));
    const nav = fx.find((f) => f.navigate);
    if (nav) navigate(nav.navigate);
    fx.filter((f) => f.launch).forEach((f) => { try { window.open(f.launch, "_blank", "noopener"); } catch { /* popup blocked: button shown */ } });
    if (autoSpeak && reply) await ioRef.current?.speak(reply);
    if (continuousRef.current && !nav) setTimeout(() => ioRef.current?.start(), 300);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busy, sid, lang, location.pathname, autoSpeak, navigate]);

  const io = useVoiceIO({ lang, onFinal: send });
  ioRef.current = io;

  const reset = async () => {
    io.stop(); io.stopSpeaking();
    await fetch(`${API}/voice/agent/reset`, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ session_id: sid }) }).catch(() => {});
    setSid(newSid()); setTurns([]); setPending(null); setEffects([]);
  };

  return (
    <div className="fixed inset-x-0 bottom-0 md:inset-auto md:bottom-24 md:right-5 z-[95] md:w-[420px] max-h-[85vh] md:max-h-[640px] flex flex-col rounded-t-3xl md:rounded-3xl border border-border bg-card shadow-2xl" data-testid="voice-panel">
      <div className="flex items-center justify-between gap-2 px-4 pt-3 pb-2 border-b border-border">
        <div>
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand">AI Voice Work Agent</div>
          <div className="text-xs text-muted-foreground">Hindi · English · Hinglish</div>
        </div>
        <div className="flex items-center gap-1">
          <select value={lang} onChange={(e) => setLang(e.target.value)} className="h-7 rounded-md border border-border bg-background px-1.5 text-xs" data-testid="voice-lang">{LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <button type="button" title={autoSpeak ? "Mute replies" : "Speak replies"} onClick={() => { setAutoSpeak(!autoSpeak); io.stopSpeaking(); }} className="h-7 w-7 grid place-items-center rounded-md hover:bg-muted" data-testid="voice-tts-toggle">{autoSpeak ? <Volume2 size={14} /> : <VolumeX size={14} />}</button>
          <button type="button" title="Continuous conversation" onClick={() => setContinuous(!continuous)} className={`h-7 w-7 grid place-items-center rounded-md hover:bg-muted ${continuous ? "text-brand" : "text-muted-foreground"}`} data-testid="voice-continuous-toggle"><Repeat size={14} /></button>
          <button type="button" title="New conversation" onClick={reset} className="h-7 w-7 grid place-items-center rounded-md hover:bg-muted" data-testid="voice-reset"><RotateCcw size={14} /></button>
          <button type="button" onClick={() => { io.stop(); io.stopSpeaking(); onClose(); }} className="h-7 w-7 grid place-items-center rounded-md hover:bg-muted" data-testid="voice-panel-close"><X size={14} /></button>
        </div>
      </div>

      <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-3 space-y-3 min-h-[180px]" data-testid="voice-transcript">
        {turns.length === 0 && (
          <div className="text-xs text-muted-foreground space-y-1.5">
            <p>Boliye ya type kijiye. Examples:</p>
            {["Aaj ke saare pending follow-ups dikhao", "Rahul ka payment 50,000 received mark karo", "Show all 2 BHK flats under 30 lakh", "Kal 11 baje site visit schedule karo"].map((ex) => (
              <button key={ex} type="button" onClick={() => send(ex)} className="block w-full text-left rounded-lg border border-dashed border-border px-3 py-1.5 hover:bg-muted" data-testid="voice-example">{ex}</button>
            ))}
            <p className="pt-1">Enabled modules: {Object.entries(perm?.voice_permissions || {}).filter(([, v]) => v).map(([k]) => perm?.labels?.[k] || k).join(", ") || "none"}</p>
          </div>
        )}
        {turns.map((m, i) => (
          <div key={i} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
            <div className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${m.role === "user" ? "bg-brand text-white" : m.error ? "bg-red-50 text-red-800" : "bg-muted"}`} data-testid={`voice-msg-${m.role}`}>
              {m.tools?.length > 0 && <div className="flex flex-wrap gap-1 mb-1">{m.tools.map((tl) => <ToolChip key={tl.name} {...tl} />)}</div>}
              {m.text || (busy && i === turns.length - 1 ? <Loader2 size={14} className="animate-spin" /> : "")}
            </div>
          </div>
        ))}
        {io.interim && <div className="flex justify-end"><div className="max-w-[85%] rounded-2xl px-3 py-2 text-sm bg-brand/60 text-white italic" data-testid="voice-interim">{io.interim}</div></div>}
      </div>

      {(pending || effects.length > 0) && (
        <div className="px-4 pb-2 flex flex-wrap gap-2">
          {pending && <>
            <Button size="sm" className="h-8 bg-emerald-600 hover:bg-emerald-700" disabled={busy} onClick={() => send("yes")} data-testid="voice-confirm"><Check size={14} className="mr-1" />Confirm</Button>
            <Button size="sm" variant="outline" className="h-8" disabled={busy} onClick={() => send("no")} data-testid="voice-cancel"><Ban size={14} className="mr-1" />Cancel</Button>
          </>}
          {effects.map((f, i) => <Button key={i} asChild size="sm" variant="outline" className="h-8" data-testid="voice-launch"><a href={f.launch} target="_blank" rel="noreferrer"><ExternalLink size={14} className="mr-1" />{f.label || "Open"}</a></Button>)}
        </div>
      )}

      <form className="flex items-center gap-2 px-3 py-3 border-t border-border" onSubmit={(e) => { e.preventDefault(); send(draft); }}>
        <button type="button" onClick={() => (io.listening ? io.stop() : io.start())} disabled={!speechSupported || busy} title={speechSupported ? "Hold to speak" : "Speech recognition not supported in this browser — type instead"}
          className={`h-11 w-11 shrink-0 rounded-full grid place-items-center text-white transition-transform ${io.listening ? "bg-red-500 animate-pulse" : "bg-brand hover:scale-105"} disabled:opacity-40`} data-testid="voice-listen-btn">
          {io.listening ? <MicOff size={18} /> : <Mic size={18} />}
        </button>
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={io.listening ? "Listening…" : "Type a command (Hindi / English / Hinglish)"} className="flex-1 h-10 rounded-xl border border-border bg-background px-3 text-sm" data-testid="voice-text-input" />
        <Button type="submit" size="icon" className="h-10 w-10 rounded-xl" disabled={busy || !draft.trim()} data-testid="voice-send-btn">{busy ? <Loader2 size={16} className="animate-spin" /> : <Send size={16} />}</Button>
      </form>
    </div>
  );
}
