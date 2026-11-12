import { createContext, useContext, useEffect, useState, useCallback } from "react";
import { api, formatApiError } from "@/lib/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null); // null = checking, false = anon, obj = user
  const [error, setError] = useState("");

  const fetchMe = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch {
      setUser(false);
    }
  }, []);

  useEffect(() => { fetchMe(); }, [fetchMe]);

  const login = async (email, password, location = null, device = "") => {
    setError("");
    try {
      const { data } = await api.post("/auth/login", { email, password, location, device });
      sessionStorage.removeItem("logout_reason");
      sessionStorage.removeItem(`agenda_seen_${data.id}`);
      window.__noticeDone = false;
      setUser(data);
      return { ok: true };
    } catch (e) {
      const msg = formatApiError(e.response?.data?.detail) || e.message;
      setError(msg);
      return { ok: false, error: msg, status: e.response?.status };
    }
  };

  const logout = async (reason = "logout") => {
    try { await api.post("/auth/logout", null, { params: { reason } }); } catch { /* ignore */ }
    if (user?.id) sessionStorage.removeItem(`agenda_seen_${user.id}`);
    setUser(false);
  };

  return (
    <AuthContext.Provider value={{ user, error, login, logout, refresh: fetchMe }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
