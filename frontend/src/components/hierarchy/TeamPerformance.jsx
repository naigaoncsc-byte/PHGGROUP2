import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { GitBranch, ArrowRight } from "lucide-react";

const ROLES = ["super_admin", "admin", "senior_manager", "manager", "team_leader"];

export function TeamPerformance() {
  const { user } = useAuth();
  const [rows, setRows] = useState(null);
  const show = user && ROLES.includes(user.role);

  useEffect(() => {
    if (!show) return;
    api.get("/reports/staff").then((r) => setRows(r.data.rows || [])).catch(() => setRows([]));
  }, [show, user]);

  if (!show || !rows) return null;
  const team = rows.filter((r) => r.total_leads > 0 || r.followups_upcoming > 0 || r.kind === "user").slice(0, 12);
  const isAdmin = ["super_admin", "admin"].includes(user.role);

  return (
    <div className="rounded-xl border border-border bg-card p-5" data-testid="team-performance">
      <div className="flex items-center justify-between gap-2 mb-3">
        <div>
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand flex items-center gap-1.5"><GitBranch size={11} />{isAdmin ? "Company" : "My reporting team"}</div>
          <div className="font-display text-xl leading-tight">Individual performance</div>
        </div>
        <Link to="/admin/reports" className="text-xs text-brand hover:underline inline-flex items-center gap-1" data-testid="team-performance-reports">Full report <ArrowRight size={12} /></Link>
      </div>
      {team.length === 0 ? (
        <div className="text-sm text-muted-foreground py-6 text-center" data-testid="team-performance-empty">No team members report to you yet. Ask Admin to set “Reports to” on your staff.</div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm min-w-[560px]">
            <thead className="text-[10px] uppercase tracking-widest text-muted-foreground">
              <tr><th className="text-left py-1.5">Staff</th><th className="text-right py-1.5">Leads</th><th className="text-right py-1.5">Hot</th><th className="text-right py-1.5">Site visits</th><th className="text-right py-1.5">Follow-ups due</th><th className="text-right py-1.5">Converted</th><th className="text-right py-1.5">Rate</th></tr>
            </thead>
            <tbody>
              {team.map((r) => (
                <tr key={r.id} className="border-t border-border/70" data-testid={`team-row-${r.id}`}>
                  <td className="py-2"><div className="font-medium">{r.name}{r.id === user.id && <span className="ml-1 text-[10px] text-muted-foreground">(you)</span>}</div><div className="text-[10px] uppercase tracking-widest text-muted-foreground">{String(r.role || "").replace(/_/g, " ")}</div></td>
                  <td className="py-2 text-right">{r.total_leads}</td>
                  <td className="py-2 text-right">{r.hot_leads}</td>
                  <td className="py-2 text-right">{r.site_visits}</td>
                  <td className="py-2 text-right">{r.followups_upcoming}</td>
                  <td className="py-2 text-right text-emerald-700 font-medium">{r.converted}</td>
                  <td className="py-2 text-right">{r.conversion_rate}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
