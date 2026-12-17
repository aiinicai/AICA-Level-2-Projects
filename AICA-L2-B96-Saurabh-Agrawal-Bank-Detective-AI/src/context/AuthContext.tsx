import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import {
  onAuthStateChanged,
  signInWithPopup,
  signOut,
  type User,
} from 'firebase/auth';
import { auth, googleAuthProvider } from '../lib/firebase.ts';

interface AuthContextValue {
  firebaseUser: User | null;
  authReady: boolean;
  isDark: boolean;
  toggleTheme: () => void;
  loginWithGoogle: () => Promise<void>;
  logout: () => Promise<void>;
  authenticatedFetch: (url: string, init?: RequestInit) => Promise<Response>;
  authError: string | null;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [firebaseUser, setFirebaseUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [authError, setAuthError] = useState<string | null>(null);
  const tokenRef = useRef<string | null>(null);

  const [isDark, setIsDark] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    const saved = localStorage.getItem('bank_detective_theme');
    return saved === 'dark';
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDark);
    localStorage.setItem('bank_detective_theme', isDark ? 'dark' : 'light');
  }, [isDark]);

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, async (user) => {
      setFirebaseUser(user);
      if (user) {
        try {
          tokenRef.current = await user.getIdToken();
        } catch {
          tokenRef.current = null;
        }
      } else {
        tokenRef.current = null;
      }
      setAuthReady(true);
    });
    return () => unsub();
  }, []);

  const toggleTheme = useCallback(() => {
    setIsDark((prev) => !prev);
  }, []);

  const loginWithGoogle = useCallback(async () => {
    setAuthError(null);
    try {
      const cred = await signInWithPopup(auth, googleAuthProvider);
      tokenRef.current = await cred.user.getIdToken();
    } catch (err: any) {
      console.error('Google sign-in error:', err);
      setAuthError(err?.message || 'Sign-in failed. Please allow popups and try again.');
    }
  }, []);

  const logout = useCallback(async () => {
    tokenRef.current = null;
    await signOut(auth);
  }, []);

  const authenticatedFetch = useCallback(
    async (url: string, init: RequestInit = {}) => {
      const headers = new Headers(init.headers || {});
      if (auth.currentUser) {
        const freshToken = await auth.currentUser.getIdToken();
        tokenRef.current = freshToken;
        headers.set('Authorization', `Bearer ${freshToken}`);
      } else if (tokenRef.current) {
        headers.set('Authorization', `Bearer ${tokenRef.current}`);
      }
      const res = await fetch(url, { ...init, headers });
      if (res.status === 401 && auth.currentUser) {
        try {
          const refreshed = await auth.currentUser.getIdToken(true);
          tokenRef.current = refreshed;
          headers.set('Authorization', `Bearer ${refreshed}`);
          return await fetch(url, { ...init, headers });
        } catch {
          return res;
        }
      }
      return res;
    },
    []
  );

  return (
    <AuthContext.Provider
      value={{
        firebaseUser,
        authReady,
        isDark,
        toggleTheme,
        loginWithGoogle,
        logout,
        authenticatedFetch,
        authError,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
