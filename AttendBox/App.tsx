import { onAuthStateChanged, signOut, type User } from 'firebase/auth';
import React, { useCallback, useEffect, useState } from 'react';
import AdminPanel from './components/admin/AdminPanel';
import EmployeeHome from './components/EmployeeHome';
import Kiosk from './components/Kiosk';
import { GoogleSignIn, Login, Setup } from './components/Login';
import { auth } from './firebase';
import { db } from './services/db';
import type { Employee, Shift, Site } from './types';

const KIOSK_KEY = 'ab_kiosk';

export default function App() {
  const [firebaseUser, setFirebaseUser] = useState<User | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [isCloudAdmin, setIsCloudAdmin] = useState(false);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [sites, setSites] = useState<Site[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [me, setMe] = useState<Employee | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [kioskId, setKioskId] = useState<string | null>(() => localStorage.getItem(KIOSK_KEY));

  const loadAdminData = useCallback(async () => {
    const [e, s, sh] = await Promise.all([db.list<Employee>('employees'), db.list<Site>('sites'), db.list<Shift>('shifts')]);
    setEmployees(e);
    setSites(s);
    setShifts(sh);
    return { e, s, sh };
  }, []);

  const loadEmployeeData = useCallback(async (emp: Employee) => {
    const { sites: s, shifts: sh } = await db.loadEmployeeWorkspace(emp);
    setSites(s);
    setShifts(sh);
  }, []);

  const syncSession = useCallback(
    async (user: User | null) => {
      setError('');
      if (!user) {
        setIsCloudAdmin(false);
        setEmployees([]);
        setSites([]);
        setShifts([]);
        setMe(null);
        setLoading(false);
        return;
      }

      setLoading(true);
      try {
        const cloudAdmin = await db.checkCloudAdmin(user);
        setIsCloudAdmin(cloudAdmin);

        if (cloudAdmin) {
          const { e } = await loadAdminData();
          const bound = await db.getBoundEmployee();
          if (bound) {
            setMe(bound);
          } else {
            const firstAdmin = e.find((x) => x.role === 'admin' && x.active) || null;
            setMe(firstAdmin);
          }
        } else {
          const bound = await db.getBoundEmployee();
          setMe(bound);
          if (bound) {
            await loadEmployeeData(bound);
          } else {
            setSites([]);
            setShifts([]);
          }
        }
      } catch (e: any) {
        setError(e?.message || 'Could not connect to database.');
      } finally {
        setLoading(false);
      }
    },
    [loadAdminData, loadEmployeeData]
  );

  useEffect(() => {
    const unsub = onAuthStateChanged(auth, (user) => {
      setFirebaseUser(user);
      setAuthReady(true);
      syncSession(user);
    });
    return () => unsub();
  }, [syncSession]);

  const reload = useCallback(async () => {
    if (isCloudAdmin) {
      const { e } = await loadAdminData();
      setMe((prev) => (prev ? e.find((x) => x.id === prev.id && x.active) || null : null));
    } else if (me) {
      await loadEmployeeData(me);
    }
  }, [isCloudAdmin, loadAdminData, loadEmployeeData, me]);

  const handleLogin = async (emp: Employee) => {
    setMe(emp);
    if (isCloudAdmin) {
      await loadAdminData();
    } else {
      setLoading(true);
      try {
        await loadEmployeeData(emp);
      } finally {
        setLoading(false);
      }
    }
  };

  const logout = async () => {
    try {
      await db.clearBinding();
    } catch {
      // ignore if no binding exists
    }
    setMe(null);
  };

  const switchGoogleAccount = async () => {
    try {
      await db.clearBinding();
    } catch {
      // ignore
    }
    localStorage.removeItem(KIOSK_KEY);
    setKioskId(null);
    await signOut(auth);
  };

  const startKiosk = (siteId: string) => {
    localStorage.setItem(KIOSK_KEY, siteId);
    setKioskId(siteId);
    setMe(null);
  };

  const exitKiosk = () => {
    localStorage.removeItem(KIOSK_KEY);
    setKioskId(null);
  };

  if (!authReady || loading) {
    return <div className="min-h-screen flex items-center justify-center text-slate-500">Loading…</div>;
  }

  if (!firebaseUser) {
    return <GoogleSignIn />;
  }

  if (error) {
    return (
      <div className="min-h-screen flex flex-col items-center justify-center p-6 text-center text-rose-600 gap-3">
        <div>{error}</div>
        <button onClick={() => syncSession(firebaseUser)} className="px-4 py-2 rounded-lg bg-indigo-600 text-white text-sm">
          Retry
        </button>
      </div>
    );
  }

  if (isCloudAdmin && !employees.length) {
    return (
      <Setup
        userEmail={firebaseUser.email}
        onSignOut={switchGoogleAccount}
        onDone={async (admin) => {
          await loadAdminData();
          setMe(admin);
        }}
      />
    );
  }

  const kioskSite = isCloudAdmin && kioskId ? sites.find((s) => s.id === kioskId) : undefined;
  if (kioskSite) {
    return <Kiosk site={kioskSite} employees={employees} shifts={shifts} onExit={exitKiosk} />;
  }

  if (!me || !me.active) {
    const quickAdmin = isCloudAdmin ? employees.find((x) => x.role === 'admin' && x.active) || null : null;
    return <Login onLogin={handleLogin} userEmail={firebaseUser.email} onSignOut={switchGoogleAccount} quickAdmin={quickAdmin} />;
  }

  if (me.role === 'admin' && isCloudAdmin) {
    return (
      <AdminPanel
        me={me}
        employees={employees}
        sites={sites}
        shifts={shifts}
        reload={reload}
        onLogout={logout}
        onStartKiosk={startKiosk}
      />
    );
  }

  return <EmployeeHome me={me} sites={sites} shifts={shifts} onLogout={logout} />;
}
