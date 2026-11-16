import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { confirmDelete } from "@/lib/confirmDelete";
import { Button } from "@/components/ui/button";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Trash2, ExternalLink, Home } from "lucide-react";
import { toast } from "sonner";
import { SiteVisitCard } from "@/components/sitevisits/SiteVisitCard";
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
              <SiteVisitCard key={v.id} v={v} leadStage={lead?.stage} onChanged={load}>
                {lead && <Link to={`/admin/leads/${v.lead_id}`} className="text-xs text-brand hover:underline inline-flex items-center gap-0.5 ml-2">{lead.lead_code || lead.name} <ExternalLink size={10} /></Link>}
                <Button data-perm="delete" variant="ghost" size="sm" onClick={() => doDelete(v)}><Trash2 size={13} className="text-destructive" /></Button>
              </SiteVisitCard>
            );
          })}
        </div>
      )}
    </div>
  );
}
