import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setSessionExpiredHandler } from "@/lib/api";
import type { RegisteredUser, User } from "@/lib/types";

interface Ctx {
  user: User | null; loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (p: { email: string; password: string; full_name: string; accept_terms: boolean; confirm_password?: string }) => Promise<RegisteredUser>;
  logout: () => Promise<void>;
  setUser: (u: User | null) => void;
  refreshUser: () => Promise<void>;
}
const AuthCtx = createContext<Ctx | null>(null);
export const useAuth = () => { const c = useContext(AuthCtx); if (!c) throw new Error("AuthProvider missing"); return c; };

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null));
    api.get<User>("/auth/me").then((r) => setUser(r.data)).catch(() => setUser(null)).finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email: string, password: string) => { const r = await api.post<User>("/auth/login", { email, password }); setUser(r.data); return r.data; }, []);
  const register = useCallback(async (p: { email: string; password: string; full_name: string; accept_terms: boolean; confirm_password?: string }) => { const r = await api.post<RegisteredUser>("/auth/register", p); setUser(r.data); return r.data; }, []);
  const logout = useCallback(async () => { try { await api.post("/auth/logout"); } finally { setUser(null); } }, []);
  const refreshUser = useCallback(async () => { const r = await api.get<User>("/auth/me"); setUser(r.data); }, []);
  const value = useMemo(() => ({ user, loading, login, register, logout, setUser, refreshUser }), [user, loading, login, register, logout, refreshUser]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}
