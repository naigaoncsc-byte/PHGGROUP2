import { useAuth } from "@/context/AuthContext";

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

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Roles &amp; permissions</div>
          <p className="text-sm text-muted-foreground leading-relaxed">Property Hubs ships with 12 pre-defined roles: Super Admin, Admin, Manager, Team Leader, Sales Executive, Telecaller, Reception, HR, Accountant, Legal, Document Executive and Customer.</p>
          <p className="mt-3 text-sm text-muted-foreground leading-relaxed">Fine-grained permission editing (assign, revoke, custom roles) is scheduled for the next release.</p>
        </div>

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Integrations</div>
          <ul className="text-sm space-y-2">
            <li className="flex justify-between"><span>WhatsApp click-to-chat</span><span className="text-emerald-600 font-medium">Enabled · +91 92094 63396</span></li>
            <li className="flex justify-between"><span>Google Maps embed</span><span className="text-emerald-600 font-medium">Enabled</span></li>
            <li className="flex justify-between gap-4"><span>Email notifications</span><span className="text-muted-foreground text-right text-xs">Pending · alerts will go to<br/><span className="text-foreground">propertyhubs209@gmail.com</span></span></li>
            <li className="flex justify-between"><span>SMS (Twilio)</span><span className="text-muted-foreground">Not configured</span></li>
            <li className="flex justify-between"><span>Cloudinary image upload</span><span className="text-muted-foreground">Not configured</span></li>
          </ul>
        </div>

        <div className="rounded-xl border border-border bg-card p-6">
          <div className="text-[10px] uppercase tracking-[0.24em] text-brand mb-3">Branding</div>
          <div className="text-sm text-muted-foreground">Primary color <span className="ml-2 inline-block w-4 h-4 rounded align-middle bg-brand" /> <span className="ml-1 font-mono text-xs">#0F4C81</span></div>
          <div className="text-sm text-muted-foreground mt-2">Accent color <span className="ml-2 inline-block w-4 h-4 rounded align-middle bg-gold" /> <span className="ml-1 font-mono text-xs">#D4AF37</span></div>
        </div>
      </div>
    </div>
  );
}
