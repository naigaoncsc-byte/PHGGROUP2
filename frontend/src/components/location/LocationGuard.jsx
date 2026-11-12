import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { MapPinOff, RefreshCw, LogOut } from "lucide-react";
import { getGpsFix, gpsErrorMessage, gpsPermissionState, GPS_MSG } from "@/lib/geo";

const PING_MS = 15 * 60 * 1000;      // location record every 15 minutes
const HEARTBEAT_MS = 20 * 1000;      // single-device check
const GRACE_SECONDS = 60;            // time allowed to restore GPS before forced logout

export function LocationGuard() {
  const { user, logout } = useAuth();
  const [locked, setLocked] = useState(false);
  const [detail, setDetail] = useState("");
  const [left, setLeft] = useState(GRACE_SECONDS);
  const [retrying, setRetrying] = useState(false);
  const lockedRef = useRef(false);
  const lockSeq = useRef(0);   // bumps on every lock; stale pings started before a lock are ignored

  const ping = useCallback(async () => {
    const startedAt = lockSeq.current;
    try {
      const fix = await getGpsFix({ geocode: true, timeout: 20000 });
      if (startedAt !== lockSeq.current) return false;   // a lock happened while this fix was in flight
      await api.post("/location/ping", fix);
      if (lockedRef.current) { lockedRef.current = false; setLocked(false); setLeft(GRACE_SECONDS); }
      return true;
    } catch (err) {
      if (err?.code === 1 || err?.code === 2 || err?.code === 0) {
        setDetail(gpsErrorMessage(err));
        if (!lockedRef.current) { lockedRef.current = true; lockSeq.current += 1; setLocked(true); setLeft(GRACE_SECONDS); }
      }
      return false;
    }
  }, []);

  // Periodic whole-day tracking pings + permission watcher
  useEffect(() => {
    if (!user) return;
    const first = setTimeout(ping, 4000);
    const t = setInterval(ping, PING_MS);
    let status;
    (async () => {
      try {
        if (navigator.permissions?.query) {
          status = await navigator.permissions.query({ name: "geolocation" });
          status.onchange = () => ping();   // any change (denied / prompt / granted) re-validates immediately
        }
      } catch { /* unsupported */ }
    })();
    const watch = setInterval(async () => { const st = await gpsPermissionState(); if ((st === "denied" || st === "prompt") && !lockedRef.current) ping(); }, 30000);
    return () => { clearTimeout(first); clearInterval(t); clearInterval(watch); if (status) status.onchange = null; };
  }, [user, ping]);

  // Single-device heartbeat (401 is turned into a redirect by the api interceptor)
  useEffect(() => {
    if (!user) return;
    const t = setInterval(() => api.get("/auth/session").catch(() => {}), HEARTBEAT_MS);
    return () => clearInterval(t);
  }, [user]);

  // Grace countdown → forced logout
  useEffect(() => {
    if (!locked) return;
    const t = setInterval(() => setLeft((n) => n - 1), 1000);
    return () => clearInterval(t);
  }, [locked]);
  useEffect(() => {
    if (locked && left <= 0) { sessionStorage.setItem("logout_reason", GPS_MSG); logout("gps_revoked").then(() => window.location.assign("/admin/login")); }
  }, [locked, left, logout]);

  const retry = async () => {
    setRetrying(true);
    const st = await gpsPermissionState();
    const ok = await ping();
    if (!ok && st === "denied") setDetail("Location is still blocked for this site. Click the lock icon in the address bar → Location → Allow, then retry.");
    setRetrying(false);
  };

  if (!locked) return null;
  return (
    <div className="fixed inset-0 z-[200] bg-[#06213E]/95 backdrop-blur-sm grid place-items-center p-4" data-testid="gps-lock-overlay">
      <div className="w-full max-w-md rounded-2xl bg-card border border-border shadow-2xl p-6 text-center">
        <div className="mx-auto h-14 w-14 rounded-full bg-red-100 text-red-700 grid place-items-center"><MapPinOff size={26} /></div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-red-600 mt-4">CRM locked</div>
        <h2 className="font-display text-2xl mt-1" data-testid="gps-lock-title">{GPS_MSG}</h2>
        <p className="text-sm text-muted-foreground mt-2" data-testid="gps-lock-detail">{detail}</p>
        <p className="text-xs text-muted-foreground mt-3">You will be signed out automatically in <span className="font-semibold text-foreground" data-testid="gps-lock-countdown">{Math.max(0, left)}s</span> unless location access is restored.</p>
        <div className="mt-5 flex flex-col sm:flex-row gap-2 justify-center">
          <Button onClick={retry} disabled={retrying} className="bg-brand text-white hover:bg-brand-600" data-testid="gps-lock-retry"><RefreshCw size={14} className={`mr-1.5 ${retrying ? "animate-spin" : ""}`} />Retry Location</Button>
          <Button variant="outline" onClick={() => { sessionStorage.setItem("logout_reason", GPS_MSG); logout("gps_revoked").then(() => window.location.assign("/admin/login")); }} data-testid="gps-lock-logout"><LogOut size={14} className="mr-1.5" />Sign out</Button>
        </div>
      </div>
    </div>
  );
}
