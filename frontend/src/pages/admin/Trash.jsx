import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { ShieldAlert, RotateCcw, Trash2, Archive, User, Flame } from "lucide-react";

const TEMP_ICON = { cold: "❄", warm: "◐", hot: "🔥" };

export default function AdminTrash() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [items, setItems] = useState([]);
  const [eligibleStaff, setEligibleStaff] = useState([]);
  const [restoreOpen, setRestoreOpen] = useState(false);
  const [target, setTarget] = useState(null);
  const [assignTo, setAssignTo] = useState("__keep__");
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!isSuper) return;
    try { const { data } = await api.get("/leads/trash/list"); setItems(data); }
    catch { setItems([]); }
  };

  useEffect(() => {
    if (!isSuper) return;
    load();
    api.get("/staff/eligible-for-leads").then((r) => setEligibleStaff(r.data.items || [])).catch(() => setEligibleStaff([]));
  }, [isSuper]);

  const openRestore = (lead) => {
    setTarget(lead);
    setAssignTo(lead.assigned_to || "__keep__");
    setRestoreOpen(true);
  };

  const doRestore = async () => {
    if (!target) return;
    setBusy(true);
    try {
      const body = {};
      if (assignTo === "__unassigned__") { body.assigned_to = ""; body.assigned_to_name = ""; }
      else if (assignTo !== "__keep__") {
        const s = eligibleStaff.find((x) => x.id === assignTo);
        body.assigned_to = assignTo;
        body.assigned_to_name = s?.name || "";
      }
      await api.post(`/leads/trash/${target.id}/restore`, body);
      toast.success("Lead restored");
      setRestoreOpen(false); load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Restore failed"); }
    finally { setBusy(false); }
  };

  const purge = async (lead) => {
    if (!(await confirmDelete("Recycle Bin", `Permanently delete "${lead.name}"? This cannot be undone.`))) return;
    try { await api.delete(`/leads/trash/${lead.id}/purge`); toast.success("Purged"); load(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Purge failed"); }
  };

  const emptyAll = async () => {
    if (items.length === 0) return;
    if (!(await confirmDelete("Recycle Bin", `Empty recycle bin? ${items.length} leads will be permanently deleted.`))) return;
    try { const { data } = await api.post("/leads/trash/empty"); toast.success(`Purged ${data.purged} leads`); load(); }
    catch { toast.error("Failed"); }
  };

  if (!isSuper) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Super Admin only</div>
      <p className="text-muted-foreground mt-2">The lead recycle bin is available exclusively to the Super Admin.</p>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><Archive size={12} /> Recovery</div>
          <h1 className="font-display text-4xl leading-tight">Lead Recycle Bin</h1>
          <p className="text-sm text-muted-foreground mt-1">Every lead deleted by staff or admin lands here. Restore it, reassign it to a different agent, or purge forever.</p>
        </div>
        <Button data-perm="delete" variant="outline" onClick={emptyAll} disabled={items.length === 0} data-testid="empty-trash-btn"><Trash2 size={14} className="mr-1" />Empty bin</Button>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Phone</th>
              <th className="text-left px-4 py-3">Source</th>
              <th className="text-left px-4 py-3">Temp</th>
              <th className="text-left px-4 py-3">Deleted by</th>
              <th className="text-left px-4 py-3">Deleted at</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground"><Archive className="mx-auto mb-3 text-muted-foreground" size={28} />Recycle bin is empty. Nothing to restore.</td></tr>}
            {items.map((l) => (
              <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`trash-row-${l.id}`}>
                <td className="px-4 py-3 font-medium">{l.name}<div className="text-xs text-muted-foreground truncate max-w-[220px]">{l.interest}</div></td>
                <td className="px-4 py-3 text-muted-foreground">{l.phone}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{l.source}</span></td>
                <td className="px-4 py-3 text-xs">{TEMP_ICON[l.temperature || "warm"]} {l.temperature || "warm"}</td>
                <td className="px-4 py-3 text-xs">
                  <div className="flex items-center gap-1"><User size={11} className="text-muted-foreground" /><span>{l.deleted_by_name || l.deleted_by || "—"}</span></div>
                  <div className="text-[10px] uppercase tracking-widest text-muted-foreground">{l.deleted_by_role?.replace("_", " ")}</div>
                </td>
                <td className="px-4 py-3 text-xs text-muted-foreground">{l.deleted_at ? new Date(l.deleted_at).toLocaleString("en-IN") : "—"}</td>
                <td className="px-4 py-3 text-right">
                  <Button variant="outline" size="sm" onClick={() => openRestore(l)} data-testid={`restore-${l.id}`}><RotateCcw size={13} className="mr-1" />Restore</Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => purge(l)} data-testid={`purge-${l.id}`}><Flame size={13} className="text-destructive" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={restoreOpen} onOpenChange={setRestoreOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">Restore lead</DialogTitle></DialogHeader>
          <div className="space-y-3" data-testid="restore-form">
            <p className="text-sm text-muted-foreground">Restoring <b className="text-foreground">{target?.name}</b> back to the active pipeline. Optionally reassign to a different staff member.</p>
            <div>
              <Label>Assign lead to</Label>
              <Select value={assignTo} onValueChange={setAssignTo}>
                <SelectTrigger data-testid="restore-assign"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="__keep__">Keep previous assignee ({target?.assigned_to_name || "unassigned"})</SelectItem>
                  <SelectItem value="__unassigned__">— Unassigned —</SelectItem>
                  {eligibleStaff.map((s) => (
                    <SelectItem key={s.id} value={s.id}>{s.name} · {String(s.role || "").replace("_", " ")}{s.branch ? ` (${s.branch})` : ""}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </div>
          <DialogFooter>
            <Button onClick={doRestore} disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="restore-submit"><RotateCcw size={13} className="mr-1" />{busy ? "Restoring…" : "Restore lead"}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
