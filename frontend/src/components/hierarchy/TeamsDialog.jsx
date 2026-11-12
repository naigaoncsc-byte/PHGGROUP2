import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Users2, Plus, Pencil, Trash2, Check, X } from "lucide-react";
import { toast } from "sonner";

const EMPTY = { name: "", manager_id: "", department: "" };

export function TeamsDialog({ open, onOpenChange, users, onChanged }) {
  const [teams, setTeams] = useState([]);
  const [form, setForm] = useState(EMPTY);
  const [editing, setEditing] = useState(null);
  const [busy, setBusy] = useState(false);
  const managers = users.filter((u) => ["senior_manager", "manager", "team_leader", "admin"].includes(u.role));

  const load = () => api.get("/teams").then((r) => setTeams(r.data)).catch(() => setTeams([]));
  useEffect(() => { if (open) load(); }, [open]);

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (editing) await api.put(`/teams/${editing}`, form); else await api.post("/teams", form);
      toast.success(editing ? "Team updated" : "Team created");
      setForm(EMPTY); setEditing(null); load(); onChanged?.();
    } catch (err) { toast.error(formatApiError(err.response?.data?.detail)); } finally { setBusy(false); }
  };
  const del = async (t) => {
    if (!(await confirmDelete("Teams", `Delete team "${t.name}"?`))) return;
    try { await api.delete(`/teams/${t.id}`); toast.success("Team deleted"); load(); onChanged?.(); }
    catch (err) { toast.error(formatApiError(err.response?.data?.detail)); }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl" data-testid="teams-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl flex items-center gap-2"><Users2 size={18} className="text-brand" />Teams</DialogTitle>
          <DialogDescription>Group staff into teams and name the team's manager. Lead visibility follows each person's <b>Reports to</b> setting.</DialogDescription>
        </DialogHeader>
        <form onSubmit={save} className="grid grid-cols-1 sm:grid-cols-[1fr_1fr_auto] gap-2 items-end" data-testid="team-form">
          <div><Label>Team name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="e.g. Team A – Vasai" data-testid="team-name" /></div>
          <div><Label>Team manager</Label>
            <Select value={form.manager_id || "__none__"} onValueChange={(v) => setForm({ ...form, manager_id: v === "__none__" ? "" : v })}>
              <SelectTrigger data-testid="team-manager"><SelectValue placeholder="—" /></SelectTrigger>
              <SelectContent><SelectItem value="__none__">— None —</SelectItem>{managers.map((m) => <SelectItem key={m.id} value={m.id}>{m.name} · {m.role.replace(/_/g, " ")}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <div className="flex gap-1">
            <Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="team-save">{editing ? <Check size={14} /> : <Plus size={14} />}</Button>
            {editing && <Button type="button" variant="outline" onClick={() => { setEditing(null); setForm(EMPTY); }} data-testid="team-cancel"><X size={14} /></Button>}
          </div>
        </form>
        <div className="rounded-lg border border-border divide-y divide-border max-h-[40vh] overflow-y-auto">
          {teams.length === 0 && <div className="p-6 text-center text-sm text-muted-foreground" data-testid="teams-empty">No teams yet.</div>}
          {teams.map((t) => (
            <div key={t.id} className="flex items-center justify-between gap-2 px-3 py-2 text-sm" data-testid={`team-row-${t.id}`}>
              <div className="min-w-0"><div className="font-medium truncate">{t.name}</div><div className="text-[11px] text-muted-foreground">{t.manager_name ? `Manager: ${t.manager_name}` : "No manager"} · {t.members} member{t.members === 1 ? "" : "s"}</div></div>
              <div className="shrink-0 flex gap-1">
                <Button variant="ghost" size="sm" onClick={() => { setEditing(t.id); setForm({ name: t.name, manager_id: t.manager_id || "", department: t.department || "" }); }} data-testid={`team-edit-${t.id}`}><Pencil size={13} /></Button>
                <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(t)} data-testid={`team-del-${t.id}`}><Trash2 size={13} className="text-destructive" /></Button>
              </div>
            </div>
          ))}
        </div>
      </DialogContent>
    </Dialog>
  );
}
