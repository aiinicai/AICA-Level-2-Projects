import { readFileSync } from 'node:fs';
import pg from 'pg';

// Dates stay as plain YYYY-MM-DD text and money becomes a number.
export const PARSERS = { 1082: (value) => value, 1700: Number };
for (const [oid, parse] of Object.entries(PARSERS)) pg.types.setTypeParser(Number(oid), parse);

/**
 * Two ways to use the database:
 *   db.query(sql, params)   for reading
 *   db.tx(user, fn)         for changes: everything in fn is saved together or not at all,
 *                           and the audit trail records the user
 */
export function createDb(config) {
  const pool = new pg.Pool({
    connectionString: config.databaseUrl,
    ssl: sslOptions(config),
    // On Cloudflare a connection may not be shared between requests. Hyperdrive does the pooling there.
    ...(config.hyperdrive ? { max: 1000, maxUses: 1 } : { max: 8 }),
  });
  pool.on('error', (error) => {
    // On Cloudflare every connection is closed after one use, which is reported here but is normal.
    if (!config.hyperdrive) console.error('Idle database connection failed:', error.message);
  });

  return {
    query: (sql, params) => pool.query(sql, params),
    async tx(user, fn) {
      const client = await pool.connect();
      try {
        await client.query('begin');
        await setActor(client, user);
        const result = await fn(client);
        await client.query('commit');
        client.release();
        return result;
      } catch (error) {
        const rollbackError = await client.query('rollback').then(() => null, (e) => e);
        client.release(rollbackError ?? undefined);
        throw error;
      }
    },
  };
}

function sslOptions({ databaseUrl, databaseCaFile, hyperdrive }) {
  if (hyperdrive) return false; // inside Cloudflare; Hyperdrive encrypts the connection to the database
  if (['localhost', '127.0.0.1'].includes(new URL(databaseUrl).hostname)) return false;
  if (databaseCaFile) return { ca: readFileSync(databaseCaFile, 'utf8'), rejectUnauthorized: true };
  return { rejectUnauthorized: false }; // encrypted, but the server's identity is not checked
}

export function setActor(client, user) {
  return client.query(
    `select set_config('app.actor_id', $1, true), set_config('app.actor_name', $2, true)`,
    [user?.id ?? '', user?.full_name ?? ''],
  );
}

/** Adds values to a query safely: where.push(`a = ${params.add(5)}`) gives "a = $1". */
export function createParams() {
  const values = [];
  return { values, add: (value) => `$${values.push(value)}` };
}

/** Column names always come from our own code, never from the request. */
export async function insertRow(client, table, data) {
  const params = createParams();
  const columns = Object.keys(data);
  const { rows } = await client.query(
    `insert into ${table} (${columns.join(', ')}) values (${columns.map((c) => params.add(data[c])).join(', ')}) returning *`,
    params.values,
  );
  return rows[0];
}

export async function updateRow(client, table, id, data) {
  const params = createParams();
  const sets = Object.keys(data).map((c) => `${c} = ${params.add(data[c])}`);
  const { rows } = await client.query(
    `update ${table} set ${sets.join(', ')} where id = ${params.add(id)} returning *`,
    params.values,
  );
  return rows[0];
}
