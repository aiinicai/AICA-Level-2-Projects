import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { fetchMe, getSession, onAuthChange, signOut as apiSignOut, type AuthSession } from '@/api/auth';
import type { Me, Role } from '@/api/types';
import { can, type Perm } from '@/lib/roles';

interface AuthState {
  loading: boolean;
  session: AuthSession | null;
  me: Me | null;
  meError: unknown;
  role: Role | null;
  can: (p: Perm) => boolean;
  reload: () => Promise<void>;
  signOut: () => Promise<void>;
}
const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient();
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState<AuthSession | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [meError, setMeError] = useState<unknown>(null);

  const loadMe = useCallback(async (s: AuthSession | null) => {
    setSession(s);
    setMeError(null);
    if (!s) {
      setMe(null);
      setLoading(false);
      return;
    }
    try {
      setMe(await fetchMe());
    } catch (e) {
      setMe(null);
      setMeError(e);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let alive = true;
    void getSession().then((s) => {
      if (alive) void loadMe(s);
    });
    const off = onAuthChange((s) => {
      if (!alive) return;
      setLoading(true);
      qc.clear();
      void loadMe(s);
    });
    return () => {
      alive = false;
      off();
    };
  }, [loadMe, qc]);

  const value: AuthState = {
    loading,
    session,
    me,
    meError,
    role: me?.role ?? null,
    can: (p) => can(me?.role, p),
    reload: async () => {
      setLoading(true);
      qc.clear();
      await loadMe(await getSession());
    },
    signOut: async () => {
      await apiSignOut();
      qc.clear();
      setMe(null);
      setSession(null);
    },
  };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth(): AuthState {
  const c = useContext(Ctx);
  if (!c) throw new Error('useAuth outside AuthProvider');
  return c;
}
