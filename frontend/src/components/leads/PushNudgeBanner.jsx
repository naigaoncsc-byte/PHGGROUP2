import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { pushSupported, pushStatus, subscribeThisDevice, pushErrorMessage } from "@/lib/push";
import { BellRing, X, Loader2 } from "lucide-react";

const KEY = "ph_push_nudge_dismissed_at";
const DAY = 24 * 3600 * 1000;

export function PushNudgeBanner() {
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [blocked, setBlocked] = useState(false);
  useEffect(() => {
    if (!pushSupported()) return;
    const dismissed = Number(localStorage.getItem(KEY) || 0);
    if (Date.now() - dismissed < DAY) return;
    (async () => {
      try {
        const st = await pushStatus();
        if (!st.enabled || st.this_device) return;
        const { data } = await api.get("/lead-alerts/duty-status");
        if (data.on_duty) { setBlocked(st.permission === "denied"); setShow(true); }
      } catch { /* ignore */ }
    })();
  }, []);
  if (!show) return null;
  const enable = async () => {
    setBusy(true);
    try { await subscribeThisDevice(); setShow(false); toast.success("Phone alerts are on — lead beeps will reach this phone even when the CRM is closed"); window.dispatchEvent(new Event("ph-push-changed")); }
    catch (e) { toast.error(pushErrorMessage(e)); } finally { setBusy(false); }
  };
  const dismiss = () => { localStorage.setItem(KEY, String(Date.now())); setShow(false); };
  return (
    <div className="mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900" data-testid="push-nudge-banner">
      <BellRing size={18} className="text-amber-600 shrink-0" />
      <div className="flex-1 min-w-[200px]"><b>You're on duty, but this phone has no lead alerts.</b><div className="text-xs text-amber-800/80" data-testid="push-nudge-text">{blocked ? "Notifications are blocked for this site — allow them in your browser/site settings, then tap the button." : "Turn them on so new leads beep here even when the CRM is closed."}</div></div>
      <button type="button" onClick={enable} disabled={busy} className="inline-flex h-8 items-center gap-1.5 rounded-full bg-brand px-4 text-xs font-medium text-white disabled:opacity-60" data-testid="push-nudge-enable">{busy ? <Loader2 size={13} className="animate-spin" /> : <BellRing size={13} />}Turn on phone alerts</button>
      <button type="button" onClick={dismiss} className="rounded-full p-1 text-amber-700 hover:bg-amber-100" title="Remind me tomorrow" data-testid="push-nudge-dismiss"><X size={14} /></button>
    </div>
  );
}
