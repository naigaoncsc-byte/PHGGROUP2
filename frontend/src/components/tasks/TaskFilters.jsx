import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import DatePicker from "@/components/DatePicker";
import { Search, X } from "lucide-react";
import { PRIORITIES, PRIORITY_META, STATUS_META } from "./taskMeta";

export const EMPTY_FILTERS = { q: "", priority: "all", status: "all", category: "all", assigned_to: "all", due_from: "", due_to: "" };

export function TaskFilters({ filters, setFilters, meta, tab }) {
  const set = (k, v) => setFilters((f) => ({ ...f, [k]: v }));
  const dirty = JSON.stringify(filters) !== JSON.stringify(EMPTY_FILTERS);
  const statusOptions = tab === "completed" ? [] : ["not_started", "in_progress", "delegated", "overdue"];
  return (
    <div className="rounded-xl border border-border bg-card p-3 grid grid-cols-2 md:grid-cols-4 xl:grid-cols-8 gap-2 items-center" data-testid="task-filters">
      <div className="relative col-span-2">
        <Search size={13} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-muted-foreground" />
        <Input value={filters.q} onChange={(e) => set("q", e.target.value)} placeholder="Search task, description, staff…" className="pl-8 h-9" data-testid="task-search-input" />
      </div>
      <Select value={filters.priority} onValueChange={(v) => set("priority", v)}>
        <SelectTrigger className="h-9" data-testid="filter-priority"><SelectValue placeholder="Priority" /></SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All priorities</SelectItem>
          {PRIORITIES.map((p) => <SelectItem key={p} value={p}><span className="inline-flex items-center gap-2"><span className={`w-2 h-2 rounded-full ${PRIORITY_META[p].dot}`} />{PRIORITY_META[p].label}</span></SelectItem>)}
        </SelectContent>
      </Select>
      {statusOptions.length > 0 && (
        <Select value={filters.status} onValueChange={(v) => set("status", v)}>
          <SelectTrigger className="h-9" data-testid="filter-status"><SelectValue placeholder="Status" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            {statusOptions.map((s) => <SelectItem key={s} value={s}>{STATUS_META[s].label}</SelectItem>)}
          </SelectContent>
        </Select>
      )}
      <Select value={filters.category} onValueChange={(v) => set("category", v)}>
        <SelectTrigger className="h-9" data-testid="filter-category"><SelectValue placeholder="Category" /></SelectTrigger>
        <SelectContent>
          <SelectItem value="all">All categories</SelectItem>
          {meta.categories.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}
        </SelectContent>
      </Select>
      {meta.can_manage && (
        <Select value={filters.assigned_to} onValueChange={(v) => set("assigned_to", v)}>
          <SelectTrigger className="h-9" data-testid="filter-assignee"><SelectValue placeholder="Staff" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All staff</SelectItem>
            {meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
          </SelectContent>
        </Select>
      )}
      <DatePicker value={filters.due_from} onChange={(v) => set("due_from", v)} placeholder="Due from" testid="filter-due-from" className="h-9 w-full" />
      <DatePicker value={filters.due_to} onChange={(v) => set("due_to", v)} placeholder="Due to" testid="filter-due-to" className="h-9 w-full" />
      {dirty && <Button variant="ghost" size="sm" className="h-9 text-xs" onClick={() => setFilters(EMPTY_FILTERS)} data-testid="filter-clear-btn"><X size={12} className="mr-1" />Clear</Button>}
    </div>
  );
}
