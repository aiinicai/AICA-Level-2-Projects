import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { api, getToken, setToken } from "./api";

type User = { username: string; role: string };

type AuthCtx = {
  user: User | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  role: string;
  isAdmin: boolean;
  isCashier: boolean;
  canKot: boolean;
  canInvoice: boolean;
  canMenu: boolean;
  canGuests: boolean;
  canSheets: boolean;
  homePath: string;
};

const Ctx = createContext<AuthCtx | null>(null);

/** Map Sheet / free-text roles onto the app permission set. */
export function normalizeRole(raw: string): string {
  const r = (raw || "").trim().toLowerCase();
  if (!r) return "";
  if (["admin", "owner", "ca", "chartered accountant", "accountant"].includes(r)) return "admin";
  if (["cashier", "billing"].includes(r)) return "cashier";
  if (["staff", "counter"].includes(r)) return "staff";
  if (["kot", "kitchen", "miraki", "waiter"].includes(r)) return r === "waiter" ? "waiter" : "kot";
  return r;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setLoading(false);
      return;
    }
    api<User>("/auth/me")
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const onUnauthorized = () => logout();
    window.addEventListener("samlaun:unauthorized", onUnauthorized);
    return () => window.removeEventListener("samlaun:unauthorized", onUnauthorized);
  }, [logout]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await api<{
      access_token: string;
      username: string;
      role: string;
    }>("/auth/login", { body: { username, password } });
    setToken(res.access_token);
    setUser({ username: res.username, role: res.role });
  }, []);

  const role = normalizeRole(user?.role || "");

  const isAdmin = role === "admin";
  const canInvoice = role === "admin" || role === "cashier" || role === "staff";
  const canKot = canInvoice || role === "kot" || role === "waiter";
  const canMenu = isAdmin;
  const canGuests = isAdmin;
  // Google Sheet UI disabled — Supabase is the web database
  const canSheets = false;
  // KOT is the default landing screen when available
  const homePath = canKot ? "/kot" : canInvoice ? "/invoice" : "/login";

  const value = useMemo(
    () => ({
      user,
      loading,
      login,
      logout,
      role,
      isAdmin,
      isCashier: canInvoice,
      canKot,
      canInvoice,
      canMenu,
      canGuests,
      canSheets,
      homePath,
    }),
    [user, loading, login, logout, role, isAdmin, canInvoice, canKot, canMenu, canGuests, canSheets, homePath]
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside provider");
  return ctx;
}
