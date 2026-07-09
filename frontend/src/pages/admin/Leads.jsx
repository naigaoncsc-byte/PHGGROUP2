import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import WhatsAppTemplateSender from "@/components/WhatsAppTemplateSender";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Plus, Pencil, Trash2 } from "lucide-react";
import { toast, Toaster } from "sonner";

const EMPTY = { name: "", email: "", phone: "", source: "manual", interest: "", stage: "new", notes: "", follow_up_date: "" };
const STAGES = ["new", "contacted", "qualified", "site_visit", "negotiation", "converted", "lost"];
const SOURCES = ["website", "manual", "facebook", "whatsapp"];

export default function AdminLeads() {
  const [items, setItems] = useState([]);
  const [stage, setStage] = useState("all");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const params = {};
    if (stage !== "all") params.stage = stage;
    const { data } = await api.get("/leads", { params });
    setItems(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [stage]);

  const submit = async (e) => {
    e.preventDefault(); setBusy(true);
    try {
      if (editing) await api.put(`/leads/${editing.id}`, form);
      else await api.post("/leads", form);
      toast.success("Saved"); setOpen(false); load();
    } catch (e) { toast.error(e.response?.data?.detail || "Failed"); }
    finally { setBusy(false); }
  };

  const startNew = () => { setEditing(null); setForm(EMPTY); setOpen(true); };
  const startEdit = (l) => { setEditing(l); setForm({ ...EMPTY, ...l }); setOpen(true); };
  const del = async (l) => {
    if (!window.confirm(`Delete lead ${l.name}?`)) return;
    try { await api.delete(`/leads/${l.id}`); toast.success("Deleted"); load(); } catch { toast.error("Failed"); }
  };

  const stageColor = (s) => {
    const map = { new: "bg-brand-50 text-brand", contacted: "bg-blue-100 text-blue-800", qualified: "bg-emerald-100 text-emerald-800", site_visit: "bg-amber-100 text-amber-800", negotiation: "bg-purple-100 text-purple-800", converted: "bg-gold/20 text-gold-dark", lost: "bg-red-100 text-red-700" };
    return map[s] || "bg-muted text-muted-foreground";
  };

  return (
    <div className="space-y-6">
      <Toaster position="top-right" richColors />
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">CRM</div>
          <h1 className="font-display text-4xl leading-tight">Lead Pipeline</h1>
        </div>
        <div className="flex gap-2">
          <Select value={stage} onValueChange={setStage}>
            <SelectTrigger className="w-48" data-testid="lead-stage-filter"><SelectValue placeholder="All stages" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All stages</SelectItem>
              {STAGES.map(s => <SelectItem key={s} value={s}>{s.replace("_", " ")}</SelectItem>)}
            </SelectContent>
          </Select>
          <Button onClick={startNew} className="bg-brand text-white hover:bg-brand-600" data-testid="add-lead-btn"><Plus size={14} className="mr-1" />Add lead</Button>
        </div>
      </div>

      <div className="rounded-xl border border-border bg-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-muted/50 text-xs uppercase tracking-widest text-muted-foreground">
            <tr>
              <th className="text-left px-4 py-3">Name</th>
              <th className="text-left px-4 py-3">Phone</th>
              <th className="text-left px-4 py-3">Source</th>
              <th className="text-left px-4 py-3">Interest</th>
              <th className="text-left px-4 py-3">Stage</th>
              <th className="text-left px-4 py-3">Follow-up</th>
              <th className="text-right px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {items.length === 0 && <tr><td colSpan={7} className="text-center py-16 text-muted-foreground">No leads yet.</td></tr>}
            {items.map((l) => {
              const isTomorrow = l.follow_up_date && (() => {
                const t = new Date(); t.setDate(t.getDate() + 1);
                return l.follow_up_date === t.toISOString().slice(0, 10);
              })();
              const isToday = l.follow_up_date === new Date().toISOString().slice(0, 10);
              const isOverdue = l.follow_up_date && l.follow_up_date < new Date().toISOString().slice(0, 10) && !["converted","lost"].includes(l.stage);
              return (
              <tr key={l.id} className="border-t border-border hover:bg-muted/30" data-testid={`lead-row-${l.id}`}>
                <td className="px-4 py-3 font-medium">{l.name}</td>
                <td className="px-4 py-3 text-muted-foreground">{l.phone}</td>
                <td className="px-4 py-3"><span className="text-xs uppercase tracking-widest bg-brand-50 text-brand px-2 py-0.5 rounded">{l.source}</span></td>
                <td className="px-4 py-3 max-w-xs truncate">{l.interest}</td>
                <td className="px-4 py-3"><span className={`text-xs uppercase tracking-widest px-2 py-0.5 rounded ${stageColor(l.stage)}`}>{l.stage}</span></td>
                <td className="px-4 py-3 text-xs">
                  {l.follow_up_date ? (
                    <span className={`px-2 py-0.5 rounded font-medium ${
                      isOverdue ? "bg-red-100 text-red-700" :
                      isToday ? "bg-gold/25 text-gold-dark" :
                      isTomorrow ? "bg-amber-100 text-amber-800" :
                      "bg-muted text-muted-foreground"
                    }`}>
                      {isOverdue ? "OVERDUE · " : isToday ? "TODAY · " : isTomorrow ? "TOMORROW · " : ""}
                      {l.follow_up_date}
                    </span>
                  ) : <span className="text-muted-foreground">—</span>}
                </td>
                <td className="px-4 py-3 text-right">
                  <WhatsAppTemplateSender lead={l} testId={`lead-wa-${l.id}`} label="" size="sm" />
                  <Button variant="ghost" size="sm" onClick={() => startEdit(l)}><Pencil size={14} /></Button>
                  <Button variant="ghost" size="sm" onClick={() => del(l)}><Trash2 size={14} className="text-destructive" /></Button>
                </td>
              </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent>
          <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit lead" : "New lead"}</DialogTitle></DialogHeader>
          <form onSubmit={submit} className="space-y-3" data-testid="lead-form">
            <div><Label>Name</Label><Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} data-testid="l-name" /></div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Phone</Label><Input required value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} data-testid="l-phone" /></div>
              <div><Label>Email</Label><Input type="email" value={form.email || ""} onChange={(e) => setForm({ ...form, email: e.target.value })} /></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div><Label>Source</Label>
                <Select value={form.source} onValueChange={(v) => setForm({ ...form, source: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{SOURCES.map(s => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Stage</Label>
                <Select value={form.stage} onValueChange={(v) => setForm({ ...form, stage: v })}><SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{STAGES.map(s => <SelectItem key={s} value={s}>{s.replace("_", " ")}</SelectItem>)}</SelectContent>
                </Select>
              </div>
            </div>
            <div><Label>Interest / Property</Label><Input value={form.interest} onChange={(e) => setForm({ ...form, interest: e.target.value })} /></div>
            <div>
              <Label>Follow-up date <span className="text-muted-foreground text-xs">(a reminder is highlighted 1 day before)</span></Label>
              <Input type="date" value={form.follow_up_date || ""} onChange={(e) => setForm({ ...form, follow_up_date: e.target.value })} data-testid="l-followup" />
            </div>
            <div><Label>Notes</Label><Textarea rows={3} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
            <DialogFooter><Button type="submit" disabled={busy} className="bg-brand text-white hover:bg-brand-600" data-testid="l-submit">{busy ? "Saving…" : editing ? "Update" : "Create"}</Button></DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
