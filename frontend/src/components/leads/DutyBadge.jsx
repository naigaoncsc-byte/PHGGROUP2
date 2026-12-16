import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Radio } from "lucide-react";

export function DutyBadge() {
  const [d, setD] = useState(null);
  useEffect(() => {
    const load = () => api.get("/lead-alerts/duty-status").then((r) => setD(r.data)).catch(() => {});
    load();
    const t = setInterval(load, 60000);
    return () => clearInterval(t);
  }, []);
  if (!d || !d.in_pool_role) return null;
  return (
    <span title={d.reason} data-testid={`duty-badge-${d.on_duty ? "on" : "off"}`}
      className={`hidden sm:inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] uppercase tracking-widest ${d.on_duty ? "border-emerald-300 bg-emerald-50 text-emerald-800" : "border-border bg-muted text-muted-foreground"}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${d.on_duty ? "bg-emerald-500 animate-pulse" : "bg-slate-400"}`} />
      <Radio size={11} />{d.on_duty ? "On duty" : "Off duty"}
    </span>
  );
}
