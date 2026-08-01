import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2, ShieldAlert, User as UserIcon, ShieldCheck } from "lucide-react";
import { toast, Toaster } from "sonner";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import UserPermissionsDialog from "@/components/UserPermissionsDialog";

const EMPTY = { name: "", email: "", phone: "", branch: "", role: "manager", password: "", active: true };

const ROLE_LABEL = (r) => (r || "").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

const ROLE_BADGE = {
  super_admin: "bg-red-100 text-red-700 border-red-200",
  admin: "bg-purple-100 text-purple-700 border-purple-200",
  manager: "bg-brand-50 text-brand border-brand-100",
  team_leader: "bg-amber-100 text-amber-800 border-amber-200",
  sales_executive: "bg-emerald-100 text-emerald-800 border-emerald-200",
  telecaller: "bg-sky-100 text-sky-700 border-sky-200",
  hr: "bg-pink-100 text-pink-700 border-pink-200",
  accountant: "bg-teal-100 text-teal-700 border-teal-200",
  legal: "bg-slate-100 text-slate-700 border-slate-200",
};

export default function AdminUsers() {
  const { user } = useAuth();
  const canAccess = user && ["super_admin", "admin"].includes(user.role);
  const [items, setItems] = useState([]);
  const [allowedRoles, setAllowedRoles] = useState([]);
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [permUser, setPermUser] = useState(null); // {id, name} for permissions dialog
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    if (!canAccess) return;
    try {
      const [users, roles] = await Promise.all([
        api.get("/users"),
        api.get("/users/allowed-roles"),
      ]);
      setItems(users.data);
      setAllowedRoles(roles.data.allowed_roles || []);
    } catch { setItems([]); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [canAccess]);

  const startNew = () => {
    setEditing(null);
    const defaultRole = allowedRoles.includes("manager") ? "manager" : (allowedRoles[0] || "manager");
    setForm({ ...EMPTY, role: defaultRole });
    setOpen(true);
  };
  const startEdit = (u) => {
    setEditing(u);
    setForm({ name: u.name || "", email: u.email, phone: u.phone || "", branch: u.branch || "", role: u.role, password: "", active: u.active !== false });
    setOpen(true);
  };

  const submit = async (e) => {
    e.preventDefault();
    const chk = validatePhone(form.phone, { required: false });
    if (!chk.ok) { toast.error(chk.error); return; }
    setBusy(true);
    try {
      if (editing) {
        const payload = { name: form.name, phone: form.phone, branch: form.branch, role: form.role, active: form.active };
        if (form.password) payload.password = form.password;
        await api.put(`/users/${editing.id}`, payload);
      } else {
        await api.post("/users", form);
      }
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Failed"); }
    finally { setBusy(false); }
  };

  const del = async (u) => {
    if (!window.confirm(`Delete user ${u.name || u.email}?`)) return;
    try { await api.delete(`/users/${u.id}`); toast.success("Deleted"); load(); }
    catch (e) { toast.error(formatApiError(e.response?.data?.detail) || "Delete failed"); }
  };

  const canModify = (target) => {
    if (user.role === "super_admin") return true;
    return !["super_admin", "admin"].includes(target.role) && target.email !== user.email;
  };

  if (!canAccess) return (
    <div className="rounded-xl border border-border bg-card p-10 text-center max-w-lg mx-auto">
      <ShieldAlert className="mx-auto text-destructive mb-3" size={28} />
      <div className="font-display text-2xl">Restricted</div>
      <p className="text-muted-foreground mt-2">User management is available to Super Admin and Admin roles.</p>
    </div>
  );

  return (
    <div className="space-y-6">
      <Toaster position="top-right" richColors />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><ShieldCheck size={12} /> Access Hierarchy</div>
          <h1 className="font-display text-4xl leading-tight">Users</h1>
          <p className="text-sm text-muted-foreground mt-1">
            {user.role === "super_admin"
              ? "As Super Admin you can create Admins — who then onboard Managers and other staff."
              : "As Admin you can create Managers, Team Leaders, Sales Executives, Telecallers, Reception, HR, Accountants, Legal and Document Executives. Admin & Super Admin accounts can only be managed by a Super Admin."}
          </p>
        </div>
        <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-user-btn"><Plus size={14} className="mr-1" />Add user</Button>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[820px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Email</th>
              <th className="text-left px-4 py-3">Role</th>
              <th className="text-left px-4 py-3">Branch</th>
              <th className="text-left px-4 py-3">Status</th>
              <th className="text-left px-4 py-3">Added by</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground">No users yet.</td></tr>}
            {items.map((u) => (
              <tr key={u.id} className="border-t border-border hover:bg-muted/30" data-testid={`user-row-${u.id}`}>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-full bg-brand-50 text-brand grid place-items-center text-xs font-semibold">{(u.name || u.email || "?").charAt(0).toUpperCase()}</div>
                    <div>
                      <div className="font-medium">{u.name || "—"}</div>
                      <div className="text-xs text-muted-foreground">{u.phone || ""}</div>
                    </div>
                  </div>
                </td>
                <td className="px-4 py-3 text-muted-foreground">{u.email}</td>
                <td className="px-4 py-3"><span className={`text-xs uppercase tracking-widest border px-2 py-0.5 rounded ${ROLE_BADGE[u.role] || "bg-muted text-muted-foreground border-border"}`}>{ROLE_LABEL(u.role)}</span></td>
                <td className="px-4 py-3">{u.branch || "—"}</td>
                <td className="px-4 py-3"><span className={`text-xs uppercase tracking-widest px-2 py-0.5 rounded ${u.active !== false ? "bg-emerald-100 text-emerald-800" : "bg-muted text-muted-foreground"}`}>{u.active !== false ? "active" : "disabled"}</span></td>
                <td className="px-4 py-3 text-xs text-muted-foreground">{u.created_by_name || (u.email === "admin@propertyhubs.com" ? "seed" : "—")}</td>
                <td className="px-4 py-3 text-right">
                  {user?.role === "super_admin" && u.role !== "super_admin" && (
                    <Button variant="ghost" size="sm" onClick={() => setPermUser({ id: u.id, name: u.name })} data-testid={`perm-user-${u.id}`} title="Edit permissions"><ShieldCheck size={14} className="text-brand" /></Button>
                  )}
                  <Button variant="ghost" size="sm" onClick={() => startEdit(u)} disabled={!canModify(u)} data-testid={`edit-user-${u.id}`}><Pencil size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => del(u)} disabled={!canModify(u)} data-testid={`del-user-${u.id}`}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl flex items-center gap-2"><UserIcon size={18} className="text-brand" /> {editing ? "Edit user" : "New user"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="user-form">
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Full name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="u-name" /></div>
              <div><Label>Email</Label><Input type="email" required disabled={!!editing} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} data-testid="u-email" /></div>
              <div><Label>Phone</Label><PhoneInput required={false} value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="u-phone" /></div>
              <div><Label>Branch</Label><Input value={form.branch} onChange={(e) => setForm({ ...form, branch: e.target.value })} placeholder="e.g. Vasai HQ" /></div>
              <div><Label>Role</Label>
                <Select value={form.role} onValueChange={(v) => setForm({ ...form, role: v })}>
                  <SelectTrigger data-testid="u-role"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {allowedRoles.map((r) => <SelectItem key={r} value={r}>{ROLE_LABEL(r)}</SelectItem>)}
                  </SelectContent>
                </Select>
              </div>
              <div><Label>{editing ? "New password (blank = keep)" : "Password"}</Label><Input type="password" required={!editing} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} data-testid="u-password" /></div>
            </div>
            {editing && (
              <div className="flex items-center gap-3 pt-2">
                <Switch checked={!!form.active} onCheckedChange={(v) => setForm({ ...form, active: v })} data-testid="u-active" />
                <Label className="cursor-pointer">Account active (can log in)</Label>
              </div>
            )}
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="u-submit">{busy ? "Saving…" : editing ? "Update" : "Create user"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <UserPermissionsDialog
        open={!!permUser}
        onOpenChange={(v) => { if (!v) setPermUser(null); }}
        userId={permUser?.id}
        userName={permUser?.name}
      />
    </div>
  );
}
