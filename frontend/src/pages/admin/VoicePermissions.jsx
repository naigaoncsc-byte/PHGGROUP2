import { useEffect, useMemo, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Mic, MicOff, History, Search, ScrollText } from "lucide-react";

const fmt = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "");

export default function VoicePermissions() {
  const { user } = useAuth();
  const [data, setData] = useState({ commands: [], items: [] });
  const [q, setQ] = useState("");
  const [sel, setSel] = useState([]);
  const [hist, setHist] = useState(null);
  const [logs, setLogs] = useState(null);
  const openLogs = () => api.get("/voice/logs", { params: { limit: 200 } }).then((r) => setLogs(r.data.items)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  const isAdmin = ["super_admin", "admin"].includes(user?.role);

  const load = () => api.get("/voice/permissions").then((r) => setData(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  useEffect(() => { if (isAdmin) load(); }, [isAdmin]);

  const items = useMemo(() => data.items.filter((u) => !q || u.name.toLowerCase().includes(q.toLowerCase()) || u.role.includes(q.toLowerCase()) || (u.employee_id || "").toLowerCase().includes(q.toLowerCase())), [data, q]);
  const save = async (uid, body, okMsg) => { try { await api.put(`/voice/permissions/${uid}`, body); toast.success(okMsg || "Saved"); load(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  const bulk = async (body, okMsg) => { try { const { data: r } = await api.post("/voice/permissions/bulk", body); toast.success(`${okMsg} (${r.updated})`); setSel([]); load(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } };
  const openHist = async (u) => { const { data: h } = await api.get("/voice/permissions/history", { params: u ? { user_id: u.id } : {} }); setHist({ user: u, items: h.items }); };
  const allOn = Object.fromEntries(data.commands.map((c) => [c.key, true]));

  if (!isAdmin) return <div className="rounded-xl border border-border bg-card p-8 text-center text-muted-foreground" data-testid="voice-forbidden">Only Admin can manage AI Voice Agent permissions.</div>;
  const enabled = data.items.filter((u) => u.voice_access).length;
  return (
    <div className="space-y-4" data-testid="voice-permissions-page">
      <div className="flex items-start justify-between gap-3 flex-wrap">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand">Admin</div><h1 className="font-display text-3xl sm:text-4xl leading-tight">AI Voice Agent Permissions</h1><p className="text-sm text-muted-foreground">Independent of CRM login and GPS. {enabled} of {data.items.length} employees have voice access. Changes apply instantly.</p></div>
        <div className="flex gap-2 flex-wrap">
          <Button variant="outline" onClick={openLogs} data-testid="voice-logs-btn"><ScrollText size={14} className="mr-1" />Command logs</Button>
          <Button variant="outline" onClick={() => openHist(null)} data-testid="voice-history-btn"><History size={14} className="mr-1" />Change history</Button>
          <Button variant="outline" className="border-emerald-300 text-emerald-700" onClick={() => window.confirm("Enable Voice Agent for ALL employees? Note: this grants ALL commands to everyone and replaces any custom per-employee command sets.") && bulk({ all: true, voice_access: true, voice_permissions: allOn }, "Enabled for everyone")} data-testid="voice-enable-all"><Mic size={14} className="mr-1" />Enable all</Button>
          <Button variant="outline" className="border-red-300 text-red-700" onClick={() => window.confirm("Disable Voice Agent for ALL employees? Their command ticks are kept (greyed/inactive) and will apply again when re-enabled.") && bulk({ all: true, voice_access: false }, "Disabled for everyone")} data-testid="voice-disable-all"><MicOff size={14} className="mr-1" />Disable all</Button>
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative"><Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search employee / role" className="h-9 pl-8 w-[240px]" data-testid="voice-search" /></div>
        {sel.length > 0 && (
          <div className="flex items-center gap-2 rounded-md bg-brand-50 px-3 py-1.5 text-xs" data-testid="voice-bulk-bar"><span className="font-medium text-brand">{sel.length} selected</span>
            <Button size="sm" className="h-7 text-xs bg-emerald-600 hover:bg-emerald-700 text-white" onClick={() => bulk({ user_ids: sel, voice_access: true, voice_permissions: allOn }, "Enabled")} data-testid="voice-bulk-enable">Enable + all commands</Button>
            <Button size="sm" className="h-7 text-xs bg-red-600 hover:bg-red-700 text-white" onClick={() => bulk({ user_ids: sel, voice_access: false }, "Disabled")} data-testid="voice-bulk-disable">Disable</Button>
            <button type="button" className="underline" onClick={() => setSel([])}>clear</button></div>
        )}
      </div>
      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[1100px]" data-testid="voice-table">
          <thead className="bg-muted/40 text-[10px] uppercase tracking-widest text-muted-foreground">
            <tr><th className="px-3 py-2"><Checkbox checked={sel.length > 0 && sel.length === items.length} onCheckedChange={(v) => setSel(v ? items.map((u) => u.id) : [])} data-testid="voice-select-all" /></th><th className="text-left px-3 py-2">Employee</th><th className="text-left px-3 py-2">Voice access</th>{data.commands.map((c) => <th key={c.key} className="px-2 py-2 text-center font-normal normal-case tracking-normal text-[10px] leading-tight max-w-[80px]">{c.label}</th>)}<th className="px-2 py-2" /></tr>
          </thead>
          <tbody>
            {items.map((u) => (
              <tr key={u.id} className={`border-t border-border ${u.voice_access ? "" : "opacity-70"}`} data-testid={`voice-row-${u.id}`}>
                <td className="px-3 py-2"><Checkbox checked={sel.includes(u.id)} onCheckedChange={(v) => setSel(v ? [...sel, u.id] : sel.filter((x) => x !== u.id))} data-testid={`voice-select-${u.id}`} /></td>
                <td className="px-3 py-2"><div className="font-medium">{u.name}</div><div className="text-[10px] uppercase tracking-widest text-muted-foreground">{u.role.replace(/_/g, " ")}{u.employee_id ? ` · ${u.employee_id}` : ""}</div></td>
                <td className="px-3 py-2"><div className="flex items-center gap-2"><Switch checked={u.voice_access} onCheckedChange={(v) => save(u.id, { voice_access: v, ...(v && !Object.values(u.voice_permissions).some(Boolean) ? { voice_permissions: allOn } : {}) }, v ? `Voice enabled for ${u.name}` : `Voice disabled for ${u.name}`)} data-testid={`voice-access-${u.id}`} /><span className={`text-[10px] uppercase tracking-widest ${u.voice_access ? "text-emerald-700" : "text-muted-foreground"}`}>{u.voice_access ? "On" : "Off"}</span></div></td>
                {data.commands.map((c) => <td key={c.key} className="px-2 py-2 text-center"><Checkbox disabled={!u.voice_access} checked={u.voice_permissions[c.key]} onCheckedChange={(v) => save(u.id, { voice_permissions: { ...u.voice_permissions, [c.key]: !!v } })} data-testid={`voice-perm-${c.key}-${u.id}`} /></td>)}
                <td className="px-2 py-2 text-right"><Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => openHist(u)} data-testid={`voice-hist-${u.id}`}><History size={12} /></Button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Dialog open={!!hist} onOpenChange={(o) => !o && setHist(null)}>
        <DialogContent className="max-w-lg" data-testid="voice-history-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Permission change history{hist?.user ? ` · ${hist.user.name}` : ""}</DialogTitle><DialogDescription>Who changed what, and when (IST).</DialogDescription></DialogHeader>
          <div className="max-h-[60vh] overflow-y-auto divide-y divide-border text-sm">
            {hist?.items?.length === 0 && <div className="py-6 text-center text-muted-foreground">No changes recorded yet.</div>}
            {hist?.items?.map((h) => (
              <div key={h.id} className="py-2" data-testid={`voice-hist-row-${h.id}`}><div className="flex justify-between gap-2"><span className="font-medium">{h.employee_name} <span className="text-muted-foreground font-normal">({h.employee_code || h.employee_id.slice(-6)})</span></span><span className="text-xs text-muted-foreground">{fmt(h.at)}</span></div>
                <div className="text-xs text-muted-foreground">by {h.admin_name} · {h.action} · {"voice_access" in (h.changes || {}) ? (h.changes.voice_access ? "access ON" : "access OFF") : ""} {h.changes?.voice_permissions ? `· ${Object.values(h.changes.voice_permissions).filter(Boolean).length} commands` : ""}</div></div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
      <Dialog open={!!logs} onOpenChange={(o) => !o && setLogs(null)}>
        <DialogContent className="max-w-2xl" data-testid="voice-logs-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Voice command &amp; action log</DialogTitle><DialogDescription>Every spoken/typed command, the CRM actions it triggered and the agent's reply (IST).</DialogDescription></DialogHeader>
          <div className="max-h-[65vh] overflow-y-auto divide-y divide-border text-sm">
            {logs?.length === 0 && <div className="py-6 text-center text-muted-foreground">No voice commands yet.</div>}
            {logs?.map((l) => (
              <div key={l.id} className="py-2" data-testid={`voice-log-row-${l.id}`}>
                <div className="flex justify-between gap-2"><span className="font-medium">{l.user_name} <span className="text-muted-foreground font-normal">· {l.role}</span></span><span className="text-xs text-muted-foreground">{fmt(l.at)}</span></div>
                <div className="text-sm mt-0.5">“{l.text}”</div>
                {l.tools?.length > 0 && <div className="flex flex-wrap gap-1 mt-1">{l.tools.map((t, i) => <span key={i} className={`rounded-full px-2 py-0.5 text-[10px] ${t.ok ? "bg-emerald-50 text-emerald-700" : "bg-red-50 text-red-700"}`}>{t.tool}</span>)}</div>}
                <div className="text-xs text-muted-foreground mt-1 line-clamp-2">↳ {l.reply}</div>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
