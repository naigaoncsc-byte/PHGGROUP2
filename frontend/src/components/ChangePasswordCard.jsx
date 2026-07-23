import { useState } from "react";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { KeyRound, Eye, EyeOff, ShieldCheck, Loader2 } from "lucide-react";
import { toast } from "sonner";

function strength(pw) {
  if (!pw) return { score: 0, label: "", cls: "" };
  let score = 0;
  if (pw.length >= 8) score++;
  if (pw.length >= 12) score++;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) score++;
  if (/\d/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  const grades = [
    { label: "Too short", cls: "bg-muted text-muted-foreground" },
    { label: "Weak", cls: "bg-red-100 text-red-700" },
    { label: "Weak", cls: "bg-red-100 text-red-700" },
    { label: "Fair", cls: "bg-amber-100 text-amber-800" },
    { label: "Strong", cls: "bg-emerald-100 text-emerald-800" },
    { label: "Excellent", cls: "bg-emerald-100 text-emerald-800" },
  ];
  return { score, ...grades[score] };
}

function PwdField({ label, value, onChange, show, onToggle, testid, placeholder, autoComplete }) {
  return (
    <div>
      <Label className="text-xs">{label}</Label>
      <div className="relative">
        <Input
          type={show ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          autoComplete={autoComplete}
          data-testid={testid}
          className="pr-10"
        />
        <button
          type="button"
          onClick={onToggle}
          className="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
          aria-label={show ? "Hide password" : "Show password"}
          data-testid={`${testid}-toggle`}
        >
          {show ? <EyeOff size={14} /> : <Eye size={14} />}
        </button>
      </div>
    </div>
  );
}

export default function ChangePasswordCard() {
  const [f, setF] = useState({ current: "", next: "", confirm: "" });
  const [show, setShow] = useState({ current: false, next: false, confirm: false });
  const [busy, setBusy] = useState(false);

  const st = strength(f.next);
  const canSubmit =
    f.current && f.next && f.confirm && f.next.length >= 8 && f.next === f.confirm && f.next !== f.current;

  const submit = async (e) => {
    e.preventDefault();
    if (f.next !== f.confirm) { toast.error("New password and confirmation don't match"); return; }
    if (f.next.length < 8) { toast.error("New password must be at least 8 characters"); return; }
    if (f.next === f.current) { toast.error("New password must be different from your current one"); return; }
    setBusy(true);
    try {
      await api.post("/auth/change-password", { current_password: f.current, new_password: f.next });
      toast.success("Password updated. Please use the new password next time you sign in.");
      setF({ current: "", next: "", confirm: "" });
    } catch (err) {
      const msg = err.response?.data?.detail || "Failed to change password";
      toast.error(msg);
    } finally { setBusy(false); }
  };

  return (
    <div className="rounded-xl border border-border bg-card p-6" data-testid="change-password-card">
      <div className="flex items-center gap-2 mb-3">
        <KeyRound size={14} className="text-brand" />
        <div className="text-[10px] uppercase tracking-[0.24em] text-brand">Security</div>
      </div>
      <div className="font-display text-xl">Change your password</div>
      <p className="text-xs text-muted-foreground mt-1 mb-4">
        Use a unique, strong password (min 8 characters). After saving, use the new password on next sign-in.
      </p>

      <form onSubmit={submit} className="space-y-3">
        <PwdField
          label="Current password"
          value={f.current}
          onChange={(v) => setF({ ...f, current: v })}
          show={show.current}
          onToggle={() => setShow({ ...show, current: !show.current })}
          testid="pwd-current"
          placeholder="Enter existing password"
          autoComplete="current-password"
        />
        <PwdField
          label="New password"
          value={f.next}
          onChange={(v) => setF({ ...f, next: v })}
          show={show.next}
          onToggle={() => setShow({ ...show, next: !show.next })}
          testid="pwd-new"
          placeholder="At least 8 characters"
          autoComplete="new-password"
        />
        {f.next && (
          <div className="flex items-center gap-2">
            <div className="flex-1 flex gap-1">
              {[0, 1, 2, 3, 4].map((i) => (
                <div key={i} className={`h-1.5 flex-1 rounded ${i < st.score ? "bg-brand" : "bg-muted"}`} />
              ))}
            </div>
            <span className={`text-[10px] uppercase tracking-widest px-2 py-0.5 rounded ${st.cls}`}>{st.label}</span>
          </div>
        )}
        <PwdField
          label="Confirm new password"
          value={f.confirm}
          onChange={(v) => setF({ ...f, confirm: v })}
          show={show.confirm}
          onToggle={() => setShow({ ...show, confirm: !show.confirm })}
          testid="pwd-confirm"
          placeholder="Re-enter new password"
          autoComplete="new-password"
        />
        {f.confirm && f.next && f.next !== f.confirm && (
          <div className="text-xs text-destructive">Passwords don&apos;t match</div>
        )}

        <div className="pt-2">
          <Button type="submit" disabled={!canSubmit || busy} className="bg-brand text-white hover:bg-brand-600" data-testid="pwd-submit">
            {busy ? <Loader2 size={14} className="mr-2 animate-spin" /> : <ShieldCheck size={14} className="mr-2" />}
            {busy ? "Updating…" : "Update password"}
          </Button>
        </div>
      </form>
    </div>
  );
}
