import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MapPin, CheckCircle2, Trash2, CalendarClock, ExternalLink, Home } from "lucide-react";
import { toast } from "sonner";
import { ExportImportBar } from "@/components/ExportImportBar";

const SCOPES = ["scheduled", "completed", "cancelled", "all"];

export default function AdminSiteVisits() {
  const [scope, setScope] = useState("scheduled");
  const [items, setItems] = useState([]);
  const [leadsById, setLeadsById] = useState({});

  const load = async () => {
    const { data } = await api.get("/site-visits", { params: { status: scope } });
    setItems(data);
    const uniqueIds = [...new Set(data.map((v) => v.lead_id).filter(Boolean))];
    const missing = uniqueIds.filter((id) => !leadsById[id]);
    if (missing.length) {
      const results = await Promise.allSettled(missing.map((id) => api.get(`/leads/${id}/detail`)));
      const map = { ...leadsById };
      results.forEach((r, i) => { if (r.status === "fulfilled") map[missing[i]] = r.value.data; });
      setLeadsById(map);
    }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [scope]);

  const doComplete = async (v) => { await api.patch(`/site-visits/${v.id}/complete`); toast.success("Marked completed"); load(); };
  const doDelete = async (v) => { if (!(await confirmDelete("Site Visits", "Delete visit?"))) return; await api.delete(`/site-visits/${v.id}`); load(); };

  return (
    <div className="space-y-6">
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-2"><Home size={12} />CRM</div>
        <h1 className="font-display text-4xl leading-tight">Site Visits</h1>
        <p className="text-sm text-muted-foreground mt-1">Every visit auto-generates a Google Maps link so agents never get lost.</p>
      </div>
      <ExportImportBar module="site_visits" label="Site Visits" />
      <Tabs value={scope} onValueChange={setScope}>
        <TabsList data-testid="sv-scope-tabs">
          {SCOPES.map((s) => <TabsTrigger key={s} value={s} data-testid={`sv-scope-${s}`}>{s[0].toUpperCase() + s.slice(1)}</TabsTrigger>)}
        </TabsList>
      </Tabs>

      {items.length === 0 ? (
        <div className="rounded-xl border border-border bg-card p-16 text-center text-muted-foreground">No site visits.</div>
      ) : (
        <div className="grid md:grid-cols-2 gap-3">
          {items.map((v) => {
            const lead = leadsById[v.lead_id];
            const status = v.status || "scheduled";
            return (
              <div key={v.id} className={`rounded-xl border border-border bg-card p-4 ${status === "completed" ? "opacity-80" : ""}`} data-testid={`sv-card-${v.id}`}>
                <div className="flex justify-between items-start gap-2">
                  <div className="min-w-0">
                    <div className="font-medium truncate">{v.property_address}</div>
                    <div className="text-[11px] text-muted-foreground mt-1 flex items-center gap-2">
                      <CalendarClock size={10} />{v.visit_date} {v.visit_time || ""}
                    </div>
                    {lead && (
                      <Link to={`/admin/leads/${v.lead_id}`} className="text-xs text-brand hover:underline mt-2 inline-flex items-center gap-0.5">
                        {lead.lead_code || lead.name} <ExternalLink size={10} />
                      </Link>
                    )}
                    {v.notes && <p className="text-xs mt-2 line-clamp-2 text-muted-foreground">{v.notes}</p>}
                  </div>
                  <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border shrink-0 ${
                    status === "completed" ? "bg-emerald-100 text-emerald-800 border-emerald-200" :
                    status === "cancelled" ? "bg-red-100 text-red-700 border-red-200" :
                    "bg-brand-50 text-brand border-brand/30"
                  }`}>{status}</span>
                </div>
                <div className="flex items-center justify-between mt-3">
                  {v.google_maps_url ? (
                    <a href={v.google_maps_url} target="_blank" rel="noreferrer" className="text-xs text-brand hover:underline inline-flex items-center gap-1" data-testid={`sv-maps-${v.id}`}>
                      <MapPin size={11} />Open in Maps
                    </a>
                  ) : <span />}
                  <div className="flex gap-0.5">
                    {status !== "completed" && <Button variant="ghost" size="sm" onClick={() => doComplete(v)} data-testid={`sv-complete-${v.id}`}><CheckCircle2 size={14} className="text-emerald-600" /></Button>}
                    <Button data-perm="delete" variant="ghost" size="sm" onClick={() => doDelete(v)}><Trash2 size={13} className="text-destructive" /></Button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
