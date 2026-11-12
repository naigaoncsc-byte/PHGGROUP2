import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/context/AuthContext";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import { ExportImportBar } from "@/components/ExportImportBar";

const EMPTY = { name: "", email: "", phone: "", role: "sales_executive", designation: "", department: "", branch: "", salary: 0, status: "active" };
const ROLES = ["super_admin", "admin", "senior_manager", "manager", "team_leader", "sales_executive", "telecaller", "reception", "hr", "accountant", "legal", "document_executive"];

export default function AdminStaff() {
  const { user } = useAuth();
  const canAccess = user && ["super_admin", "admin", "senior_manager", "manager", "hr"].includes(user.role);
  const [items, setItems] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!canAccess) return;
    try { const { data } = await api.get("/staff"); setItems(data); }
    catch { setItems([]); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [canAccess]);

  const submit = async (e) => {
    e.preventDefault();
    const chk = validatePhone(form.phone, { required: true });
    if (!chk.ok) { toast.error(chk.error); return; }
    setBusy(true);
    try {
      const payload = { ...form, salary: Number(form.salary) || 0 };
      if (editing) await api.put(`/staff/${editing.id}`, payload);
      else await api.post("/staff", payload);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };
  const del = async (s) => {
    if (!(await confirmDelete("Staff", `Delete ${s.name}?`))) return;
    try { await api.delete(`/staff/${s.id}`); toast.success("Deleted"); load(); } catch { toast.error("Failed"); }
  };

  if (!canAccess) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Access restricted</div>
      <p className="text-muted-foreground mt-2">Staff management is available to Super Admin, Admin, Manager and HR roles.</p>
    </div>
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">People</div><h1 className="font-display text-4xl leading-tight">Staff</h1></div>
        <Button onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-staff-btn"><Plus size={14} className="mr-1" />Add staff</Button>
      </div>
      <ExportImportBar module="staff" label="Staff" />

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Role</th>
              <th className="text-left px-4 py-3">Department</th>
              <th className="text-left px-4 py-3">Branch</th>
              <th className="text-left px-4 py-3">Phone</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground">No staff records yet.</td></tr>}
            {items.map((s) => (
              <tr key={s.id} className="border-t border-border hover:bg-muted/30">
                <td className="px-4 py-3"><div className="font-medium">{s.name}</div><div className="text-xs text-muted-foreground">{s.email}</div></td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{s.role.replace("_", " ")}</span></td>
                <td className="px-4 py-3">{s.department}</td>
                <td className="px-4 py-3">{s.branch}</td>
                <td className="px-4 py-3 text-muted-foreground">{s.phone}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-gold/15 text-gold-dark px-2 py-0.5 rounded">{s.status}</span></td>
                <td className="px-4 py-3 text-right">
                  <Button variant="ghost" size="sm" onClick={() => { setEditing(s); setForm({ ...EMPTY, ...s }); setOpen(true); }}><Pencil size={14} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(s)}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit staff" : "New staff"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="staff-form">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="s-name" /></div>
              <div><Label>Email</Label><Input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="s-email" /></div>
              <div><Label>Phone</Label><PhoneInput required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="s-phone" /></div>
              <div><Label>Role</Label>
                <Select value={form.role} onValueChange={(v) => setForm({ ...form, role: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{ROLES.map(r => <SelectItem key={r} value={r}>{r.replace("_", " ")}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Designation</Label><Input value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} /></div>
              <div><Label>Department</Label><Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} /></div>
              <div><Label>Branch</Label><Input value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} /></div>
              <div><Label>Salary (₹)</Label><Input type="number" value={form.salary} onChange={(e) => setForm({ ...form, salary: e.target.value })} /></div>
              <div><Label>Status</Label>
                <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="active">active</SelectItem><SelectItem value="onboarding">onboarding</SelectItem><SelectItem value="on_leave">on leave</SelectItem><SelectItem value="terminated">terminated</SelectItem></SelectContent>
                </Select>
              </div>
            </div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="s-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
