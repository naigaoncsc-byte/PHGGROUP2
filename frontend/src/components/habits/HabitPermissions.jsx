import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Save, Flame } from "lucide-react";

const roleLabel = (r) => r.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
const DELETE_KEYS = ["delete", "delete_history"];
const ADMINS = ["super_admin", "admin"];

/** Role × 15-action matrix for the Habit Tracker (section inside Role & Permission Management). */
export function HabitPermissions() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/habits/permissions").then((r) => setData(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  useEffect(() => { load(); }, []);
  if (!data) return null;
  const locked = (role) => role === "super_admin" || (!isSuper && role === "admin");
  const toggle = (role, key) => {
    if (DELETE_KEYS.includes(key) && !ADMINS.includes(role)) { toast.error("Delete permissions are reserved for Admin and Super Admin."); return; }
    setData((d) => ({ ...d, matrix: { ...d.matrix, [role]: { ...d.matrix[role], [key]: !d.matrix[role][key] } } }));
  };
  const save = async () => {
    setBusy(true);
    try { await api.put("/habits/permissions", { matrix: data.matrix }); toast.success("Habit Tracker permissions updated"); load(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };
  const roles = data.roles.filter((r) => r !== "customer");
  return (
    <section className="rounded-xl border border-border bg-card" data-testid="habit-permissions">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-border">
        <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><Flame size={11} />Habit Tracker</div><div className="font-display text-xl">Habit Tracker permissions</div><p className="text-xs text-muted-foreground">15 independent controls per role. Per-employee overrides are set from Users → Habit permissions. Changes apply immediately (backend, pages and Voice Agent).</p></div>
        <Button onClick={save} disabled={busy} data-testid="habit-perm-save"><Save size={14} className="mr-2" />Save habit permissions</Button>
      </div>
      <div className="overflow-x-auto">
        <table className="text-xs min-w-[1100px] w-full">
          <thead className="bg-muted/50"><tr><th className="text-left px-3 py-2 sticky left-0 bg-muted/50">Role</th>{data.actions.map((a) => <th key={a.key} className="px-2 py-2 text-center font-medium whitespace-normal leading-tight max-w-[88px]">{a.label}</th>)}</tr></thead>
          <tbody>
            {roles.map((r) => (
              <tr key={r} className="border-t border-border" data-testid={`habit-perm-row-${r}`}>
                <td className="px-3 py-2 font-medium sticky left-0 bg-card whitespace-nowrap">{roleLabel(r)}{locked(r) && <span className="ml-1 text-[10px] text-muted-foreground">(locked)</span>}</td>
                {data.actions.map((a) => (
                  <td key={a.key} className="text-center px-2 py-2">
                    <input type="checkbox" className="h-4 w-4 accent-[hsl(var(--brand))]" checked={!!data.matrix[r]?.[a.key]} disabled={locked(r) || (DELETE_KEYS.includes(a.key) && !ADMINS.includes(r))} onChange={() => toggle(r, a.key)} data-testid={`habit-perm-${r}-${a.key}`} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

/** Per-employee override dialog (Users page). Tri-state: inherit from role / allow / deny. */
export function HabitUserPermsDialog({ userId, onClose }) {
  const [d, setD] = useState(null);
  const [ov, setOv] = useState({});
  useEffect(() => { if (userId) api.get(`/habits/permissions/user/${userId}`).then((r) => { setD(r.data); setOv(r.data.override || {}); }).catch((e) => toast.error(formatApiError(e.response?.data?.detail))); }, [userId]);
  const save = async () => {
    try { await api.put(`/habits/permissions/user/${userId}`, { override: ov }); toast.success("Employee habit permissions saved"); onClose(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };
  return (
    <Dialog open={!!userId} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg" data-testid="habit-user-perms-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl">Habit permissions · {d?.user?.name}</DialogTitle><DialogDescription>Override the {d?.user?.role ? roleLabel(d.user.role) : ""} role defaults for this employee only.</DialogDescription></DialogHeader>
        {d && (
          <div className="space-y-1 max-h-[60vh] overflow-y-auto">
            {d.actions.map((a) => {
              const state = a.key in ov ? (ov[a.key] ? "allow" : "deny") : "inherit";
              const lockedDel = DELETE_KEYS.includes(a.key) && !ADMINS.includes(d.user.role);
              return (
                <div key={a.key} className="flex items-center justify-between gap-2 py-1 text-sm" data-testid={`habit-uperm-${a.key}`}>
                  <span>{a.label} <span className={`ml-1 text-[10px] ${d.effective[a.key] ? "text-emerald-600" : "text-muted-foreground"}`}>· role default {d.matrix?.[a.key] ?? (d.effective[a.key] && !(a.key in ov) ? "yes" : (a.key in ov) ? "" : "no")}</span></span>
                  <select value={state} disabled={lockedDel} onChange={(e) => { const v = e.target.value; setOv((p) => { const n = { ...p }; if (v === "inherit") delete n[a.key]; else n[a.key] = v === "allow"; return n; }); }} className="h-7 rounded-md border border-border bg-background px-1 text-xs" data-testid={`habit-uperm-select-${a.key}`}>
                    <option value="inherit">Inherit</option><option value="allow">Allow</option><option value="deny">Deny</option>
                  </select>
                </div>
              );
            })}
          </div>
        )}
        <div className="flex justify-end gap-2"><Button variant="outline" onClick={() => setOv({})} data-testid="habit-uperm-reset">Reset to role</Button><Button onClick={save} data-testid="habit-uperm-save">Save</Button></div>
      </DialogContent>
    </Dialog>
  );
}
