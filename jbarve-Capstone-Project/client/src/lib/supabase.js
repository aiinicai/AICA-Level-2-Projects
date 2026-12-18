import { createClient } from '@supabase/supabase-js';
import { setTokenSource } from './api.js';
import { setFormats } from './format.js';

/** Loads the public settings from our server, then prepares sign-in. */
export async function startAuth() {
  const response = await fetch('/api/config');
  if (!response.ok) throw new Error('Server not ready');
  const config = await response.json();
  setFormats(config);
  const auth = config.demo ? demoAuth() : supabaseAuth(config);
  setTokenSource(auth.getToken);
  return auth;
}

function check({ data, error }) {
  if (error) throw new Error(error.message);
  return data;
}

function supabaseAuth({ supabaseUrl, supabasePublishableKey }) {
  // Invite links are handled by our own SetPassword page, so automatic detection is off.
  const { auth } = createClient(supabaseUrl, supabasePublishableKey, { auth: { detectSessionInUrl: false } });
  return {
    demo: false,
    getToken: async () => (await auth.getSession()).data.session?.access_token ?? null,
    signIn: async (email, password) => check(await auth.signInWithPassword({ email, password })),
    signOut: () => auth.signOut({ scope: 'local' }),
    verifyLink: async (type, token) => check(await auth.verifyOtp({ type, token_hash: token })),
    setPassword: async (password) => check(await auth.updateUser({ password })),
    /** Calls listener with the signed-in user's id, or null. */
    onChange(listener) {
      const { data } = auth.onAuthStateChange((event, session) => listener(session?.user.id ?? null));
      return () => data.subscription.unsubscribe();
    },
  };
}

/** Used only when the server runs in local demo mode. */
function demoAuth() {
  const KEY = 'demo-token';
  let notify = () => {};
  return {
    demo: true,
    getToken: async () => sessionStorage.getItem(KEY),
    signIn: async (role) => { sessionStorage.setItem(KEY, `demo-${role}`); notify(role); },
    signOut: async () => { sessionStorage.removeItem(KEY); notify(null); },
    verifyLink: async () => {},
    setPassword: async () => {},
    onChange(listener) {
      notify = listener;
      listener(sessionStorage.getItem(KEY));
      return () => { notify = () => {}; };
    },
  };
}
