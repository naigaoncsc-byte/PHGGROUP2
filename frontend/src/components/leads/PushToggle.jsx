import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { BellRing, BellOff } from "lucide-react";

const toKey = (b64) => { const pad = "=".repeat((4 - (b64.length % 4)) % 4); const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from([...raw].map((c) => c.charCodeAt(0))); };
const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export function PushToggle() {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [enabled, setEnabled] = useState(false);
  useEffect(() => {
    if (!supported()) return;
    (async () => {
      try {
        const { data } = await api.get("/push/vapid-public-key");
        setEnabled(data.enabled);
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        if (sub) { const st = await api.get("/push/status", { params: { endpoint: sub.endpoint } }); setOn(st.data.this_device); }
      } catch { /* ignore */ }
    })();
  }, []);
  if (!supported() || !enabled) return null;
  const toggle = async () => {
    setBusy(true);
    try {
      const reg = await navigator.serviceWorker.ready;
      if (on) {
        const sub = await reg.pushManager.getSubscription();
        if (sub) { await api.delete("/push/subscribe", { params: { endpoint: sub.endpoint } }); await sub.unsubscribe(); }
        setOn(false); toast.success("Phone alerts turned off on this device");
      } else {
        const perm = await Notification.requestPermission();
        if (perm !== "granted") { toast.error("Allow notifications in your browser to receive lead alerts"); return; }
        const { data } = await api.get("/push/vapid-public-key");
        const sub = (await reg.pushManager.getSubscription()) || (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: toKey(data.public_key) }));
        const j = sub.toJSON();
        await api.post("/push/subscribe", { endpoint: j.endpoint, keys: j.keys, user_agent: navigator.userAgent });
        setOn(true); toast.success("Lead alerts will reach this device even when the CRM is closed");
      }
    } catch (e) { toast.error(e.response?.data?.detail || (e?.message?.includes("incognito") ? "Push alerts are not available in private/incognito windows" : `Could not change phone alerts${e?.message ? `: ${e.message}` : ""}`)); } finally { setBusy(false); }
  };
  return (
    <Button variant="ghost" size="icon" onClick={toggle} disabled={busy} title={on ? "Phone alerts ON for this device (tap to turn off)" : "Turn on phone alerts for lead beeps when the CRM is closed"} data-testid={`push-toggle-${on ? "on" : "off"}`}>
      {on ? <BellRing size={18} className="text-emerald-600" /> : <BellOff size={18} className="text-muted-foreground" />}
    </Button>
  );
}
