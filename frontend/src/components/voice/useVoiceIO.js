import { useCallback, useEffect, useRef, useState } from "react";

const SR = typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;
export const speechSupported = !!SR;
const hasDevanagari = (t) => /[\u0900-\u097F]/.test(t || "");

/** Browser speech-to-text + text-to-speech (free, on-device). lang: "auto" | "hi-IN" | "en-IN" */
export function useVoiceIO({ lang, onFinal }) {
  const [listening, setListening] = useState(false);
  const [interim, setInterim] = useState("");
  const [speaking, setSpeaking] = useState(false);
  const recRef = useRef(null);
  const finalRef = useRef("");
  const onFinalRef = useRef(onFinal);
  onFinalRef.current = onFinal;

  const stop = useCallback(() => { try { recRef.current?.stop(); } catch { /* noop */ } }, []);

  const start = useCallback(() => {
    if (!SR || listening) return;
    window.speechSynthesis?.cancel();
    const rec = new SR();
    rec.lang = lang === "auto" ? "hi-IN" : lang;
    rec.interimResults = true;
    rec.continuous = false;
    rec.maxAlternatives = 1;
    finalRef.current = "";
    rec.onresult = (e) => {
      let fin = "", tmp = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) fin += e.results[i][0].transcript; else tmp += e.results[i][0].transcript;
      }
      if (fin) finalRef.current += fin;
      setInterim(finalRef.current + tmp);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => {
      setListening(false);
      const text = finalRef.current.trim();
      setInterim("");
      if (text) onFinalRef.current?.(text);
    };
    recRef.current = rec;
    rec.start();
    setListening(true);
  }, [lang, listening]);

  const speak = useCallback((text) => new Promise((resolve) => {
    const synth = window.speechSynthesis;
    if (!synth || !text) return resolve();
    synth.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const wantHi = lang === "hi-IN" || (lang === "auto" && hasDevanagari(text));
    u.lang = wantHi ? "hi-IN" : "en-IN";
    const voices = synth.getVoices();
    u.voice = voices.find((v) => v.lang.replace("_", "-") === u.lang) || voices.find((v) => v.lang.startsWith(wantHi ? "hi" : "en")) || null;
    u.rate = 1;
    u.onstart = () => setSpeaking(true);
    u.onend = u.onerror = () => { setSpeaking(false); resolve(); };
    synth.speak(u);
  }), [lang]);

  const stopSpeaking = useCallback(() => { window.speechSynthesis?.cancel(); setSpeaking(false); }, []);

  useEffect(() => () => { stop(); window.speechSynthesis?.cancel(); }, [stop]);

  return { listening, interim, speaking, start, stop, speak, stopSpeaking };
}
