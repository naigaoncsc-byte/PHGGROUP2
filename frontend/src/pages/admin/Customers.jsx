import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2, Upload, PhoneCall } from "lucide-react";
import { toast } from "sonner";
import CustomerImportDialog from "@/components/CustomerImportDialog";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";
import CallHistoryDialog from "@/components/CallHistoryDialog";
import { ExportImportBar } from "@/components/ExportImportBar";

const EMPTY = { name: "", email: "", phone: "", customer_type: "buyer", address: "", city: "", notes: "" };
const TYPES = ["buyer", "seller", "tenant", "investor", "owner"];

export default function AdminCustomers() {
  const [items, setItems] = useState([]);
  const [type, setType] = useState("all");
  const [open, setOpen] = useState(false);
  const [importOpen, setImportOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [callHistoryCustomer, setCallHistoryCustomer] = useState(null);

  const load = async () => {
    const params = {};
    if (type !== "all") params.customer_type = type;
    const { data } = await api.get("/customers", { params });
    setItems(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [type]);

  const submit = async (e) => {
    e.preventDefault();
    const chk = validatePhone(form.phone, { required: true });
    if (!chk.ok) { toast.error(chk.error); return; }
    setBusy(true);
    try {
      if (editing) await api.put(`/customers/${editing.id}`, form);
      else await api.post("/customers", form);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };
  const del = async (c) => {
    if (!(await confirmDelete("Customers", `Delete customer ${c.name}?`))) return;
    try { await api.delete(`/customers/${c.id}`); toast.success("Deleted"); load(); } catch { toast.error("Failed"); }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div><div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">CRM</div><h1 className="font-display text-4xl leading-tight">Customers</h1></div>
        <div className="flex gap-2 flex-wrap">
          <Select value={type} onValueChange={setType}>
            <SelectTrigger className="w-40 sm:w-48" data-testid="cust-type-filter"><SelectValue /></SelectTrigger>
            <SelectContent><SelectItem value="all">All types</SelectItem>{TYPES.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
          </Select>
          <Button variant="outline" onClick={() => setImportOpen(true)} data-testid="import-customers-btn"><Upload size={14} className="mr-1" />Import</Button>
          <Button onClick={() => { setEditing(null); setForm(EMPTY); setOpen(true); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-customer-btn"><Plus size={14} className="mr-1" />Add customer</Button>
        </div>
      </div>
      <ExportImportBar module="customers" label="Customers" />

      <div className="rounded-xl border border-border bg-card overflow-x-auto">
        <table className="w-full text-sm min-w-[720px]">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Phone</th>
              <th className="text-left px-4 py-3">Type</th>
              <th className="text-left px-4 py-3">City</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={5} className="text-center py-16 text-muted-foreground">No customers yet.</td></tr>}
            {items.map((c) => (
              <tr key={c.id} className="border-t border-border hover:bg-muted/30">
                <td className="px-4 py-3 font-medium">{c.name}</td>
                <td className="px-4 py-3 text-muted-foreground">{c.phone}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{c.customer_type}</span></td>
                <td className="px-4 py-3">{c.city}</td>
                <td className="px-4 py-3 text-right">
                  <Button variant="ghost" size="sm" onClick={() => setCallHistoryCustomer(c)} data-testid={`cust-calls-${c.id}`} title="Call history"><PhoneCall size={14} className="text-brand" /></Button>
                  <Button variant="ghost" size="sm" onClick={() => { setEditing(c); setForm({ ...EMPTY, ...c }); setOpen(true); }}><Pencil size={14} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(c)}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit customer" : "New customer"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="customer-form">
            <div><Label>Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="c-name" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Phone</Label><PhoneInput required value={form.phone} onChange={(v) => setForm({ ...form, phone: v })} data-testid="c-phone" /></div>
              <div><Label>Email</Label><Input type="email" value={form.email || ""} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Type</Label>
                <Select value={form.customer_type} onValueChange={(v) => setForm({ ...form, customer_type: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{TYPES.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>City</Label><Input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} /></div>
            </div>
            <div><Label>Address</Label><Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></div>
            <div><Label>Notes</Label><Textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="c-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      <CustomerImportDialog open={importOpen} onOpenChange={setImportOpen} onImported={() => load()} />

      <CallHistoryDialog
        open={!!callHistoryCustomer}
        onOpenChange={(v) => { if (!v) setCallHistoryCustomer(null); }}
        entityType="customer"
        entityId={callHistoryCustomer?.id}
        entityName={callHistoryCustomer?.name}
      />
    </div>
  );
}
