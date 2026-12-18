// Runs the real SQL files in an in-memory Postgres, with stand-ins for Supabase login and storage.
// Used only by the tests and the local demo. The real server (src/index.js) never loads this file.
import { randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { PGlite } from '@electric-sql/pglite';
import { createApp } from '../src/app.js';
import { PARSERS, setActor } from '../src/lib/db.js';

const sql = (file) => readFileSync(new URL(`../../supabase/${file}`, import.meta.url), 'utf8');

// The parts of a Supabase project that our SQL files expect to find.
const SUPABASE_PARTS = `
  create role anon; create role authenticated;
  create schema auth; create table auth.users (id uuid primary key, email text);
  create schema storage; create table storage.buckets
    (id text primary key, name text, public boolean, file_size_limit bigint, allowed_mime_types text[]);`;

export const USERS = {
  'demo-admin': { id: '00000000-0000-4000-8000-000000000001', email: 'admin@example.com', name: 'Demo Admin', role: 'admin' },
  'demo-it_staff': { id: '00000000-0000-4000-8000-000000000002', email: 'it@example.com', name: 'Demo IT Staff', role: 'it_staff' },
  'demo-viewer': { id: '00000000-0000-4000-8000-000000000003', email: 'viewer@example.com', name: 'Demo Viewer', role: 'viewer' },
};

export async function createTestApp({ demo = false } = {}) {
  const pglite = new PGlite({ parsers: PARSERS });
  await pglite.exec(SUPABASE_PARTS);
  for (const file of ['001_tables', '002_rules_and_views', '003_security_and_storage']) {
    await pglite.exec(sql(`migrations/${file}.sql`));
  }
  await pglite.exec(sql('seed.sql'));
  for (const user of Object.values(USERS)) {
    await pglite.query('insert into auth.users values ($1, $2)', [user.id, user.email]);
    await pglite.query('insert into profiles (id, email, full_name, role) values ($1, $2, $3, $4)',
      [user.id, user.email, user.name, user.role]);
  }

  const db = {
    query: (text, params) => pglite.query(text, params),
    tx: (user, fn) => pglite.transaction(async (client) => {
      await setActor(client, user);
      return fn(client);
    }),
  };
  const auth = {
    verify: async (token) => USERS[token]?.id ?? null,
    async invite(email) {
      const userId = randomUUID();
      await pglite.query('insert into auth.users values ($1, $2)', [userId, email]);
      return { userId, link: 'http://example.test/set-password#type=invite&token=sample' };
    },
    resetLink: async () => ({ link: 'http://example.test/set-password#type=recovery&token=sample' }),
    removeUser: (userId) => pglite.query('delete from auth.users where id = $1', [userId]),
  };
  const files = new Map();
  const storage = {
    upload: async (path, buffer, type) => { files.set(path, { buffer, type }); },
    remove: async (path) => { files.delete(path); },
    signedUrl: async (path) => `/demo-files/${path}`,
  };
  const config = {
    supabaseUrl: '', supabasePublishableKey: '', production: false, demo,
    currency: 'INR', locale: 'en-IN', timezone: 'Asia/Kolkata',
  };
  return { app: createApp({ config, db, auth, storage, clientDir: fileURLToPath(new URL('../../client/dist', import.meta.url)) }), db, files, pglite, config };
}
