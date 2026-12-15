import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Save, Receipt } from "lucide-react";

const roleLabel = (r) => r.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** Sale Bill / Invoice permissions (Edit Invoice, Company & Bank on invoice, Defaults, Download) — Super Admin assigns. */
export function BillPermissions() {
  const { user } = useAuth();
  const isSuper = user?.role === "super_admin";
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState(false);
  const load = () => api.get("/bills-permissions").then((r) => setData(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);
  if (!data) return null;
  const toggle = (role, key) => setData((d) => ({ ...d, matrix: { ...d.matrix, [role]: { ...d.matrix[role], [key]: !d.matrix[role][key] } } }));
  const save = async () => { setBusy(true); try { await api.put("/bills-permissions", { matrix: data.matrix }); toast.success("Invoice permissions updated"); load(); } catch (e) { toast.error(e.response?.data?.detail || "Save failed"); } finally { setBusy(false); } };
  return (
    <section className="rounded-xl border border-border bg-card" data-testid="bill-permissions">
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-b border-border">
        <div><div className="text-[10px] uppercase tracking-[0.24em] text-brand inline-flex items-center gap-1"><Receipt size={11} />Sale Bill / Invoice</div><div className="font-display text-xl">Invoice editing permissions</div><p className="text-xs text-muted-foreground">Enforced server-side. Only the Super Admin can change this matrix.</p></div>
        {isSuper && <Button onClick={save} disabled={busy} data-testid="bill-perm-save"><Save size={14} className="mr-2" />Save invoice permissions</Button>}
      </div>
      <div className="overflow-x-auto"><table className="text-xs min-w-[700px] w-full">
        <thead className="bg-muted/50"><tr><th className="text-left px-3 py-2">Role</th>{data.actions.map((a) => <th key={a.key} className="px-2 py-2 text-center font-medium leading-tight max-w-[120px]">{a.label}</th>)}</tr></thead>
        <tbody>{data.roles.filter((r) => r !== "customer").map((r) => <tr key={r} className="border-t border-border" data-testid={`bill-perm-row-${r}`}>
          <td className="px-3 py-2 font-medium whitespace-nowrap">{roleLabel(r)}{r === "super_admin" && <span className="ml-1 text-[10px] text-muted-foreground">(always)</span>}</td>
          {data.actions.map((a) => <td key={a.key} className="text-center px-2 py-2"><input type="checkbox" className="h-4 w-4 accent-[hsl(var(--brand))]" checked={!!data.matrix[r]?.[a.key]} disabled={!isSuper || r === "super_admin"} onChange={() => toggle(r, a.key)} data-testid={`bill-perm-${r}-${a.key}`} /></td>)}
        </tr>)}</tbody>
      </table></div>
    </section>
  );
}
