import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { initials } from "./chatMeta";

export function NewChatDialog({ open, onOpenChange, mode, onCreated }) {
  const [contacts, setContacts] = useState([]);
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState([]);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setPicked([]); setName(""); setQ("");
    api.get("/chat/contacts").then((r) => setContacts(r.data)).catch(() => setContacts([]));
  }, [open]);

  const toggle = (id) => {
    if (mode === "direct") return setPicked([id]);
    setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  };

  const create = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/chat/rooms", { type: mode, member_ids: picked, name });
      onCreated?.(data); onOpenChange(false);
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); }
  };

  const list = contacts.filter((c) => !q || c.name.toLowerCase().includes(q.toLowerCase()) || c.role.includes(q.toLowerCase()));
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md" data-testid="new-chat-dialog">
        <DialogHeader>
          <DialogTitle className="font-display text-2xl">{mode === "direct" ? "New direct message" : "New group"}</DialogTitle>
          <DialogDescription>{mode === "direct" ? "Pick a colleague to chat with privately." : "Name the group and pick its members."}</DialogDescription>
        </DialogHeader>
        {mode === "group" && <div><Label>Group name</Label><Input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Sales Team Vasai" data-testid="new-chat-name" /></div>}
        <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search staff…" data-testid="new-chat-search" />
        <div className="max-h-64 overflow-y-auto divide-y divide-border rounded-md border border-border">
          {list.map((c) => (
            <button type="button" key={c.id} onClick={() => toggle(c.id)} className={`w-full flex items-center gap-2 px-3 py-2 text-left text-sm hover:bg-muted ${picked.includes(c.id) ? "bg-brand-50" : ""}`} data-testid={`new-chat-contact-${c.id}`}>
              <span className="h-8 w-8 rounded-full bg-brand text-white grid place-items-center text-[11px] font-semibold shrink-0">{initials(c.name)}</span>
              <span className="min-w-0 flex-1"><span className="block font-medium truncate">{c.name}</span><span className="block text-[10px] uppercase tracking-widest text-muted-foreground">{c.designation || c.role.replace(/_/g, " ")}</span></span>
              {picked.includes(c.id) && <span className="text-[10px] uppercase tracking-widest text-brand">Selected</span>}
            </button>
          ))}
          {list.length === 0 && <div className="p-4 text-sm text-muted-foreground text-center">No staff found.</div>}
        </div>
        <Button onClick={create} disabled={busy || picked.length === 0 || (mode === "group" && !name.trim())} className="bg-brand text-white hover:bg-brand-600" data-testid="new-chat-create">{mode === "direct" ? "Start chat" : `Create group (${picked.length})`}</Button>
      </DialogContent>
    </Dialog>
  );
}
