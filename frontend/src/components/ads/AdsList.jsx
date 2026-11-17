import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Plus, Megaphone, Image as ImageIcon } from "lucide-react";
import { StatusPill, fmtIst, money } from "./adsShared";

export function AdsList({ perms, onOpen, statuses }) {
  const [data, setData] = useState(null);
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState(false);
  const load = () => api.get("/ads/drafts", { params: filter ? { status: filter } : {} }).then((r) => setData(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  useEffect(() => { load(); }, [filter]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="space-y-3" data-testid="ads-list">
      <div className="flex flex-wrap items-center gap-2">
        <select value={filter} onChange={(e) => setFilter(e.target.value)} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="ads-filter-status"><option value="">All statuses</option>{statuses.map((s) => <option key={s} value={s}>{s.replace(/_/g, " ")} ({data?.counts?.[s] ?? 0})</option>)}</select>
        <div className="flex-1" />
        {perms.draft && <Button size="sm" onClick={() => setOpen(true)} data-testid="ads-new-btn"><Plus size={14} className="mr-1" />New advertisement</Button>}
      </div>
      {data && data.items.length === 0 && <div className="rounded-xl border border-dashed border-border p-10 text-center text-sm text-muted-foreground" data-testid="ads-empty">No advertisements yet. Select a CRM property and let the AI write the copy in English, Hindi and Marathi.</div>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {data?.items.map((a) => (
          <button type="button" key={a.id} onClick={() => onOpen(a.id)} className="text-left rounded-xl border border-border bg-card p-4 hover:border-brand/50 transition-colors" data-testid={`ads-card-${a.id}`}>
            <div className="flex items-start justify-between gap-2"><div className="font-medium leading-tight line-clamp-2">{a.name}</div><StatusPill status={a.status} /></div>
            <div className="text-xs text-muted-foreground mt-1 inline-flex items-center gap-1">{a.kind === "paid_campaign" ? <Megaphone size={12} /> : <ImageIcon size={12} />}{a.kind === "paid_campaign" ? `Paid · ${a.budget?.type} ${money(a.budget?.amount, a.budget?.currency)}` : "Organic post"} · v{a.version}{a.approval_valid ? " · approved" : ""}</div>
            <div className="text-xs text-muted-foreground mt-1">{a.property_snapshot?.title} · {a.property_snapshot?.location || a.property_snapshot?.city}</div>
            {a.compliance_warnings?.length > 0 && <div className="text-[11px] text-amber-700 mt-1">{a.compliance_warnings.length} item(s) to fix</div>}
            <div className="text-[11px] text-muted-foreground mt-2">Updated {fmtIst(a.updated_at)} · {a.created_by_name}</div>
          </button>
        ))}
      </div>
      <NewAdDialog open={open} onClose={() => setOpen(false)} onCreated={(a) => { setOpen(false); onOpen(a.id); }} />
    </div>
  );
}

function NewAdDialog({ open, onClose, onCreated }) {
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const [kind, setKind] = useState("paid_campaign");
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (!open) return; const t = setTimeout(() => api.get("/ads/properties", { params: { q, limit: 20 } }).then((r) => setItems(r.data.items)).catch(() => setItems([])), 250); return () => clearTimeout(t); }, [q, open]);
  const create = async (p) => { setBusy(true); try { const { data } = await api.post("/ads/drafts", { property_source: p.source, property_id: p.id, kind }); toast.success("Draft created from verified CRM property"); onCreated(data); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); } };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-2xl" data-testid="ads-new-dialog">
        <DialogHeader><DialogTitle className="font-display text-2xl">New advertisement</DialogTitle><DialogDescription>Pick an existing CRM property — only its verified price, availability, photos and details are used by the AI.</DialogDescription></DialogHeader>
        <div className="flex gap-2">
          <Input placeholder="Search listings / properties…" value={q} onChange={(e) => setQ(e.target.value)} data-testid="ads-prop-search" />
          <select value={kind} onChange={(e) => setKind(e.target.value)} className="h-9 rounded-md border border-border bg-background px-2 text-sm" data-testid="ads-new-kind"><option value="paid_campaign">Paid campaign</option><option value="organic_post">Organic post</option></select>
        </div>
        <div className="max-h-[50vh] overflow-y-auto divide-y divide-border">
          {items.map((p) => <button type="button" key={`${p.source}-${p.id}`} disabled={busy} onClick={() => create(p)} className="w-full text-left py-2 px-1 hover:bg-muted/50 flex items-center gap-3" data-testid={`ads-prop-${p.id}`}>
            {p.photos?.[0] ? <img src={p.photos[0]} alt="" className="h-12 w-16 object-cover rounded" /> : <div className="h-12 w-16 rounded bg-muted" />}
            <div className="min-w-0 flex-1"><div className="font-medium truncate">{p.title}</div><div className="text-xs text-muted-foreground truncate">{p.configuration} · {p.location || p.city} · {money(p.price, "INR")} · {p.availability} · {p.source} {p.code}</div></div></button>)}
          {items.length === 0 && <div className="py-6 text-center text-sm text-muted-foreground">No matching properties</div>}
        </div>
      </DialogContent>
    </Dialog>
  );
}
