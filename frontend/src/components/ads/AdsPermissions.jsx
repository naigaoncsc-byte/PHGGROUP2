import { useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Save, Megaphone } from "lucide-react";

const roleLabel = (r) => r.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** Role × 7-action matrix for the Instagram & Facebook Advertising Agent (inside Role & Permission Management). */
export function AdsPermissions() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/ads/permissions").then((r) => setData(r.data)).catch((e) => toast.error(formatApiError(e.response?.data?.detail)));
  useEffect(() => { load(); }, []);
  if (!data) return null;
  const locked = (role) => role === "super_admin" || (!isSuper && role === "admin");
  const toggle = (role, key) => setData((d) => ({ ...d, matrix: { ...d.matrix, [role]: { ...d.matrix[role], [key]: !d.matrix[role][key] } } }));
  const save = async () => { setBusy(true); try { await api.put("/ads/permissions", { matrix: data.matrix }); toast.success("Advertising permissions updated"); load(); } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); } finally { setBusy(false); } };
  return (
    <section className="rounded-xl border border-border bg-card" data-testid="ads-permissions">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-border">
        <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><Megaphone size={11} />Meta Ads Agent</div><div className="font-display text-xl">Instagram & Facebook advertising permissions</div><p className="text-xs text-muted-foreground">Enforced server-side on every advertising action. Per-employee overrides: Users → Ads permissions.</p></div>
        <Button onClick={save} disabled={busy} data-testid="ads-perm-save"><Save size={14} className="mr-2" />Save advertising permissions</Button>
      </div>
      <div className="overflow-x-auto"><table className="text-xs min-w-[900px] w-full">
        <thead className="bg-muted/50"><tr><th className="text-left px-3 py-2 sticky left-0 bg-muted/50">Role</th>{data.actions.map((a) => <th key={a.key} className="px-2 py-2 text-center font-medium whitespace-normal leading-tight max-w-[110px]">{a.label}</th>)}</tr></thead>
        <tbody>{data.roles.filter((r) => r !== "customer").map((r) => <tr key={r} className="border-t border-border" data-testid={`ads-perm-row-${r}`}>
          <td className="px-3 py-2 font-medium sticky left-0 bg-card whitespace-nowrap">{roleLabel(r)}{locked(r) && <span className="ml-1 text-[10px] text-muted-foreground">(locked)</span>}</td>
          {data.actions.map((a) => <td key={a.key} className="text-center px-2 py-2"><input type="checkbox" className="h-4 w-4 accent-[hsl(var(--brand))]" checked={!!data.matrix[r]?.[a.key]} disabled={locked(r)} onChange={() => toggle(r, a.key)} data-testid={`ads-perm-${r}-${a.key}`} /></td>)}
        </tr>)}</tbody>
      </table></div>
    </section>
  );
}
