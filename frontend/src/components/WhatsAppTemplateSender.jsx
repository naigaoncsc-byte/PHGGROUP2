import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { COMPANY } from "@/lib/company";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import { MessageCircle, Send, Sparkles, Pencil } from "lucide-react";
import { Link } from "react-router-dom";

const CATEGORY_LABEL = {
  follow_up: "Follow-up", welcome: "Welcome", site_visit: "Site visit",
  offer: "New listing", feedback: "Feedback", custom: "Custom",
};

function normalisePhone(raw) {
  if (!raw) return "";
  const digits = String(raw).replace(/\D/g, "");
  if (digits.length === 10) return `91${digits}`;
  if (digits.startsWith("0") && digits.length === 11) return `91${digits.slice(1)}`;
  return digits;
}

/** Replace {name}, {phone}, {interest}, {follow_up_date}, {budget}, {agent_name}, {city} placeholders */
export function fillTemplate(message, lead, agentName = "Property Hubs Team") {
  const vars = {
    name: lead?.name || "there",
    phone: lead?.phone || "",
    interest: lead?.interest || "your requirement",
    follow_up_date: lead?.follow_up_date || "the scheduled date",
    budget: lead?.budget_min && lead?.budget_max ? `₹${lead.budget_min} – ₹${lead.budget_max}` : "your budget range",
    agent_name: agentName,
    city: lead?.city || "",
  };
  return String(message || "").replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? `{${k}}`);
}

export function waLinkFor(phone, message) {
  const p = normalisePhone(phone || COMPANY.phoneRaw);
  return `https://wa.me/${p}?text=${encodeURIComponent(message)}`;
}

/** Compact button that opens a popover with template picker + preview + send */
export default function WhatsAppTemplateSender({ lead, size = "sm", variant = "outline", label = "WhatsApp", testId = "wa-send" }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const [templates, setTemplates] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!open || templates.length) return;
    api.get("/whatsapp/templates").then((r) => {
      setTemplates(r.data || []);
      if (r.data?.[0]) {
        setSelectedId(r.data[0].id);
        setMessage(fillTemplate(r.data[0].message, lead, user?.name));
      }
    }).catch(() => setTemplates([]));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const pick = (t) => {
    setSelectedId(t.id);
    setMessage(fillTemplate(t.message, lead, user?.name));
  };

  const send = () => {
    if (!lead?.phone) return;
    window.open(waLinkFor(lead.phone, message), "_blank");
    setOpen(false);
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <Button
          variant={variant}
          size={size}
          className={variant === "outline" ? "border-[#25D366]/40 text-[#128C7E] hover:bg-[#25D366]/10" : "bg-[#25D366] hover:bg-[#1EBE58] text-white"}
          data-testid={testId}
        >
          <MessageCircle size={14} className="mr-1.5" />{label}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[calc(100vw-2rem)] sm:w-[420px] p-0 overflow-hidden" data-testid="wa-popover">
        <div className="p-4 border-b border-border bg-muted/30">
          <div className="text-[10px] uppercase tracking-[0.24em] text-[#128C7E] flex items-center gap-1"><Sparkles size={11} /> Templates</div>
          <div className="text-sm font-medium mt-0.5 truncate">Send to {lead?.name || "lead"} · {lead?.phone || "—"}</div>
        </div>
        <div className="p-3 max-h-40 overflow-y-auto space-y-1.5 border-b border-border">
          {templates.length === 0 && <div className="text-xs text-muted-foreground text-center py-3">No templates yet.</div>}
          {templates.map((t) => (
            <button
              type="button"
              key={t.id}
              onClick={() => pick(t)}
              data-testid={`wa-template-${t.id}`}
              className={`w-full text-left rounded-md px-3 py-2 border transition ${
                selectedId === t.id ? "border-[#25D366] bg-[#25D366]/5" : "border-transparent hover:bg-muted/50"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <div className="text-sm font-medium truncate">{t.name}</div>
                <Badge variant="secondary" className="text-[10px] uppercase tracking-widest">{CATEGORY_LABEL[t.category] || t.category}</Badge>
              </div>
            </button>
          ))}
        </div>
        <div className="p-3 space-y-2">
          <div className="text-[10px] uppercase tracking-[0.24em] text-muted-foreground">Preview &amp; edit</div>
          <Textarea rows={6} value={message} onChange={(e) => setMessage(e.target.value)} className="text-sm" data-testid="wa-message" />
          <div className="flex items-center justify-between gap-2">
            <Link to="/admin/whatsapp-templates" className="text-[11px] text-muted-foreground hover:text-brand inline-flex items-center gap-1"><Pencil size={11} />Manage templates</Link>
            <Button onClick={send} disabled={!lead?.phone || !message.trim()} className="bg-[#25D366] hover:bg-[#1EBE58] text-white" data-testid="wa-send-btn"><Send size={13} className="mr-1.5" />Open WhatsApp</Button>
          </div>
        </div>
      </PopoverContent>
    </Popover>
  );
}
