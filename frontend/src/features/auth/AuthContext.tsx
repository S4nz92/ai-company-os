import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { get, getToken, post, setToken, type Obj } from "../../api/client";

type AuthState = { user: Obj | null; loading: boolean; login: (email: string, password: string) => Promise<void>; logout: () => void };
const Ctx = createContext<AuthState>({ user: null, loading: true, login: async () => {}, logout: () => {} });
export const useAuth = () => useContext(Ctx);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<Obj | null>(null);
  const [loading, setLoading] = useState(!!getToken());
  const qc = useQueryClient();
  const logout = useCallback(() => { setToken(null); setUser(null); qc.clear(); }, [qc]);

  useEffect(() => {
    if (!getToken()) return;
    get("/api/auth/me").then(setUser).catch(() => setToken(null)).finally(() => setLoading(false));
  }, []);
  useEffect(() => {
    const h = () => { setUser(null); qc.clear(); };
    window.addEventListener("aicos:unauthorized", h);
    return () => window.removeEventListener("aicos:unauthorized", h);
  }, [qc]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await post<{ access_token: string; user: Obj }>("/api/auth/login", { email, password });
    setToken(r.access_token);
    setUser(r.user);
  }, []);
  return <Ctx.Provider value={{ user, loading, login, logout }}>{children}</Ctx.Provider>;
}
export const isAdmin = (u: Obj | null) => !!u && ["owner", "admin"].includes(u.role);
export const isManager = (u: Obj | null) => !!u && ["owner", "admin", "manager"].includes(u.role);
