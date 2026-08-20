import { Pool } from "pg";

const databaseUrl = process.env.DATABASE_URL;

if (!databaseUrl) {
  throw new Error("DATABASE_URL is required.");
}

const globalForDb = globalThis as unknown as { askTheRefAnalyticsPool?: Pool };

export const db =
  globalForDb.askTheRefAnalyticsPool ??
  new Pool({
    connectionString: databaseUrl,
    ssl:
      process.env.PGSSLMODE === "require"
        ? { rejectUnauthorized: false }
        : undefined,
  });

if (process.env.NODE_ENV !== "production") {
  globalForDb.askTheRefAnalyticsPool = db;
}
