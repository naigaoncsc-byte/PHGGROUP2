import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Megaphone, Plus, Trash2, Eye, EyeOff, Clock } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";

export default function SystemSettingsCard() {
  const { user } = useAuth();
  const isSuperAdmin = user?.role === "super_admin";
  const canEditSettings = ["super_admin", "admin"].includes(user?.role);
  const [notices, setNotices] = useState([]);
  const [dlgOpen, setDlgOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState({ title: "", body: "", active: true });
  const [cutoff, setCutoff] = useState("10:00");
  const [savingCutoff, setSavingCutoff] = useState(false);

  const load = async () => {
    if (isSuperAdmin) {
      try { const { data } = await api.get("/notices"); setNotices(data); } catch { setNotices([]); }
    }
    try { const { data } = await api.get("/settings/system"); setCutoff(data.late_cutoff_time || "10:00"); } catch {}
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, []);

  const openNew = () => { setEditing(null); setForm({ title: "", body: "", active: true }); setDlgOpen(true); };
  const openEdit = (n) => { setEditing(n); setForm({ title: n.title, body: n.body, active: n.active }); setDlgOpen(true); };

  const submitNotice = async (e) => {
    e.preventDefault();
    if (!form.title.trim() || !form.body.trim()) { toast.error("Title and body required"); return; }
    try {
      if (editing) await api.patch(`/notices/${editing.id}`, form);
      else await api.post("/notices", form);
      toast.success(editing ? "Notice updated" : "Notice published");
      setDlgOpen(false);
      load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
  };

  const del = async (n) => {
    if (!(await confirmDelete("Notices", `Delete notice "${n.title}"?`))) return;
    await api.delete(`/notices/${n.id}`);
    toast.success("Deleted"); load();
  };

  const saveCutoff = async () => {
    setSavingCutoff(true);
    try {
      await api.patch("/settings/system", { late_cutoff_time: cutoff });
      toast.success(`Late cutoff set to ${cutoff} IST`);
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setSavingCutoff(false); }
  };

  return (
    <div className="grid md:grid-cols-2 gap-6">
      {/* Notice publisher */}
      {isSuperAdmin && (
        <div className="rounded-xl border border-border bg-card p-6" data-testid="notices-card">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Megaphone size={16} className="text-gold-dark" />
              <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Important notice</div>
            </div>
            <Button size="sm" onClick={openNew} className="bg-brand text-white hover:bg-brand-600" data-testid="new-notice-btn"><Plus size={12} className="mr-1" />New</Button>
          </div>
          <p className="text-xs text-muted-foreground mb-3">Publish a notice that pops up on every user's first screen after login. Only one notice is active at a time.</p>
          {notices.length === 0 ? (
            <div className="rounded-lg border border-dashed border-border p-6 text-center text-sm text-muted-foreground">No notices yet.</div>
          ) : (
            <ul className="space-y-2">
              {notices.map((n) => (
                <li key={n.id} className={`rounded-lg border p-3 flex items-start gap-2 ${n.active ? "border-gold bg-gold/5" : "border-border bg-muted/30"}`} data-testid={`notice-${n.id}`}>
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-sm truncate">{n.title}</span>
                      {n.active && <span className="text-[9px] uppercase tracking-widest bg-gold text-brand-900 px-1.5 py-0.5 rounded">Active</span>}
                    </div>
                    <p className="text-xs text-muted-foreground line-clamp-2 mt-0.5">{n.body}</p>
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => openEdit(n)}>{n.active ? <Eye size={13} /> : <EyeOff size={13} />}</Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(n)}><Trash2 size={13} className="text-destructive" /></Button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {/* Late cutoff */}
      {canEditSettings && (
        <div className="rounded-xl border border-border bg-card p-6" data-testid="late-cutoff-card">
          <div className="flex items-center gap-2 mb-3">
            <Clock size={16} className="text-brand" />
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Attendance</div>
          </div>
          <div className="font-display text-lg mb-1">Late cutoff time (IST)</div>
          <p className="text-xs text-muted-foreground mb-4">Staff logging in after this time are auto-marked <strong className="text-amber-800">late</strong> instead of present. Format HH:MM in 24-hour IST.</p>
          <div className="flex gap-2 items-center">
            <Input type="time" value={cutoff} onChange={(e) => setCutoff(e.target.value)} className="w-40" data-testid="cutoff-input" />
            <Button onClick={saveCutoff} disabled={savingCutoff} className="bg-brand text-white hover:bg-brand-600" data-testid="cutoff-save">{savingCutoff ? "Saving…" : "Save"}</Button>
          </div>
        </div>
      )}

      <Dialog open={dlgOpen} onOpenChange={setDlgOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit notice" : "New notice"}</DialogTitle></DialogHeader>
          <form onSubmit={submitNotice} className="space-y-3">
            <div><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="n-title" placeholder="e.g. Office closed on Aug 15" /></div>
            <div><Label>Message</Label><Textarea required rows={5} value={form.body} onChange={(e) => setForm({ ...form, body: e.target.value })} data-testid="n-body" placeholder="Details staff will see on login…" /></div>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={form.active} onChange={(e) => setForm({ ...form, active: e.target.checked })} data-testid="n-active" />
              Show as active notice (deactivates any other active notice)
            </label>
            <DialogFooter>
              <Button variant="outline" type="button" onClick={() => setDlgOpen(false)}>Cancel</Button>
              <Button type="submit" className="bg-brand text-white hover:bg-brand-600" data-testid="n-submit">{editing ? "Update" : "Publish"}</Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
