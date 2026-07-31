import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ShieldAlert, KeyRound, Save, RotateCcw, Info } from "lucide-react";
import { toast, Toaster } from "sonner";

const roleLabel = (r) => r.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

export default function AdminPermissions() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [data, setData] = useState(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const { data } = await api.get("/permissions");
      setData(data); setDirty(false);
    } catch { toast.error("Failed to load permissions"); }
  };
  useEffect(() => { if (isSuper) load(); }, [isSuper]);

  const toggle = (role, module, action) => {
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
      m[role] = { ...m[role], [module]: Object.fromEntries(d.actions.map((a) => [a, value])) };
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

  if (!isSuper) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Super Admin only</div>
      <p className="text-muted-foreground mt-2">Permission management is available exclusively to the Super Admin.</p>
    </div>
  );

  if (!data) return <div className="text-muted-foreground">Loading permission matrix…</div>;

  return (
    <div className="space-y-6">
      <Toaster position="top-right" richColors />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><KeyRound size={12} /> Access Control</div>
          <h1 className="font-display text-4xl leading-tight">Roles &amp; Permissions</h1>
          <p className="text-sm text-muted-foreground mt-1">Configure what each role can view, create, edit and delete across every module.</p>
        </div>
        <div className="flex gap-2">
          <Button variant="outline" onClick={reset} disabled={busy} data-testid="perm-reset"><RotateCcw size={14} className="mr-2" />Reset to defaults</Button>
          <Button onClick={save} disabled={!dirty || busy} className="bg-brand text-white hover:bg-brand-600 disabled:opacity-50" data-testid="perm-save"><Save size={14} className="mr-2" />{busy ? "Saving…" : dirty ? "Save changes" : "Saved"}</Button>
        </div>
      </div>

      <div className="rounded-lg border border-border bg-brand-50 p-4 text-sm text-brand flex gap-3">
        <Info size={16} className="mt-0.5 shrink-0" />
        <div>
          Enforcement notes — this matrix is authoritative for UI visibility. Backend endpoints are still gated by hardcoded role checks (super_admin / admin / manager / hr / accountant / legal etc). Full dynamic enforcement will ship in the next release.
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
              <div className="text-xs text-muted-foreground">{r.cells.length} modules · {data.actions.length} actions each</div>
            </div>
            <div className="overflow-x-auto">
            <table className="w-full text-sm min-w-[760px]">
              <thead className="text-xs uppercase tracking-widest text-muted-foreground">
                <tr>
                  <th className="text-left px-6 py-2 w-40">Module</th>
                  {data.actions.map((a) => <th key={a} className="text-center px-3 py-2">{a}</th>)}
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
                          disabled={r.role === "super_admin"}
                        />
                      </td>
                    ))}
                    <td className="text-right px-6 py-2">
                      <button className="text-xs text-brand hover:underline mr-3 disabled:opacity-40" onClick={() => setRow(r.role, c.module, true)} disabled={r.role === "super_admin"}>All</button>
                      <button className="text-xs text-muted-foreground hover:underline disabled:opacity-40" onClick={() => setRow(r.role, c.module, false)} disabled={r.role === "super_admin"}>None</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
