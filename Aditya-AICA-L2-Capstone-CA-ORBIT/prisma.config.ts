import { defineConfig, env } from "prisma/config";

// The Prisma CLI's own env loading only looks for `.env`, not Next.js's
// `.env.local` — load it explicitly so `prisma migrate`/`generate` see the
// same DATABASE_URL the Next.js app itself uses.
try {
  process.loadEnvFile(".env.local");
} catch {
  // Fine if it's already loaded or the file is briefly absent.
}

// Prisma 7 moved the Migrate/CLI connection string out of schema.prisma and
// into this file. The PrismaClient runtime itself gets its connection via
// the driver adapter in src/lib/prisma.ts, not from here.
export default defineConfig({
  schema: "prisma/schema.prisma",
  datasource: {
    url: env("DATABASE_URL"),
  },
  migrations: {
    seed: "npx tsx prisma/seed.ts",
  },
});
