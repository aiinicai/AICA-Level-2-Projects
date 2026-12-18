import { insertRow, updateRow } from '../lib/db.js';
import { conflict, invalid, notFound } from '../lib/errors.js';

export async function listUsers({ db }) {
  const { rows } = await db.query('select id, email, full_name, role, active, created_at from profiles order by full_name');
  return rows;
}

/** Creates the login and returns a one-time link where the person sets their own password. */
export async function inviteUser({ db, auth }, admin, input) {
  const existing = await db.query('select 1 from profiles where lower(email) = $1', [input.email]);
  if (existing.rows[0]) throw invalid({ email: 'This person is already a user.' });
  const { userId, link } = await auth.invite(input.email);
  try {
    await db.tx(admin, (tx) => insertRow(tx, 'profiles', { id: userId, ...input }));
  } catch (error) {
    await auth.removeUser(userId).catch(() => {});
    throw error;
  }
  return link;
}

async function getUser(db, id) {
  const { rows } = await db.query('select * from profiles where id::text = $1', [id]);
  if (!rows[0]) throw notFound('User');
  return rows[0];
}

export async function updateUser({ db }, admin, id, input) {
  const user = await getUser(db, id);
  // Stops an Admin from locking themselves, and possibly everyone, out.
  if (user.id === admin.id && (input.role !== 'admin' || !input.active)) {
    throw conflict('You cannot remove your own Admin access. Ask another Admin.');
  }
  await db.tx(admin, (tx) => updateRow(tx, 'profiles', user.id, input));
}

export async function resetLink({ db, auth }, id) {
  const user = await getUser(db, id);
  if (!user.active) throw conflict('Activate this user first.');
  return (await auth.resetLink(user.email)).link;
}
