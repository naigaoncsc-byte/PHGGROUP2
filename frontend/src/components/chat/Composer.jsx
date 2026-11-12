import { useEffect, useRef, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Paperclip, SendHorizonal, X, User, Building2, Home } from "lucide-react";

const ICON = { lead: User, property: Building2, listing: Home };

export function Composer({ roomId, onSent }) {
  const [text, setText] = useState("");
  const [atts, setAtts] = useState([]);
  const [q, setQ] = useState("");
  const [results, setResults] = useState([]);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const timer = useRef(null);

  useEffect(() => {
    clearTimeout(timer.current);
    if (q.trim().length < 2) { setResults([]); return; }
    timer.current = setTimeout(() => api.get("/chat/share-search", { params: { q } }).then((r) => setResults(r.data.items)).catch(() => setResults([])), 250);
  }, [q]);

  const send = async (e) => {
    e?.preventDefault();
    if (!text.trim() && atts.length === 0) return;
    setBusy(true);
    try {
      await api.post(`/chat/rooms/${roomId}/messages`, { text, attachments: atts });
      setText(""); setAtts([]); onSent?.();
    } catch (err) { toast.error(formatApiError(err.response?.data?.detail)); } finally { setBusy(false); }
  };

  return (
    <form onSubmit={send} className="border-t border-border bg-card p-2 sm:p-3" data-testid="chat-composer">
      {atts.length > 0 && (
        <div className="flex flex-wrap gap-1.5 mb-2">
          {atts.map((a) => <span key={a.kind + a.id} className="inline-flex items-center gap-1 rounded-full bg-brand-50 text-brand text-xs px-2 py-1" data-testid={`chat-pending-att-${a.id}`}>{a.label}<button type="button" onClick={() => setAtts(atts.filter((x) => x !== a))} aria-label="Remove"><X size={11} /></button></span>)}
        </div>
      )}
      <div className="flex items-end gap-2">
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger asChild><Button type="button" variant="outline" size="icon" className="shrink-0" title="Share a lead or property" data-testid="chat-share-btn"><Paperclip size={16} /></Button></PopoverTrigger>
          <PopoverContent align="start" className="w-80 p-2" data-testid="chat-share-popover">
            <Input autoFocus value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search lead, property or listing…" className="h-9 text-sm" data-testid="chat-share-search" />
            <div className="mt-2 max-h-60 overflow-y-auto divide-y divide-border">
              {results.length === 0 && <div className="text-xs text-muted-foreground p-2">{q.trim().length < 2 ? "Type at least 2 characters" : "No matches"}</div>}
              {results.map((r) => { const I = ICON[r.kind]; return (
                <button type="button" key={r.kind + r.id} onClick={() => { if (!atts.find((x) => x.id === r.id)) setAtts([...atts, r]); setOpen(false); setQ(""); }} className="w-full flex items-center gap-2 text-left px-2 py-1.5 text-sm hover:bg-muted rounded" data-testid={`chat-share-opt-${r.id}`}>
                  <span className="grid place-items-center h-7 w-7 rounded bg-brand-50 text-brand shrink-0"><I size={13} /></span>
                  <span className="min-w-0"><span className="block truncate font-medium">{r.label}</span><span className="block text-[10px] text-muted-foreground truncate">{r.kind.toUpperCase()}{r.sub ? ` · ${r.sub}` : ""}</span></span>
                </button>); })}
            </div>
          </PopoverContent>
        </Popover>
        <textarea rows={1} value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) send(e); }} placeholder="Write a message…" className="flex-1 resize-none rounded-md border border-input bg-background px-3 py-2 text-sm min-h-[40px] max-h-32 focus:outline-none focus:ring-2 focus:ring-ring" data-testid="chat-input" />
        <Button type="submit" disabled={busy || (!text.trim() && atts.length === 0)} className="bg-brand text-white hover:bg-brand-600 shrink-0" size="icon" data-testid="chat-send"><SendHorizonal size={16} /></Button>
      </div>
    </form>
  );
}
