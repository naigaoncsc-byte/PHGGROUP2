import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { BellRing, BellOff, MoonStar } from "lucide-react";

const toKey = (b64) => { const pad = "=".repeat((4 - (b64.length % 4)) % 4); const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/")); return Uint8Array.from([...raw].map((c) => c.charCodeAt(0))); };
const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export function PushToggle() {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [quiet, setQuiet] = useState({ enabled: false, start: "22:00", end: "07:00" });
  const [escAlways, setEscAlways] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    if (!supported()) return;
    (async () => {
      try {
        const { data } = await api.get("/push/vapid-public-key");
        setEnabled(data.enabled);
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.getSubscription();
        const st = await api.get("/push/status", { params: sub ? { endpoint: sub.endpoint } : {} });
        setOn(st.data.this_device); setQuiet(st.data.quiet_hours); setEscAlways(st.data.escalations_always);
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
  const saveQuiet = async (next) => {
    setSaving(true);
    try { const { data } = await api.put("/push/quiet-hours", next); setQuiet(data.quiet_hours); toast.success(data.quiet_hours.enabled ? `Quiet hours ${data.quiet_hours.start}–${data.quiet_hours.end}` : "Quiet hours off"); }
    catch (e) { toast.error(e.response?.data?.detail?.[0]?.msg || e.response?.data?.detail || "Could not save quiet hours"); }
    finally { setSaving(false); }
  };
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" title={on ? "Phone alerts ON for this device" : "Phone alerts for lead beeps when the CRM is closed"} data-testid={`push-toggle-${on ? "on" : "off"}`}>
          {on ? <BellRing size={18} className={quiet.enabled ? "text-amber-500" : "text-emerald-600"} /> : <BellOff size={18} className="text-muted-foreground" />}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-72 space-y-3 text-sm" data-testid="push-popover">
        <div className="flex items-center justify-between gap-2">
          <div><div className="font-medium">Phone alerts on this device</div><div className="text-[11px] text-muted-foreground">Lead beeps even when the CRM is closed</div></div>
          <Switch checked={on} disabled={busy} onCheckedChange={toggle} data-testid="push-device-switch" />
        </div>
        <div className="border-t border-border pt-3 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 font-medium"><MoonStar size={14} className="text-amber-500" />Quiet hours</div>
            <Switch checked={quiet.enabled} disabled={saving} onCheckedChange={(v) => saveQuiet({ ...quiet, enabled: v })} data-testid="quiet-hours-switch" />
          </div>
          <div className="flex items-center gap-2 text-xs">
            <label className="flex-1">From<input type="time" value={quiet.start} onChange={(e) => setQuiet({ ...quiet, start: e.target.value })} onBlur={() => quiet.enabled && saveQuiet(quiet)} className="mt-0.5 w-full rounded-md border border-input bg-background px-2 py-1" data-testid="quiet-hours-start" /></label>
            <label className="flex-1">To<input type="time" value={quiet.end} onChange={(e) => setQuiet({ ...quiet, end: e.target.value })} onBlur={() => quiet.enabled && saveQuiet(quiet)} className="mt-0.5 w-full rounded-md border border-input bg-background px-2 py-1" data-testid="quiet-hours-end" /></label>
          </div>
          <p className="text-[11px] text-muted-foreground" data-testid="quiet-hours-note">{escAlways ? "New-lead pushes pause in quiet hours; escalations still reach you as a manager." : "All phone alerts pause during quiet hours; your manager still gets escalations."}</p>
        </div>
      </PopoverContent>
    </Popover>
  );
}
