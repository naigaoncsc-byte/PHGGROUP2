import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Target } from "lucide-react";
import { Toaster } from "sonner";
import { GoalDashboard, fmtD } from "@/components/goals/GoalDashboard";
import { GoalsList } from "@/components/goals/GoalsList";
import { MonthlyComparison } from "@/components/goals/MonthlyComparison";

export default function Goals() {
  const [meta, setMeta] = useState(null);
  const [staffId, setStaffId] = useState("");
  useEffect(() => { api.get("/goals/meta").then((r) => { setMeta(r.data); setStaffId(r.data.me.id); }).catch(() => setMeta(false)); }, []);
  if (meta === null) return <div className="p-6 text-sm text-muted-foreground">Loading…</div>;
  if (!meta) return <div className="p-6 text-sm text-muted-foreground">Could not load goals.</div>;
  return (
    <div className="space-y-5 max-w-full overflow-x-hidden" data-testid="goals-page">
      <Toaster richColors position="top-right" />
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1 flex items-center gap-1.5"><Target size={12} />Performance</div>
        <h1 className="font-display text-3xl md:text-4xl leading-tight">Staff Goals</h1>
        <p className="text-sm text-muted-foreground mt-1">Targets vs actual CRM activity — calls, completed follow-ups, completed site visits, confirmed bookings. Asia/Kolkata · today {fmtD(meta.today_ist)}</p>
      </div>
      <Tabs defaultValue="dashboard">
        <TabsList className="grid grid-cols-3 w-full sm:w-auto sm:inline-grid h-auto">
          <TabsTrigger value="dashboard" data-testid="tab-goal-dashboard">Dashboard</TabsTrigger>
          <TabsTrigger value="goals" data-testid="tab-goal-manage">{meta.is_admin ? "Manage Goals" : "My Goals"}</TabsTrigger>
          <TabsTrigger value="monthly" data-testid="tab-goal-monthly"><span className="sm:hidden">Monthly</span><span className="hidden sm:inline">Monthly Comparison</span></TabsTrigger>
        </TabsList>
        <TabsContent value="dashboard" className="mt-5 space-y-4">
          {meta.is_admin && (
            <Select value={staffId} onValueChange={setStaffId}><SelectTrigger className="h-9 w-64" data-testid="dashboard-staff"><SelectValue /></SelectTrigger>
              <SelectContent>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}{s.id === meta.me.id ? " (you)" : ""}</SelectItem>)}</SelectContent></Select>
          )}
          <GoalDashboard staffId={staffId} meta={meta} />
        </TabsContent>
        <TabsContent value="goals" className="mt-5"><GoalsList meta={meta} /></TabsContent>
        <TabsContent value="monthly" className="mt-5"><MonthlyComparison meta={meta} /></TabsContent>
      </Tabs>
    </div>
  );
}
