import { useState } from "react";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { CalendarIcon, X } from "lucide-react";
import { format, parseISO } from "date-fns";

function toIso(d) {
  if (!d) return "";
  // Local YYYY-MM-DD (avoid timezone shift from toISOString)
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/**
 * DateRangePicker
 * Props:
 *   value: { start: 'YYYY-MM-DD', end: 'YYYY-MM-DD' }
 *   onChange: ({start, end}) => void
 *   testid: string
 *   presets: boolean (default true)
 */
export default function DateRangePicker({ value, onChange, testid = "date-range", presets = true }) {
  const [open, setOpen] = useState(false);
  const start = value?.start ? parseISO(value.start) : undefined;
  const end = value?.end ? parseISO(value.end) : undefined;

  const label = start && end
    ? `${format(start, "d MMM yyyy")} — ${format(end, "d MMM yyyy")}`
    : start
    ? `${format(start, "d MMM yyyy")} — …`
    : "Pick a date range";

  const applyPreset = (days) => {
    const today = new Date();
    const from = new Date(today);
    from.setDate(today.getDate() - days + 1);
    onChange({ start: toIso(from), end: toIso(today) });
    setOpen(false);
  };

  const clearRange = (e) => {
    e.stopPropagation();
    onChange({ start: "", end: "" });
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button variant="outline" size="sm" className="min-w-[240px] justify-between" data-testid={`${testid}-trigger`}>
          <span className="flex items-center gap-2">
            <CalendarIcon size={14} />
            <span className={!start ? "text-muted-foreground" : ""}>{label}</span>
          </span>
          {(start || end) && (
            <span
              role="button"
              tabIndex={0}
              onClick={clearRange}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") clearRange(e);
              }}
              className="ml-2 text-muted-foreground hover:text-foreground cursor-pointer"
              data-testid={`${testid}-clear`}
              aria-label="Clear date range"
            >
              <X size={14} />
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto p-0" data-testid={`${testid}-popover`}>
        <div className="flex flex-col sm:flex-row">
          {presets && (
            <div className="border-b sm:border-b-0 sm:border-r border-border p-3 flex flex-row sm:flex-col gap-1 flex-wrap sm:min-w-[140px]">
              <Button variant="ghost" size="sm" className="justify-start" onClick={() => applyPreset(7)} data-testid={`${testid}-preset-7d`}>Last 7 days</Button>
              <Button variant="ghost" size="sm" className="justify-start" onClick={() => applyPreset(30)} data-testid={`${testid}-preset-30d`}>Last 30 days</Button>
              <Button variant="ghost" size="sm" className="justify-start" onClick={() => applyPreset(90)} data-testid={`${testid}-preset-90d`}>Last 90 days</Button>
              <Button variant="ghost" size="sm" className="justify-start" onClick={() => applyPreset(365)} data-testid={`${testid}-preset-365d`}>Last 1 year</Button>
              <Button variant="ghost" size="sm" className="justify-start text-muted-foreground" onClick={() => { onChange({ start: "", end: "" }); setOpen(false); }} data-testid={`${testid}-preset-clear`}>Clear</Button>
            </div>
          )}
          <Calendar
            mode="range"
            numberOfMonths={2}
            selected={{ from: start, to: end }}
            onSelect={(range) => {
              onChange({ start: range?.from ? toIso(range.from) : "", end: range?.to ? toIso(range.to) : "" });
            }}
            defaultMonth={start || new Date()}
          />
        </div>
      </PopoverContent>
    </Popover>
  );
}
