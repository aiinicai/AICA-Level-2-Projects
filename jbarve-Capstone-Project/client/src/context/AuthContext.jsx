import { createContext, useContext, useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api.js';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ auth, children }) {
  const [userId, setUserId] = useState(undefined); // undefined = still checking
  const [profile, setProfile] = useState({ userId: null, user: null, error: null });

  useEffect(() => auth.onChange(setUserId), [auth]);
  useEffect(() => {
    if (!userId) return undefined;
    let current = true;
    api.get('/me').then(
      (user) => current && setProfile({ userId, user, error: null }),
      (error) => current && setProfile({ userId, user: null, error }),
    );
    return () => { current = false; };
  }, [userId]);

  const value = useMemo(() => {
    const matches = Boolean(userId) && profile.userId === userId;
    const user = matches ? profile.user : null;
    return {
      auth,
      user,
      error: matches ? profile.error : null,
      loading: userId === undefined || (Boolean(userId) && !matches),
      // These only hide buttons. The server makes the real check.
      isAdmin: user?.role === 'admin',
      canEdit: user?.role === 'admin' || user?.role === 'it_staff',
    };
  }, [auth, userId, profile]);

  return <AuthContext value={value}>{children}</AuthContext>;
}
