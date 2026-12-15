import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ShieldAlert, KeyRound, Save, RotateCcw, Info, ScrollText } from "lucide-react";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { HabitPermissions } from "@/components/habits/HabitPermissions";
import { AdsPermissions } from "@/components/ads/AdsPermissions";
import { BillPermissions } from "@/components/bills/BillPermissions";
import { toast } from "sonner";

const roleLabel = (r) => r.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export default function AdminPermissions() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const isAdmin = ["super_admin", "admin"].includes(user?.role);
  const [log, setLog] = useState(null);
  const [logFilter, setLogFilter] = useState("");
  const locked = (role) => role === "super_admin" || (!isSuper && role === "admin");
  const loadLog = () => api.get("/permissions/deletion-log", { params: { limit: 300 } }).then((r) => setLog(r.data.items)).catch(() => setLog([]));
  const [data, setData] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get("/permissions");
      setData(data); setDirty(false);
    } catch { toast.error("Failed to load permissions"); }
  };
  useEffect(() => { if (isAdmin) load(); }, [isAdmin]);

  const toggle = (role, module, action) => {
    if (action === "delete" && !["super_admin", "admin"].includes(role)) { toast.error("Delete is reserved for Admin and Super Admin only."); return; }
    setData((d) => {
      const m = { ...d.matrix };
      m[role] = { ...m[role], [module]: { ...(m[role]?.[module] || {}), [action]: !m[role]?.[module]?.[action] } };
      return { ...d, matrix: m };
    });
    setDirty(true);
  };

  const setRow = (role, module, value) => {
    setData((d) => {
      const m = { ...d.matrix };
      m[role] = { ...m[role], [module]: Object.fromEntries(d.actions.map((a) => [a, a === "delete" && !["super_admin", "admin"].includes(role) ? false : value])) };
      return { ...d, matrix: m };
    });
    setDirty(true);
  };

  const save = async () => {
    setBusy(true);
    try {
      await api.put("/permissions", { matrix: data.matrix });
      toast.success("Permissions updated"); setDirty(false);
    } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const reset = async () => {
    if (!window.confirm("Reset all permissions to default? This cannot be undone.")) return;
    setBusy(true);
    try { const { data } = await api.post("/permissions/reset"); await load(); toast.success("Reset to defaults"); }
    catch { toast.error("Reset failed"); }
    finally { setBusy(false); }
  };

  const rows = useMemo(() => {
    if (!data) return [];
    return data.roles.map((r) => ({ role: r, cells: data.modules.map((m) => ({ module: m, actions: data.actions.map((a) => ({ action: a, on: !!data.matrix?.[r]?.[m]?.[a] })) })) }));
  }, [data]);

  if (!isAdmin) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto" data-testid="perm-forbidden">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Admin only</div>
      <p className="text-muted-foreground mt-2">Role &amp; Permission Management is available to Admin and Super Admin.</p>
    </div>
  );

  if (!data) return <div className="text-muted-foreground">Loading permission matrix…</div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><KeyRound size={12} /> Access Control</div>
          <h1 className="font-display text-4xl leading-tight">Role &amp; Permission Management</h1>
          <p className="text-sm text-muted-foreground mt-1">Configure View, Add, Edit, Delete, Assign and Export per role and module. Delete is hard-locked to Admin &amp; Super Admin; only the Super Admin can change Super Admin / Admin privileges.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => { setLog(null); loadLog(); }} data-testid="perm-deletion-log-btn"><ScrollText size={14} className="mr-2" />Deletion audit log</Button>
          {isSuper && <Button variant="outline" onClick={reset} disabled={busy} data-testid="perm-reset"><RotateCcw size={14} className="mr-2" />Reset to defaults</Button>}
          <Button onClick={save} disabled={!dirty || busy} className="bg-brand text-white hover:bg-brand-600 disabled:opacity-50" data-testid="perm-save"><Save size={14} className="mr-2" />{busy ? "Saving…" : dirty ? "Save changes" : "Saved"}</Button>
        </div>
      </div>

      <div className="rounded-lg border border-border bg-brand-50 p-4 text-sm text-brand flex gap-3">
        <Info size={16} className="mt-0.5 shrink-0" />
        <div>
          Enforcement — Delete, Export and Assign are enforced by one central backend policy middleware on every API request (including the AI Voice Agent and direct API calls). Every deletion and every blocked attempt is written to the audit log below. Module-specific role checks for view/add/edit continue to apply.
          <span className="block mt-1 text-xs text-brand/70">Last updated: {data.updated_at ? new Date(data.updated_at).toLocaleString("en-IN") : "—"}</span>
        </div>
      </div>

      <div className="space-y-8">
        {rows.map((r) => (
          <div key={r.role} className="rounded-xl border border-border bg-card overflow-hidden" data-testid={`perm-role-${r.role}`}>
            <div className="px-6 py-4 bg-muted/40 border-b border-border flex items-center justify-between">
              <div>
                <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Role</div>
                <div className="font-display text-xl">{roleLabel(r.role)}</div>
              </div>
              <div className="text-xs text-muted-foreground">{locked(r.role) ? "Locked · Super Admin only" : `${r.cells.length} modules · ${data.actions.length} actions each`}</div>
            </div>
            <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[760px]">
              <thead className="text-xs uppercase tracking-widest text-muted-foreground">
                <tr>
                  <th className="text-left px-6 py-2 w-40">Module</th>
                  {data.actions.map((a) => <th key={a} className="text-center px-3 py-2">{a === "create" ? "add" : a}</th>)}
                  <th className="text-right px-6 py-2 w-32">Row</th>
                </tr>
              </thead>
              <tbody>
                {r.cells.map((c) => (
                  <tr key={c.module} className="border-t border-border">
                    <td className="px-6 py-2 font-medium capitalize">{c.module}</td>
                    {c.actions.map((a) => (
                      <td key={a.action} className="text-center px-3 py-2">
                        <Checkbox
                          checked={a.on}
                          onCheckedChange={() => toggle(r.role, c.module, a.action)}
                          data-testid={`perm-${r.role}-${c.module}-${a.action}`}
                          disabled={locked(r.role) || (a.action === "delete" && !["super_admin", "admin"].includes(r.role))}
                        />
                      </td>
                    ))}
                    <td className="text-right px-6 py-2">
                      <button className="text-xs text-brand hover:underline mr-3 disabled:opacity-40" onClick={() => setRow(r.role, c.module, true)} disabled={locked(r.role)}>All</button>
                      <button className="text-xs text-muted-foreground hover:underline disabled:opacity-40" onClick={() => setRow(r.role, c.module, false)} disabled={locked(r.role)}>None</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        ))}
      </div>
      <HabitPermissions />
      <AdsPermissions />
      <BillPermissions />
      <Dialog open={log !== null} onOpenChange={(o) => !o && setLog(null)}>
        <DialogContent className="max-w-3xl" data-testid="deletion-log-dialog">
          <DialogHeader><DialogTitle className="font-display text-2xl">Deletion audit log</DialogTitle><DialogDescription>Every delete (and every blocked attempt) with user, module, record, date and time (IST).</DialogDescription></DialogHeader>
          <Input placeholder="Filter by user, module or record…" value={logFilter} onChange={(e) => setLogFilter(e.target.value)} data-testid="deletion-log-filter" />
          <div className="max-h-[60vh] overflow-y-auto divide-y divide-border text-sm">
            {log?.length === 0 && <div className="py-6 text-center text-muted-foreground">No deletions recorded yet.</div>}
            {log?.filter((l) => !logFilter || `${l.user_name} ${l.module} ${l.record_summary} ${l.role}`.toLowerCase().includes(logFilter.toLowerCase())).map((l) => (
              <div key={l.id} className="py-2 flex items-start justify-between gap-3" data-testid={`deletion-log-row-${l.id}`}>
                <div>
                  <div className="font-medium">{l.user_name} <span className="text-muted-foreground font-normal">· {roleLabel(l.role || "")}</span></div>
                  <div className="text-xs text-muted-foreground">{l.module} · {l.record_summary || l.record_id || l.path} · via {l.via}{l.ip ? ` · ${l.ip}` : ""}</div>
                </div>
                <div className="text-right shrink-0">
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${l.status === "blocked" ? "bg-red-50 text-red-700" : l.soft_delete ? "bg-amber-50 text-amber-700" : "bg-emerald-50 text-emerald-700"}`}>{l.status === "blocked" ? "BLOCKED" : l.soft_delete ? "RECYCLE BIN" : "DELETED"}</span>
                  <div className="text-[11px] text-muted-foreground mt-0.5">{l.date_ist} {l.time_ist}</div>
                </div>
              </div>
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
