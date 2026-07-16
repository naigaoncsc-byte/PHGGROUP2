import { useState } from "react";
import { Calendar } from "@/components/ui/calendar";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { CalendarIcon, X } from "lucide-react";
import { format, parseISO } from "date-fns";

function toIso(d) {
  if (!d) return "";
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/**
 * DatePicker — single-date shadcn calendar popover.
 * Props:
 *   value: 'YYYY-MM-DD' string (or empty)
 *   onChange: (value: string) => void
 *   placeholder: string
 *   testid: string
 *   disablePast: boolean (default false)
 */
export default function DatePicker({
  value,
  onChange,
  placeholder = "Pick a date",
  testid = "date-picker",
  disablePast = false,
  className = "",
}) {
  const [open, setOpen] = useState(false);
  const selected = value ? parseISO(value) : undefined;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          className={`w-full justify-between font-normal ${className}`}
          data-testid={`${testid}-trigger`}
        >
          <span className="flex items-center gap-2">
            <CalendarIcon size={14} />
            <span className={!selected ? "text-muted-foreground" : ""}>
              {selected ? format(selected, "d MMM yyyy") : placeholder}
            </span>
          </span>
          {selected && (
            <span
              role="button"
              tabIndex={0}
              onClick={(e) => { e.stopPropagation(); onChange(""); }}
              onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { onChange(""); } }}
              className="text-muted-foreground hover:text-foreground"
              data-testid={`${testid}-clear`}
              aria-label="Clear date"
            >
              <X size={14} />
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" className="w-auto p-0" data-testid={`${testid}-popover`}>
        <Calendar
          mode="single"
          selected={selected}
          disabled={disablePast ? { before: new Date(new Date().setHours(0, 0, 0, 0)) } : undefined}
          onSelect={(d) => {
            onChange(d ? toIso(d) : "");
            setOpen(false);
          }}
          defaultMonth={selected || new Date()}
          initialFocus
        />
      </PopoverContent>
    </Popover>
  );
}
