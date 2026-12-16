import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Download, X, Share } from "lucide-react";

const KEY = "phg_install_dismissed_at";
const isStandalone = () => window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
const isIOS = () => /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream;
const recentlyDismissed = () => Date.now() - Number(localStorage.getItem(KEY) || 0) < 7 * 86400000;

export function InstallBanner() {
  const [prompt, setPrompt] = useState(null);
  const [show, setShow] = useState(false);
  const [ios, setIos] = useState(false);
  useEffect(() => {
    if (isStandalone() || recentlyDismissed()) return;
    const onPrompt = (e) => { e.preventDefault(); setPrompt(e); setShow(true); };
    window.addEventListener("beforeinstallprompt", onPrompt);
    if (isIOS()) { setIos(true); setShow(true); }
    const onInstalled = () => { setShow(false); localStorage.setItem(KEY, String(Date.now())); };
    window.addEventListener("appinstalled", onInstalled);
    return () => { window.removeEventListener("beforeinstallprompt", onPrompt); window.removeEventListener("appinstalled", onInstalled); };
  }, []);
  if (!show) return null;
  const dismiss = () => { localStorage.setItem(KEY, String(Date.now())); setShow(false); };
  const install = async () => {
    if (!prompt) return;
    prompt.prompt();
    const { outcome } = await prompt.userChoice;
    if (outcome === "accepted") setShow(false); else dismiss();
  };
  return (
    <div className="fixed inset-x-3 bottom-24 z-[60] sm:left-auto sm:right-4 sm:bottom-24 sm:w-[380px] rounded-2xl border border-[#F4C542]/60 bg-[#062750] text-white shadow-2xl p-3 flex items-center gap-3" data-testid="install-banner">
      <img src="/brand/icon-192.png" alt="" className="h-11 w-11 rounded-xl bg-white p-0.5" />
      <div className="min-w-0 flex-1">
        <div className="font-display text-base leading-tight">Install Property Hub CRM</div>
        <div className="text-[11px] text-white/75 leading-snug">{ios ? <>Tap <Share size={11} className="inline -mt-0.5" /> Share, then <b>Add to Home Screen</b></> : "Opens full-screen like a native app, with lead beeps."}</div>
      </div>
      {!ios && <Button size="sm" className="bg-[#F4C542] text-[#062750] hover:bg-[#ffd966] font-semibold rounded-full" onClick={install} data-testid="install-banner-install"><Download size={13} className="mr-1" />Install</Button>}
      <button type="button" onClick={dismiss} className="text-white/60 hover:text-white" aria-label="Dismiss" data-testid="install-banner-dismiss"><X size={16} /></button>
    </div>
  );
}
