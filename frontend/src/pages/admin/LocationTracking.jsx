import { useEffect, useMemo, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Polyline, Popup, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { toast } from "sonner";
import { MapPin, RefreshCw, Smartphone, Wifi, WifiOff, Clock, Route, Power } from "lucide-react";

const ALLOWED = ["super_admin", "admin", "senior_manager", "manager", "team_leader"];
const DEFAULT_CENTER = [19.391, 72.8397]; // Vasai
const fmtT = (iso) => (iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" }) : "—");
const fmtDT = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
const colorFor = (i) => ["#0E4C92", "#C8102E", "#0F766E", "#B45309", "#6D28D9", "#BE185D", "#15803D", "#1D4ED8"][i % 8];

function FitBounds({ points }) {
  const map = useMap();
  useEffect(() => {
    if (!points.length) return;
    if (points.length === 1) map.setView(points[0], 15);
    else map.fitBounds(points, { padding: [30, 30], maxZoom: 16 });
  }, [points, map]);
  return null;
}

export default function LocationTracking() {
  const { user } = useAuth();
  const [date, setDate] = useState(() => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }));
  const [data, setData] = useState({ rows: [] });
  const [sessions, setSessions] = useState([]);
  const [sel, setSel] = useState(null);
  const [loading, setLoading] = useState(false);
  const allowed = user && ALLOWED.includes(user.role);
  const isAdmin = ["super_admin", "admin"].includes(user?.role);

  const load = async () => {
    setLoading(true);
    try {
      const [t, s] = await Promise.all([api.get("/location/tracking", { params: { date } }), api.get("/location/sessions")]);
      setData(t.data); setSessions(s.data);
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setLoading(false); }
  };
  useEffect(() => { if (allowed) load(); /* eslint-disable-next-line */ }, [date, allowed]);
  useEffect(() => { if (!allowed) return; const t = setInterval(load, 60000); return () => clearInterval(t); /* eslint-disable-next-line */ }, [date, allowed]);

  const rows = data.rows || [];
  const selected = rows.find((r) => r.user_id === sel);
  const latestPts = useMemo(() => rows.filter((r) => r.latest).map((r) => [r.latest.lat, r.latest.lng]), [rows]);
  const trailPts = useMemo(() => (selected?.trail || []).map((p) => [p.lat, p.lng]), [selected]);
  const fitPts = trailPts.length ? trailPts : latestPts;
  const online = rows.filter((r) => r.online).length;

  const terminate = async (sid) => {
    if (!window.confirm("Force sign-out of this device?")) return;
    try { await api.post(`/location/sessions/${sid}/terminate`); toast.success("Session terminated"); load(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };

  if (!allowed) return <div className="rounded-xl border border-border bg-card p-8 text-center text-muted-foreground" data-testid="location-forbidden">Location tracking is available to managers and admins only.</div>;

  return (
    <div className="space-y-4" data-testid="location-tracking-page">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand">Field</div>
          <h1 className="font-display text-3xl sm:text-4xl leading-tight">Location Tracking</h1>
          <p className="text-sm text-muted-foreground">{data.is_admin ? "All employees" : "Your reporting team"} · GPS captured at login and every 15 minutes · Asia/Kolkata</p>
        </div>
        <div className="flex items-end gap-2">
          <div><div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-1">Date</div><Input type="date" value={date} onChange={(e) => setDate(e.target.value)} className="h-9 w-[160px]" data-testid="location-date" /></div>
          <Button variant="outline" size="icon" className="h-9" onClick={load} data-testid="location-refresh"><RefreshCw size={14} className={loading ? "animate-spin" : ""} /></Button>
        </div>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
        {[["Employees", rows.length, "bg-card"], ["Online now", online, "bg-emerald-50 text-emerald-800"], ["With GPS today", rows.filter((r) => r.latest).length, "bg-brand-50 text-brand"], ["Points recorded", rows.reduce((a, r) => a + r.points, 0), "bg-card"]].map(([l, v, c]) => (
          <div key={l} className={`rounded-lg border border-border px-4 py-3 ${c}`} data-testid={`loc-stat-${l.toLowerCase().replace(/ /g, "-")}`}><div className="text-2xl font-semibold leading-none">{v}</div><div className="text-[10px] uppercase tracking-widest mt-1 opacity-80">{l}</div></div>
        ))}
      </div>

      <div className="grid lg:grid-cols-[360px_1fr] gap-4">
        <div className="rounded-xl border border-border bg-card overflow-hidden flex flex-col max-h-[560px]" data-testid="location-employee-list">
          <div className="px-4 py-2.5 border-b border-border text-[10px] uppercase tracking-[0.2em] text-muted-foreground flex items-center justify-between"><span>Employees</span>{sel && <button type="button" className="text-brand underline normal-case tracking-normal" onClick={() => setSel(null)} data-testid="location-clear-sel">Show all</button>}</div>
          <div className="overflow-y-auto divide-y divide-border">
            {rows.length === 0 && <div className="p-6 text-center text-sm text-muted-foreground" data-testid="location-empty">No employees in your view.</div>}
            {rows.map((r, i) => (
              <button type="button" key={r.user_id} onClick={() => setSel(r.user_id === sel ? null : r.user_id)} className={`w-full text-left px-4 py-2.5 hover:bg-muted border-l-4 ${sel === r.user_id ? "bg-brand-50" : ""}`} style={{ borderLeftColor: r.latest ? colorFor(i) : "transparent" }} data-testid={`location-row-${r.user_id}`}>
                <div className="flex items-center justify-between gap-2">
                  <div className="font-medium text-sm truncate">{r.name}</div>
                  <span className={`inline-flex items-center gap-1 text-[10px] uppercase tracking-widest ${r.online ? "text-emerald-700" : "text-muted-foreground"}`}>{r.online ? <Wifi size={11} /> : <WifiOff size={11} />}{r.online ? "Online" : "Offline"}</span>
                </div>
                <div className="text-[11px] text-muted-foreground">{[r.employee_id, r.designation || r.role.replace(/_/g, " ")].filter(Boolean).join(" · ")}</div>
                {r.latest ? (
                  <div className="text-[11px] mt-1 flex items-start gap-1 text-foreground/80"><MapPin size={11} className="shrink-0 mt-0.5 text-brand" /><span className="line-clamp-2">{r.latest.address}</span></div>
                ) : <div className="text-[11px] mt-1 text-muted-foreground">No GPS record on this date</div>}
                <div className="text-[10px] text-muted-foreground mt-1 flex items-center gap-3"><span className="inline-flex items-center gap-1"><Clock size={10} />Last {r.latest ? r.latest.time_ist?.slice(0, 5) : "—"}</span><span className="inline-flex items-center gap-1"><Route size={10} />{r.points} pts</span>{r.device && <span className="inline-flex items-center gap-1 truncate"><Smartphone size={10} />{r.device}</span>}</div>
              </button>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-border overflow-hidden h-[420px] lg:h-[560px]" data-testid="location-map">
          <MapContainer center={DEFAULT_CENTER} zoom={12} style={{ height: "100%", width: "100%" }} scrollWheelZoom>
            <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
            <FitBounds points={fitPts} />
            {selected ? (
              <>
                {trailPts.length > 1 && <Polyline positions={trailPts} pathOptions={{ color: "#0E4C92", weight: 3, opacity: 0.8 }} />}
                {(selected.trail || []).map((p, i) => (
                  <CircleMarker key={i} center={[p.lat, p.lng]} radius={i === selected.trail.length - 1 ? 9 : 5} pathOptions={{ color: p.kind === "login" ? "#C8102E" : "#0E4C92", fillColor: p.kind === "login" ? "#C8102E" : "#0E4C92", fillOpacity: 0.9 }}>
                    <Popup><div className="text-xs"><b>{selected.name}</b><br />{p.kind === "login" ? "Login" : "Ping"} · {p.time_ist}<br />{p.address}<br /><span className="text-muted-foreground">{p.lat.toFixed(5)}, {p.lng.toFixed(5)}{p.accuracy ? ` · ±${Math.round(p.accuracy)} m` : ""}</span></div></Popup>
                  </CircleMarker>
                ))}
              </>
            ) : rows.filter((r) => r.latest).map((r, i) => (
              <CircleMarker key={r.user_id} center={[r.latest.lat, r.latest.lng]} radius={9} pathOptions={{ color: "#fff", weight: 2, fillColor: colorFor(rows.indexOf(r)), fillOpacity: 0.95 }} eventHandlers={{ click: () => setSel(r.user_id) }}>
                <Popup><div className="text-xs"><b>{r.name}</b> · {r.online ? "Online" : "Offline"}<br />{r.latest.time_ist} · {r.latest.address}<br /><span className="text-muted-foreground">{r.device}</span></div></Popup>
              </CircleMarker>
            ))}
          </MapContainer>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-hidden" data-testid="active-sessions">
        <div className="px-4 py-2.5 border-b border-border text-[10px] uppercase tracking-[0.2em] text-muted-foreground">Active devices ({sessions.length}) · one device per user</div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[720px]">
            <thead className="text-[10px] uppercase tracking-widest text-muted-foreground bg-muted/40"><tr><th className="text-left px-4 py-2">Employee</th><th className="text-left px-4 py-2">Device</th><th className="text-left px-4 py-2">IP</th><th className="text-left px-4 py-2">Login (IST)</th><th className="text-left px-4 py-2">Last seen</th><th className="text-left px-4 py-2">GPS at login</th>{isAdmin && <th className="px-4 py-2" />}</tr></thead>
            <tbody>
              {sessions.length === 0 && <tr><td colSpan={7} className="px-4 py-6 text-center text-muted-foreground">No active sessions.</td></tr>}
              {sessions.map((s) => (
                <tr key={s.sid} className="border-t border-border" data-testid={`session-row-${s.sid}`}>
                  <td className="px-4 py-2"><div className="font-medium">{s.user_name}</div><div className="text-[10px] text-muted-foreground">{s.employee_id || s.user_email}</div></td>
                  <td className="px-4 py-2 text-xs">{s.device}</td>
                  <td className="px-4 py-2 text-xs font-mono">{s.ip}</td>
                  <td className="px-4 py-2 text-xs">{fmtDT(s.login_at)}</td>
                  <td className="px-4 py-2 text-xs">{fmtT(s.last_seen)}</td>
                  <td className="px-4 py-2 text-xs max-w-[260px] truncate" title={s.login_address}>{s.login_address || (s.login_lat ? `${s.login_lat.toFixed(4)}, ${s.login_lng.toFixed(4)}` : "—")}</td>
                  {isAdmin && <td className="px-4 py-2 text-right">{s.user_id !== user.id && <Button variant="ghost" size="sm" className="h-7 text-xs text-destructive" onClick={() => terminate(s.sid)} data-testid={`session-terminate-${s.sid}`}><Power size={12} className="mr-1" />Sign out</Button>}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
