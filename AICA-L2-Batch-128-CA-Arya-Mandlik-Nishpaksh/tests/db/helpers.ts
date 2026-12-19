/**
 * Database test harness.
 *
 * Creates a brand-new PostgreSQL database for a test file, loads a small stand-in
 * for Supabase (roles, auth.users, auth.uid()) and then applies every migration in
 * supabase/migrations exactly as Supabase would. Tests then act as a given person
 * by switching to the `authenticated` role with that person's id in the JWT claims,
 * which is precisely how Supabase evaluates Row-Level Security.
 *
 * Needs TEST_DATABASE_URL pointing at a PostgreSQL server where the user may create
 * databases (see README → "Running the tests").
 */
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { randomUUID } from "node:crypto";
import { Client } from "pg";

const ROOT = join(__dirname, "..", "..");

export function requireTestDatabaseUrl(): string {
  const url = process.env.TEST_DATABASE_URL;
  if (!url) {
    throw new Error(
      "TEST_DATABASE_URL is not set. Database rule tests (R34, R35) need a PostgreSQL server. See README → Running the tests.",
    );
  }
  return url;
}

export interface TestDb {
  /** Connection as the database owner (a superuser locally, like Supabase's `postgres`). */
  owner: Client;
  /** Run `fn` inside a transaction as `role`, optionally signed in as user `sub`. Always rolled back. */
  as<T>(role: "anon" | "authenticated" | "service_role", sub: string | null, fn: (c: Client) => Promise<T>): Promise<T>;
  drop(): Promise<void>;
}

export async function createTestDb(): Promise<TestDb> {
  const adminUrl = requireTestDatabaseUrl();
  const name = `nishpaksh_test_${randomUUID().replace(/-/g, "").slice(0, 12)}`;

  const admin = new Client({ connectionString: adminUrl });
  await admin.connect();
  await admin.query(`create database ${name}`);
  await admin.end();

  const url = new URL(adminUrl);
  url.pathname = `/${name}`;
  const owner = new Client({ connectionString: url.toString() });
  await owner.connect();

  await owner.query(readFileSync(join(ROOT, "tests", "db", "supabase-stub.sql"), "utf8"));
  const migrationsDir = join(ROOT, "supabase", "migrations");
  for (const file of readdirSync(migrationsDir).filter((f) => f.endsWith(".sql")).sort()) {
    await owner.query(readFileSync(join(migrationsDir, file), "utf8"));
  }

  return {
    owner,
    async as(role, sub, fn) {
      await owner.query("begin");
      try {
        await owner.query(`set local role ${role}`);
        await owner.query("select set_config('request.jwt.claims', $1, true)", [
          JSON.stringify(sub ? { sub, role } : { role }),
        ]);
        return await fn(owner);
      } finally {
        await owner.query("rollback");
      }
    },
    async drop() {
      await owner.end();
      const a = new Client({ connectionString: adminUrl });
      await a.connect();
      await a.query(`drop database if exists ${name} with (force)`);
      await a.end();
    },
  };
}

export interface PersonInput {
  name: string;
  firm_role: "admin" | "partner" | "manager" | "staff";
  is_risk_partner?: boolean;
  is_managing_partner?: boolean;
  is_eqcr_eligible?: boolean;
}

/** Insert people as auth users + profiles (as the owner). Returns ids keyed by name. */
export async function addPeople(db: TestDb, people: PersonInput[]): Promise<Record<string, string>> {
  const ids: Record<string, string> = {};
  for (const p of people) {
    const id = randomUUID();
    const email = `${p.name.toLowerCase().replace(/\s+/g, ".")}@test.example`;
    await db.owner.query("insert into auth.users (id, email) values ($1, $2)", [id, email]);
    await db.owner.query(
      `insert into public.profiles (id, full_name, email, firm_role, is_risk_partner, is_managing_partner, is_eqcr_eligible)
       values ($1, $2, $3, $4, $5, $6, $7)`,
      [id, p.name, email, p.firm_role, p.is_risk_partner ?? false, p.is_managing_partner ?? false, p.is_eqcr_eligible ?? false],
    );
    ids[p.name] = id;
  }
  return ids;
}

/** Inside a `db.as(...)` transaction: continue as another signed-in person. */
export async function switchTo(c: Client, sub: string): Promise<void> {
  await c.query("select set_config('request.jwt.claims', $1, true)", [JSON.stringify({ sub, role: "authenticated" })]);
}
