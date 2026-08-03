import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CheckCircle2, Trash2, Flag, Phone, CalendarClock, ExternalLink } from "lucide-react";
import { toast, Toaster } from "sonner";

const PRIORITY_STYLE = {
  High: "bg-red-100 text-red-700 border-red-200",
  Medium: "bg-amber-100 text-amber-800 border-amber-200",
  Low: "bg-sky-100 text-sky-700 border-sky-200",
};
const SCOPES = ["overdue", "today", "tomorrow", "upcoming", "all"];

export default function AdminFollowUps() {
  const [scope, setScope] = useState("today");
  const [items, setItems] = useState([]);
  const [leadsById, setLeadsById] = useState({});

  const load = async () => {
    const { data } = await api.get("/follow-ups", { params: { scope } });
    setItems(data);
    // Fetch lead names for the items (in parallel)
    const uniqueIds = [...new Set(data.map((f) => f.lead_id).filter(Boolean))];
    const missing = uniqueIds.filter((id) => !leadsById[id]);
    if (missing.length) {
      const results = await Promise.allSettled(missing.map((id) => api.get(`/leads/${id}/detail`)));
      const map = { ...leadsById };
      results.forEach((r, i) => { if (r.status === "fulfilled") map[missing[i]] = r.value.data; });
      setLeadsById(map);
    }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [scope]);

  const doComplete = async (f) => { await api.patch(`/follow-ups/${f.id}/complete`); toast.success("Done"); load(); };
  const doDelete = async (f) => { if (!window.confirm("Delete?")) return; await api.delete(`/follow-ups/${f.id}`); load(); };

  return (
    <div className="space-y-6">
      <Toaster richColors position="top-right" />
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><CalendarClock size={12} />CRM</div>
        <h1 className="font-display text-4xl leading-tight">Follow-ups</h1>
        <p className="text-sm text-muted-foreground mt-1">Never miss a callback — priority tasks, tied to every lead.</p>
      </div>
      <Tabs value={scope} onValueChange={setScope}>
        <TabsList data-testid="fu-scope-tabs">
          {SCOPES.map((s) => <TabsTrigger key={s} value={s} data-testid={`fu-scope-${s}`}>{s[0].toUpperCase() + s.slice(1)}</TabsTrigger>)}
        </TabsList>
      </Tabs>

      {items.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-16 text-center text-muted-foreground">Nothing here. Enjoy a coffee ☕</div>
      ) : (
        <div className="space-y-2">
          {items.map((f) => {
            const lead = leadsById[f.lead_id];
            return (
              <div key={f.id} className={`rounded-lg border border-border bg-card p-3 flex flex-wrap items-center gap-3 ${f.status === "done" ? "opacity-60" : ""}`} data-testid={`fu-item-${f.id}`}>
                <span className={`text-[10px] uppercase tracking-widest border px-1.5 py-0.5 rounded flex items-center gap-1 ${PRIORITY_STYLE[f.priority] || ""}`}><Flag size={9} />{f.priority}</span>
                <div className="flex-1 min-w-0">
                  <div className={`font-medium ${f.status === "done" ? "line-through" : ""}`}>{f.title}</div>
                  <div className="text-[11px] text-muted-foreground flex flex-wrap items-center gap-2 mt-0.5">
                    <span>{f.type}</span>·<span>{f.due_date} {f.due_time || ""}</span>
                    {lead && (
                      <><span>·</span>
                      <Link to={`/admin/leads/${f.lead_id}`} className="text-brand hover:underline inline-flex items-center gap-0.5">
                        {lead.lead_code || lead.name} <ExternalLink size={9} />
                      </Link></>
                    )}
                    {lead?.phone && <a href={`tel:${lead.phone}`} className="hover:text-brand inline-flex items-center gap-0.5"><Phone size={10} />{lead.phone}</a>}
                  </div>
                </div>
                {f.status !== "done" && <Button variant="ghost" size="sm" onClick={() => doComplete(f)} data-testid={`fu-complete-${f.id}`}><CheckCircle2 size={14} className="text-emerald-600" /></Button>}
                <Button variant="ghost" size="sm" onClick={() => doDelete(f)}><Trash2 size={13} className="text-destructive" /></Button>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
