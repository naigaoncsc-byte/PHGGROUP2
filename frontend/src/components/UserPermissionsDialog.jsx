import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { toast } from "sonner";
import { ShieldCheck, RotateCcw, Loader2, Info } from "lucide-react";

/**
 * UserPermissionsDialog
 * Super Admin only. Sets a per-user permissions override on top of role default.
 *
 * Props:
 *   open              (bool)
 *   onOpenChange      (bool) => void
 *   userId            string
 *   userName          string
 */
export default function UserPermissionsDialog({ open, onOpenChange, userId, userName }) {
  const [data, setData] = useState(null);      // {role_default, override, modules, actions}
  const [override, setOverride] = useState({}); // {module: {action: bool}}
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    if (!userId) return;
    setLoading(true);
    try {
      const { data } = await api.get(`/users/${userId}/permissions`);
      setData(data);
      setOverride(data.override || {});
    } catch (err) {
      toast.error(err.response?.data?.detail || "Failed to load permissions");
    } finally { setLoading(false); }
  };

  useEffect(() => { if (open) load(); /* eslint-disable-next-line */ }, [open, userId]);

  // effective value: override wins if set, else role default
  const eff = (mod, act) => {
    const o = override?.[mod]?.[act];
    if (typeof o === "boolean") return o;
    return !!data?.role_default?.[mod]?.[act];
  };
  const hasOverride = (mod, act) => typeof override?.[mod]?.[act] === "boolean";

  const toggle = (mod, act) => {
    const cur = eff(mod, act);
    const roleDefault = !!data?.role_default?.[mod]?.[act];
    setOverride((prev) => {
      const modObj = { ...(prev[mod] || {}) };
      // Toggle: new value is the opposite of current effective
      const next = !cur;
      // If next matches the role default, remove the override entry (no override needed)
      if (next === roleDefault) {
        delete modObj[act];
      } else {
        modObj[act] = next;
      }
      const out = { ...prev };
      if (Object.keys(modObj).length === 0) delete out[mod]; else out[mod] = modObj;
      return out;
    });
  };

  const clearAll = () => setOverride({});

  const save = async () => {
    setBusy(true);
    try {
      await api.put(`/users/${userId}/permissions`, { permissions_override: override });
      toast.success("Permissions saved");
      onOpenChange?.(false);
    } catch (err) {
      toast.error(err.response?.data?.detail || "Save failed");
    } finally { setBusy(false); }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-3xl max-h-[90vh] overflow-y-auto" data-testid="user-permissions-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2">
            <ShieldCheck size={20} className="text-brand" /> Permissions — {userName}
          </DialogTitle>
          <p className="text-xs text-muted-foreground mt-1">
            Grant or revoke specific actions <strong>only for this user</strong>. Cells with a dot are overrides; blanks follow the {data?.role?.replace(/_/g, " ")} role default.
          </p>
        </DialogHeader>

        {loading || !data ? (
          <div className="py-16 text-center text-sm text-muted-foreground">Loading permissions…</div>
        ) : (
          <>
            <div className="rounded-md bg-brand-50 border border-brand-100 text-brand-900 text-xs p-3 flex items-start gap-2 mb-3">
              <Info size={14} className="text-brand mt-0.5 shrink-0" />
              <div>
                Role default rules apply unless you check/uncheck below. To reset a specific cell to role default, toggle it back.
              </div>
            </div>

            <div className="overflow-x-auto -mx-2 md:mx-0">
              <table className="w-full text-sm min-w-[560px]">
                <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
                  <tr>
                    <th className="text-left px-3 py-2">Module</th>
                    {data.actions.map((a) => (
                      <th key={a} className="text-center px-3 py-2">{a}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.modules.map((mod) => (
                    <tr key={mod} className="border-t border-border/50" data-testid={`perm-row-${mod}`}>
                      <td className="px-3 py-2 font-medium">{mod}</td>
                      {data.actions.map((act) => (
                        <td key={act} className="text-center px-3 py-2">
                          <label className="inline-flex items-center gap-1 cursor-pointer">
                            <Checkbox
                              checked={eff(mod, act)}
                              onCheckedChange={() => toggle(mod, act)}
                              data-testid={`perm-${mod}-${act}`}
                              aria-label={`${act} ${mod}`}
                            />
                            {hasOverride(mod, act) && (
                              <span className="w-1.5 h-1.5 rounded-full bg-brand" aria-label="overridden" title="Overridden" />
                            )}
                          </label>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="flex justify-between mt-4">
              <Button variant="outline" size="sm" onClick={clearAll} disabled={busy} data-testid="perm-clear">
                <RotateCcw size={13} className="mr-1.5" /> Clear all overrides
              </Button>
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => onOpenChange?.(false)} disabled={busy}>Cancel</Button>
                <Button onClick={save} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="perm-save">
                  {busy ? <Loader2 size={14} className="mr-2 animate-spin" /> : <ShieldCheck size={14} className="mr-2" />}
                  {busy ? "Saving…" : "Save permissions"}
                </Button>
              </div>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
