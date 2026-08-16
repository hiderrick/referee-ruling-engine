import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import pg from "pg";

const databaseUrl = process.env.DATABASE_URL;
if (!databaseUrl) {
  throw new Error("DATABASE_URL is required for application migrations.");
}

const sqlPath = fileURLToPath(
  new URL("../sql/002_billing_and_usage.sql", import.meta.url),
);
const sql = await readFile(sqlPath, "utf8");
const pool = new pg.Pool({
  connectionString: databaseUrl,
  ssl:
    process.env.PGSSLMODE === "require"
      ? { rejectUnauthorized: false }
      : undefined,
});

try {
  await pool.query(sql);
  process.stdout.write("Application billing and usage schema is up to date.\n");
} finally {
  await pool.end();
}
