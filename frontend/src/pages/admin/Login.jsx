import { useEffect, useState } from "react";
import { COMPANY } from "@/lib/company";
import { useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { LockKeyhole, MapPinOff, MapPin, RefreshCw, ShieldAlert } from "lucide-react";
import { toast, Toaster } from "sonner";
import { getGpsFix, gpsErrorMessage, deviceLabel, GPS_MSG } from "@/lib/geo";

export default function AdminLogin() {
  const { login, user } = useAuth();
  const showDemo = process.env.REACT_APP_SHOW_DEMO_CREDS === "true";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [gpsError, setGpsError] = useState("");
  const [stage, setStage] = useState("");          // "" | "gps" | "auth"
  const [terminated] = useState(() => sessionStorage.getItem("logout_reason") || "");
  const navigate = useNavigate();

  useEffect(() => {
    if (user && user !== false) {
      navigate("/admin", { replace: true });
    }
  }, [user, navigate]);

  const submit = async (e) => {
    e?.preventDefault();
    if (!email || !password) return;
    setBusy(true); setGpsError(""); setStage("gps");
    let fix;
    try {
      fix = await getGpsFix();
    } catch (err) {
      setBusy(false); setStage("");
      setGpsError(gpsErrorMessage(err));
      return;
    }
    setStage("auth");
    const r = await login(email, password, fix, deviceLabel());
    setBusy(false); setStage("");
    if (r.ok) { sessionStorage.removeItem("logout_reason"); toast.success("Signed in · location verified"); navigate("/admin"); }
    else if (r.status === 428) setGpsError(GPS_MSG);
    else toast.error(r.error || "Invalid credentials");
  };

  return (
    <>
    <Toaster position="top-right" richColors />
    <div className="min-h-screen grid lg:grid-cols-2 bg-background">
      <div className="relative hidden lg:block brand-gradient grain">
        <img src="https://images.unsplash.com/photo-1624204386084-dd8c05e32226?crop=entropy&cs=srgb&fm=jpg&ixid=M3w4NjA1OTV8MHwxfHNlYXJjaHwxfHxsdXh1cnklMjBoaWdocmlzZSUyMGFwYXJ0bWVudCUyMGJ1aWxkaW5nJTIwZXh0ZXJpb3J8ZW58MHx8fHwxNzgxODU2NzQ4fDA&ixlib=rb-4.1.0&q=85" alt="" className="absolute inset-0 w-full h-full object-cover opacity-25" />
        <div className="relative z-10 h-full flex flex-col justify-between p-12 text-white">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="grid place-items-center h-14 w-36 rounded-md bg-white overflow-hidden p-1"><img src={COMPANY.logoUrl} alt="Property Hub Group" className="h-full w-full object-contain" data-testid="login-brand-logo" /></div>
            <div><div className="font-display text-2xl leading-none">Property Hub</div><div className="text-[10px] uppercase tracking-[0.28em] text-gold-light">Group</div></div>
          </Link>
          <div>
            <div className="text-[10px] uppercase tracking-[0.32em] text-gold-light mb-4">Command Center</div>
            <div className="font-display text-5xl leading-[0.95] max-w-md">The operating system of the modern real estate firm.</div>
            <p className="mt-6 text-white/70 max-w-md">Manage properties, leads, customers, staff and finance — from a single console designed for scale.</p>
          </div>
          <div className="text-xs text-white/60 max-w-md">Sign in with the credentials issued by your Super Admin. If you don&apos;t have access yet, please contact your workspace administrator.</div>
        </div>
      </div>

      <div className="grid place-items-center p-8">
        <div className="w-full max-w-md">
          <div className="text-[10px] uppercase tracking-[0.28em] text-brand mb-3 flex items-center gap-2"><LockKeyhole size={12} /> Staff Sign-in</div>
          <div className="font-display text-4xl leading-tight">Welcome back.</div>
          <p className="text-muted-foreground mt-2">Sign in to your Property Hub workspace.</p>

          {terminated && (
            <div className="mt-6 rounded-lg border border-amber-300 bg-amber-50 text-amber-900 p-3 text-sm flex gap-2" data-testid="login-terminated-banner"><ShieldAlert size={16} className="shrink-0 mt-0.5" /><span>{terminated}</span></div>
          )}
          <div className="mt-6 flex items-center gap-2 text-xs text-muted-foreground" data-testid="login-gps-note"><MapPin size={13} className="text-brand" />GPS location is verified on every sign-in (desktop &amp; mobile).</div>
          {gpsError && (
            <div className="mt-4 rounded-lg border border-red-300 bg-red-50 p-4" data-testid="login-gps-blocked">
              <div className="flex items-start gap-2 text-red-800"><MapPinOff size={18} className="shrink-0 mt-0.5" /><div><div className="font-semibold text-sm">{GPS_MSG}</div><div className="text-xs mt-1 text-red-700">{gpsError !== GPS_MSG ? gpsError : "Allow location access when the browser asks, make sure device GPS is ON, then retry."}</div></div></div>
              <Button type="button" onClick={submit} disabled={busy} className="mt-3 bg-red-700 hover:bg-red-800 text-white h-9" data-testid="login-retry-location"><RefreshCw size={14} className={`mr-1.5 ${busy ? "animate-spin" : ""}`} />Retry Location</Button>
            </div>
          )}
          <form onSubmit={submit} className="mt-4 space-y-4" data-testid="login-form">
            <div>
              <Label>Email address</Label>
              <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@propertyhubs.com" autoComplete="email" data-testid="login-email" />
            </div>
            <div>
              <Label>Password</Label>
              <Input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" autoComplete="current-password" data-testid="login-password" />
            </div>
            <Button type="submit" disabled={busy} className="w-full bg-brand text-white hover:bg-brand-600 h-11" data-testid="login-submit">{stage === "gps" ? "Verifying GPS location…" : stage === "auth" ? "Signing in…" : "Sign in to workspace"}</Button>
          </form>

          {showDemo && (
            <div className="mt-8 rounded-lg border border-border bg-card p-4 text-xs text-muted-foreground" data-testid="demo-creds-box">
              <div className="uppercase tracking-widest text-brand mb-1">Demo access</div>
              <div>Email: <span className="text-foreground">admin@propertyhubs.com</span></div>
              <div>Password: <span className="text-foreground">(see admin — hidden in production)</span></div>
            </div>
          )}

          <Link to="/" className="mt-6 inline-block text-sm text-muted-foreground hover:text-brand" data-testid="back-to-site">← Back to public website</Link>
        </div>
      </div>
    </div>
    </>
  );
}
