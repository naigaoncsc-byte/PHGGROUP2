import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Plus, Trash2, Pencil, Video, MapPin, CalendarClock, Users as UsersIcon } from "lucide-react";
import { toast } from "sonner";
import DatePicker from "@/components/DatePicker";
import { ExportImportBar } from "@/components/ExportImportBar";

const EMPTY = { title: "", meeting_date: "", meeting_time: "", duration_min: 30, location: "", online_link: "", agenda: "", notes: "", status: "scheduled" };
const STATUS_META = {
  scheduled: { label: "Scheduled", cls: "bg-brand-50 text-brand border-brand/30" },
  completed: { label: "Completed", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  cancelled: { label: "Cancelled", cls: "bg-red-100 text-red-700 border-red-200" },
};

export default function AdminMeetings() {
  const [items, setItems] = useState([]);
  const [statusFilter, setStatusFilter] = useState("all");
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    const params = statusFilter !== "all" ? { status: statusFilter } : {};
    const { data } = await api.get("/meetings", { params });
    setItems(data);
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [statusFilter]);

  const submit = async (e) => {
    e.preventDefault();
    if (!form.title.trim() || !form.meeting_date) { toast.error("Title and date required"); return; }
    setBusy(true);
    try {
      if (editing) await api.put(`/meetings/${editing.id}`, form);
      else await api.post("/meetings", form);
      toast.success(editing ? "Meeting updated" : "Meeting scheduled");
      setOpen(false); setForm(EMPTY); setEditing(null);
      load();
    } catch (err) { toast.error(err.response?.data?.detail || "Save failed"); }
    finally { setBusy(false); }
  };

  const del = async (m) => {
    if (!(await confirmDelete("Meetings", `Delete meeting "${m.title}"?`))) return;
    await api.delete(`/meetings/${m.id}`);
    toast.success("Deleted");
    load();
  };

  const startEdit = (m) => { setEditing(m); setForm({ ...EMPTY, ...m }); setOpen(true); };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalendarClock size={12} />Schedule</div>
          <h1 className="font-display text-4xl leading-tight">Meetings</h1>
          <p className="text-sm text-muted-foreground mt-1">Team meetings, site visits, client reviews — all in one place.</p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <Select value={statusFilter} onValueChange={setStatusFilter}>
            <SelectTrigger className="w-40" data-testid="mtg-filter"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All</SelectItem>
              <SelectItem value="scheduled">Scheduled</SelectItem>
              <SelectItem value="completed">Completed</SelectItem>
              <SelectItem value="cancelled">Cancelled</SelectItem>
            </SelectContent>
          </Select>
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger asChild>
              <Button onClick={() => { setEditing(null); setForm(EMPTY); }} className="bg-brand text-white hover:bg-brand-600" data-testid="add-meeting-btn"><Plus size={14} className="mr-1" />New meeting</Button>
            </DialogTrigger>
            <DialogContent>
              <DialogHeader><DialogTitle className="font-display text-2xl">{editing ? "Edit meeting" : "New meeting"}</DialogTitle></DialogHeader>
              <form onSubmit={submit} className="space-y-3">
                <div><Label>Title</Label><Input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} data-testid="m-title" /></div>
                <div className="grid grid-cols-2 gap-3">
                  <div><Label>Date</Label><DatePicker value={form.meeting_date} onChange={(v) => setForm({ ...form, meeting_date: v })} testid="m-date" /></div>
                  <div><Label>Time (HH:MM)</Label><Input type="time" value={form.meeting_time} onChange={(e) => setForm({ ...form, meeting_time: e.target.value })} data-testid="m-time" /></div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div><Label>Duration (min)</Label><Input type="number" value={form.duration_min} onChange={(e) => setForm({ ...form, duration_min: parseInt(e.target.value || 0) })} /></div>
                  <div><Label>Status</Label>
                    <Select value={form.status} onValueChange={(v) => setForm({ ...form, status: v })}>
                      <SelectTrigger data-testid="m-status"><SelectValue /></SelectTrigger>
                      <SelectContent>
                        {Object.entries(STATUS_META).map(([k, v]) => <SelectItem key={k} value={k}>{v.label}</SelectItem>)}
                      </SelectContent>
                    </Select>
                  </div>
                </div>
                <div><Label>Location</Label><Input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="Vasai HQ / Client Site / ..." /></div>
                <div><Label>Online link</Label><Input value={form.online_link} onChange={(e) => setForm({ ...form, online_link: e.target.value })} placeholder="https://meet.google.com/..." /></div>
                <div><Label>Agenda</Label><Textarea rows={2} value={form.agenda} onChange={(e) => setForm({ ...form, agenda: e.target.value })} /></div>
                <div><Label>Notes</Label><Textarea rows={2} value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} /></div>
                <DialogFooter><Button type="submit" disabled={busy} data-testid="m-submit" className="bg-brand text-white hover:bg-brand-600">{busy ? "Saving…" : "Save meeting"}</Button></DialogFooter>
              </form>
            </DialogContent>
          </Dialog>
        </div>
      </div>
      <ExportImportBar module="meetings" label="Meetings" />

      {items.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-16 text-center text-muted-foreground">No meetings scheduled. Click <strong>New meeting</strong> above.</div>
      ) : (
        <div className="grid md:grid-cols-2 gap-3">
          {items.map((m) => {
            const st = STATUS_META[m.status] || STATUS_META.scheduled;
            return (
              <div key={m.id} className="rounded-xl border border-border bg-card p-4 hover:border-brand transition" data-testid={`meeting-${m.id}`}>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex-1 min-w-0">
                    <div className="font-medium truncate">{m.title}</div>
                    <div className="text-xs text-muted-foreground mt-1 flex items-center gap-1"><CalendarClock size={11} />{m.meeting_date} {m.meeting_time && `· ${m.meeting_time}`} · {m.duration_min}m</div>
                    {m.location && <div className="text-xs text-muted-foreground mt-0.5 flex items-center gap-1"><MapPin size={11} />{m.location}</div>}
                    {m.online_link && <a href={m.online_link} target="_blank" rel="noreferrer" className="text-xs text-brand hover:underline mt-0.5 flex items-center gap-1"><Video size={11} />Join online</a>}
                    {m.agenda && <p className="text-xs mt-2 line-clamp-2">{m.agenda}</p>}
                  </div>
                  <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border shrink-0 ${st.cls}`}>{st.label}</span>
                </div>
                <div className="flex justify-end gap-1 mt-2">
                  <Button variant="ghost" size="sm" onClick={() => startEdit(m)} data-testid={`edit-meeting-${m.id}`}><Pencil size={13} /></Button>
                  <Button data-perm="delete" variant="ghost" size="sm" onClick={() => del(m)} data-testid={`del-meeting-${m.id}`}><Trash2 size={13} className="text-destructive" /></Button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
