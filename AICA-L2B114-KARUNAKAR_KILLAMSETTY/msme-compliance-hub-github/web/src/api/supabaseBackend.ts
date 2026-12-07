import { createClient, type Session, type SupabaseClient } from '@supabase/supabase-js';
import { ApiError, type AuthSession, type Backend, type ListOptions } from './backend';

function toAuth(s: Session | null): AuthSession | null {
  if (!s) return null;
  return { access_token: s.access_token, email: s.user.email ?? null, user_id: s.user.id };
}

function err(e: { message: string; code?: string; details?: string | null; hint?: string | null } | null): never {
  throw new ApiError(e?.message ?? 'Request failed', e?.code, e?.details ?? e?.hint ?? undefined);
}

/** PostgREST `or` filter values must not contain reserved chars. */
function safeText(t: string): string {
  return t.replace(/[,()%*\\:"]/g, ' ').trim();
}

export function createSupabaseBackend(url: string, anonKey: string): Backend {
  const sb: SupabaseClient = createClient(url, anonKey, {
    auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true },
  });

  return {
    kind: 'supabase',

    async list<T>(table: string, opts: ListOptions = {}) {
      let q = sb.from(table).select('*', opts.count ? { count: 'exact' } : undefined);
      for (const f of opts.filters ?? []) {
        switch (f.op) {
          case 'eq': q = q.eq(f.col, f.value as never); break;
          case 'neq': q = q.neq(f.col, f.value as never); break;
          case 'in': q = q.in(f.col, f.value as never[]); break;
          case 'ilike': q = q.ilike(f.col, `%${safeText(String(f.value))}%`); break;
          case 'gte': q = q.gte(f.col, f.value as never); break;
          case 'lte': q = q.lte(f.col, f.value as never); break;
          case 'gt': q = q.gt(f.col, f.value as never); break;
          case 'lt': q = q.lt(f.col, f.value as never); break;
          case 'contains': q = q.contains(f.col, Array.isArray(f.value) ? f.value : [f.value]); break;
          case 'is_null': q = q.is(f.col, null); break;
          case 'not_null': q = q.not(f.col, 'is', null); break;
        }
      }
      if (opts.search && opts.search.text.trim()) {
        const t = safeText(opts.search.text);
        if (t) q = q.or(opts.search.cols.map((c) => `${c}.ilike.*${t}*`).join(','));
      }
      for (const o of opts.order ?? []) q = q.order(o.col, { ascending: o.asc ?? true, nullsFirst: false });
      if (opts.range) q = q.range(opts.range[0], opts.range[1]);
      const { data, error, count } = await q;
      if (error) err(error);
      return { rows: (data ?? []) as T[], count: count ?? null };
    },

    async rpc<T>(fn: string, args: Record<string, unknown> = {}) {
      const { data, error } = await sb.rpc(fn, args);
      if (error) err(error);
      return data as T;
    },

    async insert<T>(table: string, row: Record<string, unknown>) {
      const { data, error } = await sb.from(table).insert(row).select().single();
      if (error) err(error);
      return data as T;
    },

    async upload(bucket, path, file) {
      const { data, error } = await sb.storage.from(bucket).upload(path, file, { upsert: false, contentType: file.type || undefined });
      if (error) throw new ApiError(error.message);
      return data.path;
    },

    async signedUrl(bucket, path, seconds = 300) {
      const { data, error } = await sb.storage.from(bucket).createSignedUrl(path, seconds);
      if (error) throw new ApiError(error.message);
      return data.signedUrl;
    },

    async callFunction<T>(name: string, body: unknown) {
      const { data } = await sb.auth.getSession();
      const token = data.session?.access_token;
      if (!token) throw new ApiError('Not signed in');
      const res = await fetch(`${url}/functions/v1/${name}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}`, apikey: anonKey },
        body: JSON.stringify(body),
      });
      const text = await res.text();
      let json: unknown = null;
      try {
        json = text ? JSON.parse(text) : null;
      } catch {
        /* non-JSON */
      }
      if (!res.ok) {
        const msg = (json as { error?: string; message?: string } | null)?.error ?? (json as { message?: string } | null)?.message ?? (text || res.statusText);
        throw new ApiError(`${res.status}: ${msg}`);
      }
      return json as T;
    },

    auth: {
      async getSession() {
        const { data } = await sb.auth.getSession();
        return toAuth(data.session);
      },
      onChange(cb) {
        const { data } = sb.auth.onAuthStateChange((_e, s) => cb(toAuth(s)));
        return () => data.subscription.unsubscribe();
      },
      async signInMicrosoft() {
        const { error } = await sb.auth.signInWithOAuth({
          provider: 'azure',
          options: { scopes: 'email', redirectTo: window.location.origin },
        });
        if (error) throw new ApiError(error.message);
      },
      async signInEmail(email) {
        const { error } = await sb.auth.signInWithOtp({
          email,
          options: { emailRedirectTo: window.location.origin, shouldCreateUser: true },
        });
        if (error) throw new ApiError(error.message);
      },
      async signInPassword(email, password) {
        const { error } = await sb.auth.signInWithPassword({ email, password });
        if (error) throw new ApiError(/invalid login credentials/i.test(error.message) ? 'Wrong e-mail or password.' : error.message);
      },
      async updatePassword(password) {
        const { error } = await sb.auth.updateUser({ password });
        if (error) throw new ApiError(error.message);
      },
      async signOut() {
        await sb.auth.signOut();
      },
    },
  };
}
