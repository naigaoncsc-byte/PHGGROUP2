import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toast, Toaster } from "sonner";
import { CheckCircle2, Send } from "lucide-react";
import PhoneInput, { validatePhone } from "@/components/PhoneInput";

const CALL_WHEN_LABELS = {
  right_now: "Right now (within 15 mins)",
  within_1_hour: "Within an hour",
  today_morning: "Today morning (10 AM – 1 PM)",
  today_afternoon: "Today afternoon (2 PM – 5 PM)",
  today_evening: "Today evening (5 PM – 8 PM)",
  tomorrow: "Tomorrow",
  weekend: "This weekend",
  anytime: "Anytime",
};

const EMPTY = { name: "", phone: "", email: "", interest: "buy", city: "", budget: "", call_when: "anytime", message: "" };

export default function EnquiryForm({ title = "Send an enquiry", subtitle = "Tell us what you're looking for — an advisor will call within one business hour.", compact = false, testIdPrefix = "enq" }) {
  const [f, setF] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    const chk = validatePhone(f.phone, { required: true });
    if (!chk.ok) { toast.error(chk.error); return; }
    setBusy(true);
    try {
      const parts = [];
      if (f.interest) parts.push(`Looking to ${f.interest}`);
      if (f.city) parts.push(`City: ${f.city}`);
      if (f.budget) parts.push(`Budget: ${f.budget}`);
      if (f.call_when) parts.push(`Call: ${CALL_WHEN_LABELS[f.call_when] || f.call_when}`);
      const property_title = parts.join(" · ") || "General enquiry";
      await api.post("/inquiries", {
        name: f.name,
        phone: f.phone,
        email: f.email,
        message: f.message,
        property_title,
      });
      toast.success("Enquiry received — we will call you shortly.");
      setDone(true);
      setF(EMPTY);
    } catch {
      toast.error("Unable to submit. Please try again.");
    } finally { setBusy(false); }
  };

  if (done) {
    return (
      <div className="rounded-xl border border-border bg-card p-10 text-center" data-testid={`${testIdPrefix}-success`}>
        <CheckCircle2 className="mx-auto text-gold" size={40} />
        <div className="font-display text-3xl mt-3">Thank you</div>
        <p className="text-muted-foreground mt-2 max-w-md mx-auto">Your enquiry is with our senior advisor. Expect a call from us within one business hour.</p>
        <Button variant="outline" className="mt-6" onClick={() => setDone(false)} data-testid={`${testIdPrefix}-reset`}>Send another</Button>
      </div>
    );
  }

  return (
    <div className={`rounded-xl border border-border bg-card p-6 lg:p-8 ${compact ? "" : ""}`}>
      <Toaster position="top-right" richColors />
      <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-2">Enquire now</div>
      <div className="font-display text-2xl lg:text-3xl leading-tight">{title}</div>
      {subtitle && <p className="text-sm text-muted-foreground mt-2">{subtitle}</p>}

      <form onSubmit={submit} className="mt-6 grid grid-cols-1 md:grid-cols-2 gap-3" data-testid={`${testIdPrefix}-form`}>
        <div>
          <Label className="text-xs">Full name</Label>
          <Input required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} data-testid={`${testIdPrefix}-name`} />
        </div>
        <div>
          <Label className="text-xs">Phone / WhatsApp</Label>
          <PhoneInput required value={f.phone} onChange={(v) => setF({ ...f, phone: v })} data-testid={`${testIdPrefix}-phone`} />
        </div>
        <div>
          <Label className="text-xs">Email</Label>
          <Input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} data-testid={`${testIdPrefix}-email`} />
        </div>
        <div>
          <Label className="text-xs">I&apos;m interested in</Label>
          <Select value={f.interest} onValueChange={(v) => setF({ ...f, interest: v })}>
            <SelectTrigger data-testid={`${testIdPrefix}-interest`}><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="buy">Buying a property</SelectItem>
              <SelectItem value="rent">Renting a property</SelectItem>
              <SelectItem value="sell">Selling my property</SelectItem>
              <SelectItem value="invest">Investment advisory</SelectItem>
              <SelectItem value="commercial">Commercial space</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div>
          <Label className="text-xs">Preferred city / locality</Label>
          <Input value={f.city} onChange={(e) => setF({ ...f, city: e.target.value })} data-testid={`${testIdPrefix}-city`} placeholder="e.g. Vasai, Naigaon" />
        </div>
        <div>
          <Label className="text-xs">Budget (optional)</Label>
          <Input value={f.budget} onChange={(e) => setF({ ...f, budget: e.target.value })} data-testid={`${testIdPrefix}-budget`} placeholder="e.g. 45L – 60L" />
        </div>
        <div className="md:col-span-2">
          <Label className="text-xs">When should we call you?</Label>
          <Select value={f.call_when} onValueChange={(v) => setF({ ...f, call_when: v })}>
            <SelectTrigger data-testid={`${testIdPrefix}-call-when`}><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="right_now">Right now (within 15 mins)</SelectItem>
              <SelectItem value="within_1_hour">Within an hour</SelectItem>
              <SelectItem value="today_morning">Today, morning (10 AM – 1 PM)</SelectItem>
              <SelectItem value="today_afternoon">Today, afternoon (2 PM – 5 PM)</SelectItem>
              <SelectItem value="today_evening">Today, evening (5 PM – 8 PM)</SelectItem>
              <SelectItem value="tomorrow">Tomorrow</SelectItem>
              <SelectItem value="weekend">This weekend</SelectItem>
              <SelectItem value="anytime">Anytime, at your convenience</SelectItem>
            </SelectContent>
          </Select>
        </div>
        <div className="md:col-span-2">
          <Label className="text-xs">Message</Label>
          <Textarea rows={3} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} data-testid={`${testIdPrefix}-message`} placeholder="Anything specific we should know?" />
        </div>
        <div className="md:col-span-2 flex items-center justify-between gap-4 pt-2">
          <p className="text-xs text-muted-foreground">By submitting you agree to be contacted by Property Hubs Group.</p>
          <Button type="submit" disabled={busy} className="bg-brand hover:bg-brand-600 text-white h-11 px-6" data-testid={`${testIdPrefix}-submit`}>
            <Send size={14} className="mr-2" />{busy ? "Sending…" : "Send enquiry"}
          </Button>
        </div>
      </form>
    </div>
  );
}
