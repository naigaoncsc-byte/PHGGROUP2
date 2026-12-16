import { useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { API } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Copy, Facebook, Instagram, Mail, Webhook, Check } from "lucide-react";
import { toast } from "sonner";
import ChangePasswordCard from "@/components/ChangePasswordCard";
import SystemSettingsCard from "@/components/SystemSettingsCard";
import CompanySettingsCard from "@/components/CompanySettingsCard";
import QuotationBankSettings from "@/components/legal/QuotationBankSettings";

function EndpointRow({ label, path, icon: Icon, hint, testKey }) {
  const url = `${API}${path}`;
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true); toast.success("Endpoint copied");
      setTimeout(() => setCopied(false), 1500);
    } catch { toast.error("Copy failed"); }
  };
  return (
    <div className="rounded-lg border border-border p-3 bg-muted/30" data-testid={`endpoint-${testKey}`}>
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2 min-w-0">
          <Icon size={16} className="text-brand shrink-0" />
          <div className="min-w-0">
            <div className="font-medium text-sm">{label}</div>
            <div className="text-[10px] uppercase tracking-widest text-muted-foreground">POST · JSON body</div>
          </div>
        </div>
        <Button variant="outline" size="sm" onClick={copy}>{copied ? <Check size={12} /> : <Copy size={12} />}</Button>
      </div>
      <div className="mt-2 font-mono text-[11px] bg-white border border-border rounded px-2 py-1.5 break-all">{url}</div>
      {hint && <div className="text-[11px] text-muted-foreground mt-2">{hint}</div>}
    </div>
  );
}

export default function Settings() {
  const { user } = useAuth();
  return (
    <div className="space-y-6">
      <div>
        <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-1">Configuration</div>
        <h1 className="font-display text-4xl leading-tight">Settings</h1>
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Profile</div>
          <div className="space-y-2 text-sm">
            <div className="flex justify-between"><span className="text-muted-foreground">Name</span><span className="font-medium">{user?.name}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">Email</span><span className="font-medium">{user?.email}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">Role</span><span className="font-medium uppercase tracking-widest text-xs">{user?.role?.replace("_", " ")}</span></div>
            <div className="flex justify-between"><span className="text-muted-foreground">Branch</span><span className="font-medium">{user?.branch || "—"}</span></div>
          </div>
        </div>

        <ChangePasswordCard />

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Branding</div>
          <div className="text-sm text-muted-foreground">Primary color <span className="ml-2 inline-block w-4 h-4 rounded align-middle bg-brand" /> <span className="ml-1 font-mono text-xs">#0F4C81</span></div>
          <div className="text-sm text-muted-foreground mt-2">Accent color <span className="ml-2 inline-block w-4 h-4 rounded align-middle bg-gold" /> <span className="ml-1 font-mono text-xs">#D4AF37</span></div>
          <div className="text-sm text-muted-foreground mt-3">MahaRERA · <span className="font-mono text-xs">A031242502842</span></div>
          <div className="text-sm text-muted-foreground mt-1">Office · Vasai, Palghar</div>
        </div>
      </div>

      <CompanySettingsCard />
      <QuotationBankSettings />

      <SystemSettingsCard />

      {/* External Lead Sources */}
      <div className="rounded-xl border border-border bg-card p-6">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-1 flex items-center gap-2"><Webhook size={12} />Lead capture endpoints</div>
            <div className="font-display text-2xl">Bring every lead into the CRM automatically</div>
            <p className="text-sm text-muted-foreground mt-1">Paste any of the endpoints below into Meta Business Suite, Zapier, Make, Cloudflare Email Workers or your own automations — new leads land directly in <b>Leads</b>.</p>
          </div>
        </div>
        <div className="grid md:grid-cols-2 gap-4">
          <EndpointRow testKey="meta-facebook-lead-ads" label="Meta / Facebook Lead Ads" path="/webhooks/facebook" icon={Facebook}
            hint="Handles native Meta Lead Ads webhook shape (entry[].changes[].value.field_data). Also accepts flat {name, phone, email} JSON from Zapier/Make. GET on the same URL supports Facebook's subscription verification (hub.challenge)." />
          <EndpointRow testKey="meta-instagram-dm-lead" label="Meta / Instagram DM lead" path="/webhooks/instagram" icon={Instagram}
            hint="Accepts flat {name, phone, message} JSON. Wire Instagram DM automations here." />
          <EndpointRow testKey="email-lead" label="Email → Lead" path="/webhooks/email" icon={Mail}
            hint="Point your email parser (Zapier, Make, Cloudflare Email Workers) here. Accepts {from_name, from_email, subject, body, phone}." />
          <EndpointRow testKey="generic-any-source" label="Generic (any source)" path="/webhooks/generic" icon={Webhook}
            hint="Universal receiver — accepts any JSON, normalises common keys (name, phone, email, message, interest) and creates a lead with source=generic." />
        </div>
        <div className="mt-4 text-xs text-muted-foreground">
          Set an optional <code className="bg-muted px-1.5 py-0.5 rounded">WEBHOOK_TOKEN</code> environment variable to require <code className="bg-muted px-1.5 py-0.5 rounded">?token=…</code> or <code className="bg-muted px-1.5 py-0.5 rounded">X-Webhook-Token</code> header on all incoming webhooks.
        </div>
      </div>

      <div className="grid md:grid-cols-2 gap-6">
        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Integrations</div>
          <ul className="text-sm space-y-2">
            <li className="flex justify-between"><span>WhatsApp click-to-chat</span><span className="text-emerald-600 font-medium">Enabled · +91 92094 63396</span></li>
            <li className="flex justify-between"><span>WhatsApp templates</span><span className="text-emerald-600 font-medium">5 seeded</span></li>
            <li className="flex justify-between"><span>Google Maps embed</span><span className="text-emerald-600 font-medium">Enabled</span></li>
            <li className="flex justify-between"><span>Meta / Facebook webhook</span><span className="text-emerald-600 font-medium">Ready</span></li>
            <li className="flex justify-between"><span>Instagram webhook</span><span className="text-emerald-600 font-medium">Ready</span></li>
            <li className="flex justify-between"><span>Email webhook</span><span className="text-emerald-600 font-medium">Ready</span></li>
            <li className="flex justify-between gap-4"><span>Email notifications</span><span className="text-muted-foreground text-right text-xs">Pending · alerts will go to<br/><span className="text-foreground">propertyhubs209@gmail.com</span></span></li>
            <li className="flex justify-between"><span>SMS (Twilio)</span><span className="text-muted-foreground">Not configured</span></li>
            <li className="flex justify-between"><span>Cloudinary image upload</span><span className="text-muted-foreground">Not configured</span></li>
          </ul>
        </div>

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Roles &amp; permissions</div>
          <p className="text-sm text-muted-foreground leading-relaxed">Property Hub ships with 12 pre-defined roles: Super Admin, Admin, Manager, Team Leader, Sales Executive, Telecaller, Reception, HR, Accountant, Legal, Document Executive and Customer.</p>
          <p className="mt-3 text-sm text-muted-foreground leading-relaxed">Only <b>Sales Executive, Telecaller, Team Leader, Manager</b> and <b>Reception</b> appear in the Lead assignment picker. Super Admin can edit the permission matrix from the Permissions module.</p>
        </div>
      </div>
    </div>
  );
}
