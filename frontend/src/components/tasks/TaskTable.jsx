import { Checkbox } from "@/components/ui/checkbox";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Pencil, History, RotateCcw, Trash2, ArrowUpDown, ArrowUp, ArrowDown, Clock, Link2, User } from "lucide-react";
import { PRIORITIES, PRIORITY_META, OPEN_STATUSES, STATUS_META, fmtDate, fmtTime12, fmtDateTimeIST } from "./taskMeta";

export const PriorityChip = ({ p }) => {
  const m = PRIORITY_META[p] || PRIORITY_META.medium;
  return <span className={`inline-flex items-center gap-1.5 text-xs font-medium border rounded-full px-2 py-0.5 ${m.chip}`}><span className={`w-2 h-2 rounded-full ${m.dot}`} />{m.label}</span>;
};

export const StatusChip = ({ s }) => {
  const m = STATUS_META[s] || STATUS_META.not_started;
  return <span className={`inline-flex items-center text-xs font-medium border rounded-full px-2 py-0.5 ${m.chip}`}>{m.label}</span>;
};

const inlineTrigger = "h-7 text-xs px-2 w-auto min-w-[7rem] border-transparent bg-transparent hover:bg-muted/60 data-[state=open]:bg-muted";

export function InlinePriority({ t, onChange, disabled }) {
  return (
    <Select value={t.priority} onValueChange={(v) => onChange(t, { priority: v })} disabled={disabled}>
      <SelectTrigger className={inlineTrigger} data-testid={`task-priority-${t.id}`}><SelectValue><PriorityChip p={t.priority} /></SelectValue></SelectTrigger>
      <SelectContent>{PRIORITIES.map((p) => <SelectItem key={p} value={p}><PriorityChip p={p} /></SelectItem>)}</SelectContent>
    </Select>
  );
}

export function InlineStatus({ t, onChange, disabled }) {
  if (t.status === "completed") return <StatusChip s="completed" />;
  return (
    <Select value={t.status} onValueChange={(v) => onChange(t, { status: v })} disabled={disabled}>
      <SelectTrigger className={inlineTrigger} data-testid={`task-status-${t.id}`}><SelectValue><StatusChip s={t.display_status} /></SelectValue></SelectTrigger>
      <SelectContent>{OPEN_STATUSES.map((s) => <SelectItem key={s} value={s}><StatusChip s={s} /></SelectItem>)}</SelectContent>
    </Select>
  );
}

export function InlineAssignee({ t, meta, onChange }) {
  if (!meta.can_manage || t.status === "completed") return <span className="inline-flex items-center gap-1 text-xs"><User size={12} className="text-muted-foreground" />{t.assigned_to_name || "—"}</span>;
  return (
    <Select value={t.assigned_to || ""} onValueChange={(v) => onChange(t, { assigned_to: v, assigned_to_name: meta.staff.find((s) => s.id === v)?.name || "" })}>
      <SelectTrigger className={inlineTrigger} data-testid={`task-assignee-${t.id}`}><SelectValue placeholder="Unassigned" /></SelectTrigger>
      <SelectContent>{meta.staff.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent>
    </Select>
  );
}

export function DueCell({ t }) {
  if (!t.due_date) return <span className="text-muted-foreground text-xs">—</span>;
  return (
    <div className={`text-xs ${t.is_overdue ? "text-red-600 font-semibold" : t.is_due_today ? "text-orange-600 font-semibold" : ""}`}>
      <div>{fmtDate(t.due_date)}</div>
      {t.due_time && <div className="flex items-center gap-1 text-[11px] opacity-80"><Clock size={10} />{fmtTime12(t.due_time)}</div>}
      {t.is_overdue && <div className="text-[10px] uppercase tracking-widest">Overdue</div>}
      {t.is_due_today && !t.is_overdue && <div className="text-[10px] uppercase tracking-widest">Due today</div>}
    </div>
  );
}

export function RowActions({ t, meta, onEdit, onHistory, onReopen, onDelete }) {
  const canEdit = t.status !== "completed" || meta.can_manage;
  const canDelete = meta.can_delete || t.created_by === meta.me.id;
  return (
    <div className="flex items-center justify-end gap-0.5">
      {canEdit && <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => onEdit(t)} title="Edit" data-testid={`task-edit-${t.id}`}><Pencil size={13} /></Button>}
      <Button size="icon" variant="ghost" className="h-7 w-7" onClick={() => onHistory(t)} title="History" data-testid={`task-history-${t.id}`}><History size={13} /></Button>
      {t.status === "completed" && meta.can_manage && <Button size="icon" variant="ghost" className="h-7 w-7 text-orange-600" onClick={() => onReopen(t)} title="Reopen" data-testid={`task-reopen-${t.id}`}><RotateCcw size={13} /></Button>}
      {canDelete && <Button data-perm="delete" size="icon" variant="ghost" className="h-7 w-7 text-red-600" onClick={() => onDelete(t)} title="Delete" data-testid={`task-delete-${t.id}`}><Trash2 size={13} /></Button>}
    </div>
  );
}

export function SortHeader({ label, field, sort, setSort, className = "" }) {
  const active = sort.field === field;
  const Icon = !active ? ArrowUpDown : sort.order === "asc" ? ArrowUp : ArrowDown;
  return (
    <th className={`text-left px-3 py-3 select-none ${className}`}>
      <button type="button" className={`inline-flex items-center gap-1 hover:text-foreground ${active ? "text-brand" : ""}`} onClick={() => setSort({ field, order: active && sort.order === "asc" ? "desc" : "asc" })} data-testid={`sort-${field}`}>
        {label} <Icon size={11} />
      </button>
    </th>
  );
}

export function TaskTable({ items, tab, meta, sort, setSort, onComplete, onInline, onEdit, onHistory, onReopen, onDelete }) {
  const completed = tab === "completed";
  return (
    <div className="hidden md:block rounded-xl border border-border bg-card overflow-x-auto">
      <table className="w-full text-sm min-w-[1080px]" data-testid="task-table">
        <thead className="bg-[#EAD9F5] text-[11px] uppercase tracking-[0.18em] text-slate-700">
          <tr>
            <th className="px-3 py-3 w-9"></th>
            <SortHeader label="Task" field="title" sort={sort} setSort={setSort} />
            <SortHeader label={completed ? "Completed on" : "Due date"} field={completed ? "completed_at" : "due_date"} sort={sort} setSort={setSort} />
            <SortHeader label="Priority" field="priority" sort={sort} setSort={setSort} />
            <th className="text-left px-3 py-3">Status</th>
            <th className="text-left px-3 py-3">Category</th>
            <th className="text-left px-3 py-3">{completed ? "Completed by" : "Delegate to"}</th>
            <th className="text-left px-3 py-3">Description</th>
            <th className="text-right px-3 py-3">Actions</th>
          </tr>
        </thead>
        <tbody>
          {items.length === 0 && <tr><td colSpan={9} className="text-center py-14 text-muted-foreground" data-testid="task-table-empty">No tasks here.</td></tr>}
          {items.map((t) => (
            <tr key={t.id} className={`border-t border-border hover:bg-muted/30 transition-colors ${t.is_overdue ? "bg-red-50/70" : ""} ${completed ? "opacity-80" : ""}`} data-testid={`task-row-${t.id}`}>
              <td className="px-3 py-2 align-top">
                <Checkbox checked={t.status === "completed"} disabled={t.status === "completed"} onCheckedChange={() => onComplete(t)} data-testid={`task-complete-${t.id}`} aria-label="Mark completed" />
              </td>
              <td className="px-3 py-2 align-top">
                <div className={`font-medium ${completed ? "line-through decoration-muted-foreground/60" : ""}`}>{t.title}</div>
                <div className="text-[11px] text-muted-foreground flex flex-wrap gap-x-2 mt-0.5">
                  <span>Created {fmtDate(t.created_at)} · {t.created_by_name || "—"}</span>
                  {t.related_name && <span className="inline-flex items-center gap-1 text-brand"><Link2 size={10} />{t.related_type}: {t.related_name}</span>}
                </div>
              </td>
              <td className="px-3 py-2 align-top">
                {completed ? <div className="text-xs">{fmtDateTimeIST(t.completed_at)}<div className="text-muted-foreground">Due was {fmtDate(t.due_date)}</div></div> : <DueCell t={t} />}
              </td>
              <td className="px-3 py-2 align-top"><InlinePriority t={t} onChange={onInline} disabled={completed} /></td>
              <td className="px-3 py-2 align-top"><InlineStatus t={t} onChange={onInline} /></td>
              <td className="px-3 py-2 align-top text-xs">{t.category || "—"}</td>
              <td className="px-3 py-2 align-top">{completed ? <span className="text-xs">{t.completed_by_name || "—"}</span> : <InlineAssignee t={t} meta={meta} onChange={onInline} />}</td>
              <td className="px-3 py-2 align-top text-xs text-muted-foreground max-w-[220px]"><div className="line-clamp-2" title={t.description}>{t.description || "—"}</div></td>
              <td className="px-3 py-2 align-top"><RowActions t={t} meta={meta} onEdit={onEdit} onHistory={onHistory} onReopen={onReopen} onDelete={onDelete} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TaskCards({ items, tab, meta, onComplete, onInline, onEdit, onHistory, onReopen, onDelete }) {
  const completed = tab === "completed";
  return (
    <div className="md:hidden space-y-3" data-testid="task-cards">
      {items.length === 0 && <div className="rounded-xl border border-border bg-card text-center py-12 text-muted-foreground text-sm">No tasks here.</div>}
      {items.map((t) => (
        <div key={t.id} className={`rounded-xl border bg-card p-3 space-y-2 ${t.is_overdue ? "border-red-300 bg-red-50/60" : "border-border"}`} data-testid={`task-card-${t.id}`}>
          <div className="flex items-start gap-2">
            <Checkbox className="mt-1" checked={t.status === "completed"} disabled={t.status === "completed"} onCheckedChange={() => onComplete(t)} data-testid={`task-complete-m-${t.id}`} />
            <div className="flex-1 min-w-0">
              <div className={`font-medium text-sm ${completed ? "line-through" : ""}`}>{t.title}</div>
              {t.description && <div className="text-xs text-muted-foreground line-clamp-2">{t.description}</div>}
              <div className="text-[11px] text-muted-foreground mt-0.5">{t.category} · by {t.created_by_name || "—"}{t.related_name ? ` · ${t.related_name}` : ""}</div>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <InlinePriority t={t} onChange={onInline} disabled={completed} />
            <InlineStatus t={t} onChange={onInline} />
            {completed ? <span className="text-xs">✓ {t.completed_by_name} · {fmtDateTimeIST(t.completed_at)}</span> : <InlineAssignee t={t} meta={meta} onChange={onInline} />}
          </div>
          <div className="flex items-center justify-between">
            {completed ? <span className="text-xs text-muted-foreground">Due was {fmtDate(t.due_date)}</span> : <DueCell t={t} />}
            <RowActions t={t} meta={meta} onEdit={onEdit} onHistory={onHistory} onReopen={onReopen} onDelete={onDelete} />
          </div>
        </div>
      ))}
    </div>
  );
}
